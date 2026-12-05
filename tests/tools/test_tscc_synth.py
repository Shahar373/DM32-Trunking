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


if __name__ == "__main__":
    unittest.main()
