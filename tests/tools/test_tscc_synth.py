# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""tools/dmr-tscc-synth.py, an independent ETSI TSCC generator, against the firmware's own receive-side decoders:
tests/tools/tscc_ref.c builds upstream's dmrFec/dmrCach and the overlay's t3_pdu for the host. Every layer must agree
(slot type, BPTC, CRC with the CSBK mask, the CSBK parser, TACT, short LC), and the named corpus must come out the way
a strict standard receiver takes it. Synthetic, invented identities; nothing transmits.

  python3 -m unittest discover -s tests/tools -v      (make test-tools)
"""
import importlib.util
import os
import random
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OVL = os.path.join(ROOT, "build", "overlay", "rx-only-sysmgr")
spec = importlib.util.spec_from_file_location("synth", os.path.join(ROOT, "tools", "dmr-tscc-synth.py"))
s = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s)

SRC = ["core/dmr/trunk/t3_pdu.c", "core/dmr/trunk/t3_sys.c", "core/dmr/call/dmr_lc.c", "core/dmr/fec/dmrCach.c",
       "core/dmr/fec/dmrFec.c", "core/dmr/fec/dmrSoftComb.c"]


class SelfCheck(unittest.TestCase):
    def test_check(self):
        self.assertEqual(s.cmd_check(None), 0)

    def test_c_aloha_matches_upstream_layout(self):
        # Large model, net 3, site 1, Par 1: 10 0011 00000001 01 -> 0x8c05; the parser below reads it back
        self.assertEqual(s.syscode("large", 3, 1, 1), 0x8C05)
        self.assertEqual(s.c_aloha(0x8C05).hex(), "99000800c18c05000000")

    def test_iq_loop_is_seamless(self):
        sym = s.symbols(s.stream_bits(2, 1, 0x8C05, "none"))
        iq, _ = s.modulate(sym, 48000)
        back = s.demod_symbols(s.fm_discriminate(iq, 48000), 48000)
        self.assertEqual(back, sym)


@unittest.skipUnless(shutil.which("cc") and os.path.isfile(os.path.join(OVL, SRC[0])),
                     "no C compiler or no overlay tree (tools/fw-variants.sh builds it)")
class AgainstFirmware(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.ref = os.path.join(cls.tmp, "tscc_ref")
        subprocess.run(["cc", "-std=gnu99", "-O0", "-U_FORTIFY_SOURCE", "-Wall", "-Wextra", "-Werror",
                        "-Wno-unused-parameter", "-I", os.path.join(OVL, "core"), "-I", os.path.join(OVL, "drivers"),
                        "-D__attribute__(x)=", "-o", cls.ref, os.path.join(ROOT, "tests", "tools", "tscc_ref.c")] +
                       [os.path.join(OVL, f) for f in SRC] + ["-lm"], check=True)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_ref(self, lines):
        out = subprocess.run([self.ref], input="\n".join(lines) + "\n", capture_output=True, text=True, check=True)
        return out.stdout.splitlines()

    def test_encoders_agree(self):
        rng = random.Random(11)
        pays = [bytes(rng.randrange(256) for _ in range(12)) for _ in range(40)]
        got = self.run_ref(["E " + p.hex() for p in pays] + ["G %02x" % d for d in range(256)])
        for p, line in zip(pays, got[:40]):
            fw = bytes.fromhex(line.split()[1])
            mine = s.bits_from_bytes(fw)
            b = s.bptc_encode(p)
            st = s.slot_type_bits(1, 3)
            self.assertEqual(mine[:98] + mine[166:], b, p.hex())
            self.assertEqual(mine[98:108] + mine[156:166], st)
        for d, line in zip(range(256), got[40:]):
            self.assertEqual(int(line.split()[1], 16), s.int_from_bits(s.golay_20_8(d)), d)

    def test_tscc_stream_decodes(self):
        slots = list(s.tscc_slots(4, 1, 0x8C05))
        lines = ["B " + s.bytes_from_bits(x["burst"]).hex() for x in slots]
        lines += ["C %06x" % s.int_from_bits(x["cach"]) for x in slots]
        got = self.run_ref(lines)
        n = len(slots)
        payloads = []
        for x, b, c in zip(slots, got[:n], got[n:]):
            f = b.split()
            self.assertEqual(f[1:5], ["1", "1", "3", "0"], b)            # slot type ok, CC 1, CSBK, no correction
            self.assertEqual(f[5], x["pdu"].hex())
            self.assertEqual(f[6:9], ["1", "1", "25"], b)               # CRC ok, parsed, C_ALOHA
            self.assertEqual(f[10], "8c05")
            g = c.split()
            self.assertEqual(g[1:5], ["0", "0", str(x["tc"]), str((1, 3, 3, 2)[x["slot"] % 4])], c)
            payloads.append(g[5])
        slc = self.run_ref(["L " + " ".join(payloads[0:4])])[0].split()
        self.assertEqual(slc, ["L", "1", "0000000"])

    def test_corpus(self):
        cases = s.corpus()
        got = self.run_ref(["B " + c["burst"] for c in cases])
        for c, line in zip(cases, got):
            f = line.split()
            st_ok, cc, dt, corr, pay, crc = f[1] == "1", int(f[2]), int(f[3]), int(f[4]), f[5], f[6] == "1"
            e = c["expect"]
            if e == "reject_slot_type":
                self.assertNotEqual((st_ok, cc, dt), (True, c["cc"], c["dt"]), c["name"])
                continue
            self.assertTrue(st_ok, c["name"])
            self.assertEqual((cc, dt), (c["cc"], c["dt"]), c["name"])
            if c["name"].startswith("aloha_version_"):
                self.assertEqual(int(f[13]), int(c["name"][-1]), c["name"])   # the parser reads the field back
            if c["name"].startswith("fec_") and e == "accept":
                self.assertEqual(corr, len(c["flips"]), c["name"])
            if e in ("accept", "accept_unknown", "accept_vendor", "accept_other_cc"):
                self.assertEqual(pay, c["pdu"], c["name"])
                self.assertTrue(crc, c["name"])
            elif e == "accept_data_header":
                self.assertFalse(crc, c["name"])                          # never valid under the CSBK mask
            else:
                self.assertFalse(crc, c["name"])                          # strict: every reject case fails the CRC

    # ---- Phase 10.12 (research/29k): BPTC(196,96) and Golay(20,8) conformance, error patterns by class ----
    # 361-1 B.1.1: a product of Hamming(15,11,3) rows and Hamming(13,9,3) columns; B.3.1: Golay(20,8), distance 8 with
    # the overall parity bit. The bursts are the independent generator's; the firmware's decoder must correct what the
    # code guarantees, and on everything else a strict receiver must never take a wrong payload as valid.

    @staticmethod
    def tx_pos(row, col):
        """The transmitted BPTC bit (0-195) holding code matrix bit (row, col): flat index 1 + 15 row + col."""
        return ((1 + 15 * row + col) * 181) % 196

    def bursts(self, pdu, flip_sets, st_flip_sets=None, cc=1, dt=s.DT_CSBK):
        info_pos = list(range(98)) + list(range(166, 264))
        st_pos = list(range(98, 108)) + list(range(156, 166))
        lines = []
        for i, flips in enumerate(flip_sets):
            b = s.burst(cc, dt, pdu)
            for f in flips:
                b[info_pos[f]] ^= 1
            for f in (st_flip_sets[i] if st_flip_sets else ()):
                b[st_pos[f]] ^= 1
            lines.append("B " + s.bytes_from_bits(b).hex())
        return [ln.split() for ln in self.run_ref(lines)]

    def good_pdu(self):
        return s.pdu_from(s.c_aloha(s.syscode("large", 3, 1, 1)))

    def test_bptc_clean_and_every_single_error(self):
        pdu = self.good_pdu()
        got = self.bursts(pdu, [()] + [(j,) for j in range(196)])
        self.assertEqual(got[0][4:7], ["0", pdu.hex(), "1"])               # clean: nothing corrected
        r3 = (0 * 181) % 196                                              # R(3): outside the code matrix
        for j, f in enumerate(got[1:]):
            self.assertEqual(f[5:7], [pdu.hex(), "1"], j)
            self.assertEqual(int(f[4]), 0 if j == r3 else 1, j)

    def test_bptc_two_errors_in_one_row_are_corrected(self):
        # Two errors in a row defeat its Hamming(15,11); each column then holds one, which the column code corrects
        pdu = self.good_pdu()
        sets = [(self.tx_pos(r, c1), self.tx_pos(r, c2)) for r in range(13) for c1, c2 in ((0, 14), (3, 7), (10, 11))]
        for f in self.bursts(pdu, sets):
            self.assertEqual(f[5:7], [pdu.hex(), "1"], f)

    def test_bptc_uncorrectable_never_passes_as_valid(self):
        # A 2x2 square (two rows and two columns with two errors each) is beyond a product of distance-3 codes; so is
        # random heavy damage. Whatever the decoder returns, a wrong payload must not pass the CRC (strict receiver)
        pdu = self.good_pdu()
        sq = [tuple(self.tx_pos(r, c) for r in rr for c in cc)
              for rr in ((0, 1), (2, 8), (5, 12)) for cc in ((0, 1), (4, 13), (9, 14))]
        rng = random.Random(1012)
        heavy = [tuple(rng.sample(range(196), k)) for k in range(4, 40) for _ in range(30)]
        got = self.bursts(pdu, sq + heavy)
        for f in got[:len(sq)]:
            self.assertTrue(f[4] == "-1" or f[5] != pdu.hex(), f)          # not silently "corrected" to the original
            self.assertFalse(f[5] != pdu.hex() and f[6] == "1", f)
        wrong_valid = [f for f in got if f[5] != pdu.hex() and f[6] == "1"]
        self.assertEqual(wrong_valid, [])
        print("# bptc uncorrectable: %d patterns, %d reported -1, %d decoded back to the original" %
              (len(got), sum(f[4] == "-1" for f in got), sum(f[5] == pdu.hex() for f in got)))

    def test_golay_corrects_three_and_detects_four(self):
        # Slot type Golay(20,8): every pattern of up to 3 errors corrected, for every data type; every pattern of 4
        # detected (distance 8: no codeword lies within 3 of a word 4 away from another)
        import itertools
        pdu = self.good_pdu()
        rng = random.Random(8)
        upto3 = [()] + [c for k in (1, 2, 3) for c in itertools.combinations(range(20), k)]
        for cc, dt in ((1, 3), (15, 0), (0, 15), (9, 6)):
            pats = upto3 if (cc, dt) == (1, 3) else rng.sample(upto3, 200)
            got = self.bursts(pdu, [()] * len(pats), pats, cc=cc, dt=dt)
            for p, f in zip(pats, got):
                self.assertEqual(f[1:4], ["1", str(cc), str(dt)], (cc, dt, p))
        four = list(itertools.combinations(range(20), 4))
        got = self.bursts(pdu, [()] * len(four), four)
        self.assertEqual([p for p, f in zip(four, got) if f[1] == "1"], [])

    def test_golay_beyond_four_never_reads_as_the_sent_type(self):
        # 5 to 20 errors: the decoder may find another codeword (that burst is then another kind), but never the one sent
        # without saying so: whatever it reports, it isn't "ok, CC 1, CSBK" by accident unless the pattern is a codeword
        pdu = self.good_pdu()
        rng = random.Random(9)
        pats = [tuple(rng.sample(range(20), k)) for k in range(5, 21) for _ in range(40)]
        got = self.bursts(pdu, [()] * len(pats), pats)
        same = [p for p, f in zip(pats, got) if f[1:4] == ["1", "1", "3"]]
        self.assertEqual(same, [])
        print("# golay 5-20 errors: %d patterns, %d detected, %d read as another type" %
              (len(pats), sum(f[1] == "0" for f in got), sum(f[1] == "1" for f in got)))

    def test_malformed_bursts(self):
        # FEC-clean bursts a strict receiver still refuses: reserved data types (361-1 Table 6.12: 12-15) and USBD (11)
        # decode cleanly at this layer, so refusing them is the driver's and engine's job (hrc7000DmrTest, t3MsTest);
        # a CSBK payload under another mask, and all-ones, fail the CSBK CRC
        pdu = self.good_pdu()
        for dt in (11, 12, 15):
            f = self.bursts(pdu, [()], dt=dt)[0]
            self.assertEqual(f[1:4], ["1", "1", str(dt)])
        for bad in (s.pdu_from(s.c_aloha(s.syscode("large", 3, 1, 1)), 0xCCCC), bytes([0xFF]) * 12):
            f = self.bursts(bad, [()])[0]
            self.assertEqual((f[4], f[6]), ("0", "0"), bad.hex())


if __name__ == "__main__":
    unittest.main()
