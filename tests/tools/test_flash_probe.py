# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Tests of tools/dm32-flash-probe.py against a fake radio (no serial port, no stub, no real flash contents).

The fake answers SPI transactions the way the universal stub's op 0x05 would: JEDEC ID, status registers, an SFDP
table built here from the JESD216 layout, and reads of a synthetic 16 MB data flash. Every transaction is recorded,
so the tests also show that nothing but read opcodes ever reaches the "cable".

  python3 -m unittest discover -s tests/tools -v      (make test-tools)
"""
import contextlib
import hashlib
import io
import importlib.util
import os
import struct
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("probe", os.path.join(ROOT, "tools", "dm32-flash-probe.py"))
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

MEM = {"progmem": (0x04000000, True, None), "q128": (0x140A0000, True, 18)}
CAL_AT = 0xB3000


def sfdp_blob(erase_typ_count=2, erase_unit=1, erase_mult=2, pp_count=7, pp_mult=2, op4k=0x20):
    """A JESD216 SFDP space: header, one parameter header (basic table, ID 0xFF00, 16 DWORDs at 0x30), the table.
    Defaults: 4 KB erase typ 48 ms (3 x 16 ms) max 288 ms (x6); page program typ 512 us (8 x 64 us) max 3072 us."""
    dw = [0] * 16
    dw[0] = 0x1 | op4k << 8                                 # DW1: 4 KB erase supported, its opcode
    dw[1] = 128 * 1024 * 1024 - 1                            # DW2: 128 Mbit, bit 31 clear: bits - 1
    dw[7] = 12 | 0x20 << 8 | 15 << 16 | 0x52 << 24           # DW8: 4 KB 0x20, 32 KB 0x52
    dw[8] = 16 | 0xD8 << 8                                   # DW9: 64 KB 0xD8
    t1 = (erase_typ_count & 0x1F) | (erase_unit & 3) << 5    # 16 ms units for erase_unit 1
    t2 = 9 | 1 << 5                                          # 160 ms
    t3 = 18 | 1 << 5                                         # 304 ms
    dw[9] = erase_mult | t1 << 4 | t2 << 11 | t3 << 18       # DW10: max = 2 * (mult + 1) * typ
    dw[10] = pp_mult | 8 << 4 | (pp_count | 1 << 5) << 8 | (12 | 2 << 5) << 24   # DW11: 256 B page, 64 us units
    hdr = b"SFDP" + bytes([6, 1, 0, 0xFF])
    ph = bytes([0x00, 6, 1, 16]) + (0x30).to_bytes(3, "little") + b"\xFF"
    blob = bytearray(b"\xFF" * 0x100)
    blob[0:8] = hdr
    blob[8:16] = ph
    blob[0x30:0x30 + 64] = b"".join(struct.pack("<I", x) for x in dw)
    return bytes(blob)


class FakeRadio:
    def __init__(self, jedec=None, status=None, sfdp=None, cal_pages=(CAL_AT,), fw_head=None):
        self.jedec = jedec or {"progmem": bytes.fromhex("c84014"), "q128": bytes.fromhex("852018")}
        self.status = status or {"progmem": (0, 0, 0), "q128": (0, 0, 0)}
        self.sfdp = sfdp if sfdp is not None else {"progmem": sfdp_blob(), "q128": sfdp_blob()}
        self.data = bytearray(b"\xFF" * p.DATA_FLASH_SIZE)
        for i, a in enumerate(range(0x1000, 0xC9000, 0x1000)):
            self.data[a + 0xFFF] = 0x10 + (i % 0x80)          # other logical block IDs, never 2
        for a in cal_pages:
            self.data[a:a + 0xFFF] = bytes((a // 0x1000 + i) & 0xFF for i in range(0xFFF))
            self.data[a + 0xFFF] = 2
        if fw_head:
            self.data[0x711000:0x711000 + len(fw_head)] = fw_head
        self.log = []

    def spi(self, base, tx, rx_len, ser, cs):
        mem = next(k for k, v in MEM.items() if v[0] == base)
        self.log.append((mem, bytes(tx)))
        op = tx[0]
        if op == 0x9F:
            return self.jedec[mem]
        if op in (0x05, 0x35, 0x15):
            return bytes([self.status[mem][(0x05, 0x35, 0x15).index(op)]])
        a = tx[1] << 16 | tx[2] << 8 | tx[3]
        if op == 0x5A:
            return (self.sfdp[mem] + b"\xFF" * 0x200)[a:a + rx_len]
        if op == 0x03:
            return bytes(self.data[a:a + rx_len])
        raise AssertionError("the fake got opcode 0x%02X" % op)


def run(radio, cal=True, cal_addr=CAL_AT):
    lines = []
    link = p.ReadOnlyLink(radio, MEM)
    page = bytes(radio.data[CAL_AT:CAL_AT + 0x1000]) if cal is True else cal
    fails = p.probe(link, page, cal_addr, lines.append)
    return fails, lines, link


class ReadOnly(unittest.TestCase):
    def test_write_opcodes_refused(self):
        for tx, n in ((b"\x06", 0), (b"\x04", 0), (b"\x02\x70\x00\x00\x00", 0), (b"\x20\x70\x00\x00", 0),
                      (b"\xD8\x70\x00\x00", 0), (b"\xC7", 0), (b"\x60", 0), (b"\x01\x00", 0), (b"\x31\x00", 0),
                      (b"\x11\x00", 0), (b"\x98", 0), (b"\x50", 0), (b"\xB9", 0), (b"\x4B\xFF\xFF\xFF\xFF", 16),
                      (b"\x48\x00\x10\x00\xFF", 16), (b"", 1)):
            with self.assertRaises(p.Refused, msg=tx.hex()):
                p.ReadOnlyLink.check(tx, n)

    def test_read_shapes_checked(self):
        p.ReadOnlyLink.check(b"\x9F", 3)
        p.ReadOnlyLink.check(b"\x03\x00\x10\x00", 1024)
        for tx, n in ((b"\x9F", 4), (b"\x05\x00", 1), (b"\x03\x00\x10\x00", 1025), (b"\x03\x00\x10", 1),
                      (b"\x5A\x00\x00\x00", 8), (b"\x5A\x00\x00\x00\xFF", 257)):
            with self.assertRaises(p.Refused, msg=tx.hex()):
                p.ReadOnlyLink.check(tx, n)

    def test_refused_never_reaches_the_radio(self):
        r = FakeRadio()
        link = p.ReadOnlyLink(r, MEM)
        with self.assertRaises(p.Refused):
            link.spi("q128", b"\x06", 0)
        self.assertEqual(r.log, [])


class Probe(unittest.TestCase):
    def test_good_radio(self):
        r = FakeRadio()
        fails, lines, link = run(r)
        self.assertEqual(fails, 0, "\n".join(lines))
        self.assertEqual({tx[0] for _, tx in r.log}, {0x9F, 0x05, 0x35, 0x15, 0x5A, 0x03})
        text = "\n".join(lines)
        self.assertIn("[PASS] data flash JEDEC 852018", text)
        self.assertIn("[PASS] the firmware would load the page at 0x0B3000", text)
        self.assertIn("[PASS] the page on the radio equals cal_page.bin", text)
        self.assertIn("4 KB erase worst case 288 ms within the driver's 1000 ms", text)
        self.assertIn("page program worst case 3072 us", text)
        self.assertIn(hashlib.sha256(bytes(r.data[CAL_AT:CAL_AT + 0x1000])).hexdigest(), text)
        self.assertIn("0x711000 settings ring", text)

    def test_wrong_part(self):
        r = FakeRadio(jedec={"progmem": bytes.fromhex("c84014"), "q128": bytes.fromhex("c84018")})
        fails, lines, _ = run(r)
        self.assertEqual(fails, 1)
        self.assertTrue(any("[FAIL] data flash JEDEC c84018" in x for x in lines))

    def test_block_protection(self):
        for st, what in (((0x04, 0, 0), "BP0"), ((0, 0x40, 0), "CMP"), ((0, 0, 0x04), "WPS")):
            r = FakeRadio(status={"progmem": (0, 0, 0), "q128": st})
            fails, lines, _ = run(r)
            self.assertEqual(fails, 1, what)
            self.assertTrue(any(x.startswith("[FAIL] data flash: no block write-protected") for x in lines), what)

    def test_status_lock_and_failed_op(self):
        r = FakeRadio(status={"progmem": (0, 0, 0), "q128": (0x80, 0x04, 0)})   # SRP0, EP_FAIL
        fails, lines, _ = run(r)
        self.assertEqual(fails, 2, "\n".join(lines))

    def test_slow_erase_beyond_driver(self):
        blob = sfdp_blob(erase_typ_count=19, erase_unit=1, erase_mult=3)   # typ 320 ms, max 2560 ms
        r = FakeRadio(sfdp={"progmem": sfdp_blob(), "q128": blob})
        fails, lines, _ = run(r)
        self.assertEqual(fails, 1)
        self.assertTrue(any("[FAIL] 4 KB erase worst case 2560 ms" in x for x in lines))

    def test_wrong_erase_opcode(self):
        r = FakeRadio(sfdp={"progmem": sfdp_blob(), "q128": sfdp_blob(op4k=0x21)})
        fails, _, _ = run(r)
        self.assertEqual(fails, 1)

    def test_no_sfdp(self):
        r = FakeRadio(sfdp={"progmem": b"\xFF" * 0x100, "q128": b"\xFF" * 0x100})
        fails, lines, _ = run(r)
        self.assertEqual(fails, 0)
        self.assertTrue(any("no SFDP table" in x for x in lines))

    def test_two_cal_pages(self):
        r = FakeRadio(cal_pages=(0x5000, CAL_AT))
        fails, lines, _ = run(r)
        self.assertGreaterEqual(fails, 2)       # not exactly one, and the first is not 0xB3000
        self.assertTrue(any("0x005000, 0x0B3000" in x for x in lines))

    def test_cal_page_differs(self):
        r = FakeRadio()
        fails, lines, _ = run(r, cal=b"\x00" * 0x1000)
        self.assertEqual(fails, 1)
        self.assertTrue(any(x.startswith("[FAIL] the page on the radio equals cal_page.bin") for x in lines))

    def test_fw_area_reported(self):
        r = FakeRadio(fw_head=b"\x12\x34")
        _, lines, _ = run(r)
        self.assertTrue(any("0x711000" in x and "holds data: 1234" in x for x in lines))


class Main(unittest.TestCase):
    def test_report_inside_git_refused(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            p.main(["COM4", "--upstream", ROOT, "--report", os.path.join(ROOT, "build", "probe.txt")])

    def test_short_cal_page_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "cal.bin")
            with open(f, "wb") as fh:
                fh.write(b"\x00" * 100)
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                p.main(["COM4", "--upstream", ROOT, "--cal-page", f])


if __name__ == "__main__":
    unittest.main()


UPSTREAM_STUB = os.path.join(ROOT, "upstream", "RadioFoundry", "stub")


@unittest.skipUnless(os.path.isfile(os.path.join(UPSTREAM_STUB, "stubtool.py")), "upstream submodule not checked out")
class ThroughUpstreamStubtool(unittest.TestCase):
    """The probe's link over upstream's real stubtool.Radio (boot ROM greeting, stub load with --slow-cable, CONFIG with
    no board, framed SPI requests), against upstream's own FakeRadio emulation: the same path as on the lab PC."""

    def test_reads_through_the_real_protocol(self):
        import sys
        sys.path.insert(0, UPSTREAM_STUB)
        import stubtool
        data = bytearray(b"\xff" * p.DATA_FLASH_SIZE)
        for a in range(0x1000, 0xC9000, 0x1000):
            data[a + 0xFFF] = 0x10
        data[CAL_AT:CAL_AT + 0xFFF] = bytes(i & 0xFF for i in range(0xFFF))
        data[CAL_AT + 0xFFF] = 2
        stub = bytes(range(256)) * 7
        fake = stubtool.FakeRadio({"progmem": b"\x11" * 0x100000, "q128": bytes(data)}, stub_len=len(stub))
        radio = stubtool.Radio(fake, log=lambda *a: None)
        radio.start(wait=2, stub=stub, slow=True)
        radio.configure(None)
        link = p.ReadOnlyLink(radio, stubtool.MEM)
        self.assertEqual(link.jedec("progmem").hex(), "c84014")
        self.assertEqual(p.cal_scan(link), [CAL_AT])
        self.assertEqual(link.read("q128", CAL_AT, 0x1000), bytes(data[CAL_AT:CAL_AT + 0x1000]))
        self.assertEqual(fake.errors, [])
        self.assertEqual(getattr(fake, "writes", []), [])      # no erase or program reached the emulated flash
        self.assertEqual(fake.pokes, [])                       # and no memory write
