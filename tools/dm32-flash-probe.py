#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Read-only flash probe of a DM-32UV from RAM, through the boot ROM and upstream's universal stub (no flashing).

It answers, before any image is written, the questions the first boot of RadioFoundry would answer only after:
  - does each flash answer its JEDEC ID, and is it the part this radio is known to carry;
  - are any blocks write-protected (status registers), which would make the firmware's writes above 0x700000 fail;
  - what does the chip itself say about its erase and program times (SFDP, JESD216), against the driver's busy limits;
  - does the firmware's calibration scan (first 4 KB page in 0x1000..0xC8FFF whose last byte is 2) find the page the
    backup verifier found, with the same SHA-256 as cal_page.bin;
  - what the firmware's own areas (0x700000 and up) hold now.

How it reaches the radio: exactly as the owner's backups did (stubtool.Radio.start with --slow-cable, then configure()
with no board, so the stub refuses every write by itself). On top of that, every SPI transaction goes through
ReadOnlyLink, which allows only these opcodes and lengths:
    9F JEDEC ID (3 bytes)   05 / 35 / 15 status registers 1-3 (1 byte)   5A SFDP (address, dummy, <= 256 bytes)
    03 read (address, <= 1024 bytes per request, as stubtool.py reads)
Write enable, program, erase, status writes and anything else are refused before they reach the cable. No PEEK, POKE,
CALL or WRITE request is ever sent. The unique ID (4B) is not read: it identifies the radio and is not needed.

Upstream (RadioFoundry at the pinned commit) is used as a library and is not modified. Facts: upstream
docs/spec/hardware-dm32.md 10, 10.1, 11.1, 13.3; platform/hrc7000/flash_spi0.c; drivers/flash/spi_nor/spi_nor.c;
drivers/cal/baofeng/baofeng_cal.c. SFDP layout: JEDEC JESD216 (basic flash parameter table).

    py tools\\dm32-flash-probe.py COM4 --upstream C:\\dm32\\RadioFoundry --slow-cable \\
        --cal-page C:\\dm32\\backup\\cal_page.bin --cal-addr 0xB3000 --report C:\\dm32\\logs\\flash-probe.txt
"""
import argparse
import hashlib
import os
import subprocess
import sys

DATA, PROG = "q128", "progmem"
EXPECT_JEDEC = {PROG: "c84014", DATA: "852018"}       # this radio (hardware/DEVICE_PROFILE.md)
DATA_FLASH_SIZE = 0x1000000
CAL_FIRST, CAL_END, CAL_PAGE, CAL_ID = 0x1000, 0xC9000, 0x1000, 2
# The firmware's areas on the DM-32UV (boards/dm32/board.c flash_map, write floor 0x700000)
FW_AREAS = [(0x700000, "open-firmware EEPROM image"), (0x710000, "decoded calibration copy (read only)"),
            (0x711000, "settings ring"), (0x719000, "sector journal"), (0x71E000, "stub write-test sectors"),
            (0x720000, "open-firmware flash image"), (0xF00000, "native codeplug")]
# drivers/flash/spi_nor/spi_nor.c: busy polls of 1 ms each (plus the status reads)
DRIVER_PROGRAM_MS, DRIVER_ERASE_MS = 20, 1000
MAX_READ, MAX_SFDP = 1024, 256        # stubtool.py CHUNK: the read size the backups used


class Refused(Exception):
    pass


class ReadOnlyLink:
    """The only way this tool talks to a flash: SPI transactions whose opcode and lengths are on the read list."""

    def __init__(self, radio, mem_table):
        self._radio = radio
        self._mem = mem_table
        self.sent = []          # (mem, opcode) of every transaction, for the report and the tests

    @staticmethod
    def check(tx, rx_len):
        if not tx:
            raise Refused("empty SPI transaction")
        op = tx[0]
        if op == 0x9F and len(tx) == 1 and rx_len == 3:
            return
        if op in (0x05, 0x35, 0x15) and len(tx) == 1 and rx_len == 1:
            return
        if op == 0x5A and len(tx) == 5 and 0 < rx_len <= MAX_SFDP:
            return
        if op == 0x03 and len(tx) == 4 and 0 < rx_len <= MAX_READ:
            return
        raise Refused("SPI opcode 0x%02X with %d command bytes and %d reply bytes is not on the read-only list"
                      % (op, len(tx), rx_len))

    def spi(self, mem, tx, rx_len):
        tx = bytes(tx)
        self.check(tx, rx_len)
        base, ser, cs = self._mem[mem][0], self._mem[mem][1], self._mem[mem][2]
        self.sent.append((mem, tx[0]))
        return bytes(self._radio.spi(base, tx, rx_len, ser, cs))

    def jedec(self, mem):
        return self.spi(mem, b"\x9F", 3)

    def status(self, mem, n):
        return self.spi(mem, bytes([{1: 0x05, 2: 0x35, 3: 0x15}[n]]), 1)[0]

    def sfdp(self, mem, addr, n):
        return self.spi(mem, bytes([0x5A, addr >> 16 & 0xFF, addr >> 8 & 0xFF, addr & 0xFF, 0xFF]), n)

    def read(self, mem, addr, n):
        out = b""
        while n > 0:
            k = min(n, MAX_READ)
            out += self.spi(mem, bytes([0x03, addr >> 16 & 0xFF, addr >> 8 & 0xFF, addr & 0xFF]), k)
            addr += k
            n -= k
        return out


def decode_status(sr1, sr2, sr3):
    """Status registers 1-2 (05h, 35h) and the third register (15h: SR3 on GD / Winbond parts, the Configure Register on
    the Puya PY25Q128HA). Layout from the PY25Q128HA datasheet rev 1.7, Status Register and Configure Register tables:
    SR1 b0 WIP, b1 WEL, b2-6 BP0-BP4, b7 SRP0; SR2 b0 SRP1, b1 QE, b2 EP_FAIL, b3-5 LB1-LB3, b6 CMP, b7 SUS;
    15h b2 WPS. The chip blocks writes when any BP bit or CMP is set (WPS=0), and with WPS=1 every block is locked at
    power-up until a Global Block Unlock (98h), which the firmware's driver never sends. Either way a program or erase
    is dropped by the chip, and spi_nor.c does not read it back: the firmware's settings would not be kept."""
    bp = (sr1 >> 2) & 0x1F
    cmp_ = (sr2 >> 6) & 1
    wps = (sr3 >> 2) & 1
    return {
        "busy": sr1 & 1, "wel": (sr1 >> 1) & 1, "bp": bp, "srp0": (sr1 >> 7) & 1,
        "srp1": sr2 & 1, "qe": (sr2 >> 1) & 1, "ep_fail": (sr2 >> 2) & 1, "lb": (sr2 >> 3) & 7, "cmp": cmp_,
        "sus": (sr2 >> 7) & 1, "sr3": sr3, "wps": wps, "protected": bp != 0 or cmp_ != 0 or wps != 0,
    }


def parse_sfdp(read):
    """read(addr, n) -> bytes of the SFDP space. Returns the basic flash parameter table's facts, or None if the chip
    has no SFDP. JESD216 layout: header 'SFDP', parameter headers of 8 bytes from offset 8, the basic table's ID 0xFF00."""
    hdr = read(0, 8)
    if hdr[:4] != b"SFDP":
        return None
    nph = hdr[6] + 1
    out = {"rev": "%d.%d" % (hdr[5], hdr[4])}
    for i in range(min(nph, 8)):
        ph = read(8 + 8 * i, 8)
        pid = ph[7] << 8 | ph[0]
        if pid != 0xFF00:
            continue
        length = min(ph[3], 20)
        ptp = ph[4] | ph[5] << 8 | ph[6] << 16
        tbl = read(ptp, 4 * length)
        dw = lambda n: int.from_bytes(tbl[4 * (n - 1):4 * n], "little") if n <= length else None  # noqa: E731
        d1, d2 = dw(1), dw(2)
        out["erase_4k"] = (d1 & 3) == 1
        out["erase_4k_op"] = (d1 >> 8) & 0xFF
        out["size_bytes"] = ((d2 + 1) // 8) if not d2 >> 31 else (1 << ((d2 & 0x7FFFFFFF) - 3))
        types = []
        for d in (dw(8), dw(9)):
            if d is None:
                continue
            for k in (0, 2):
                exp, op = (d >> (8 * k)) & 0xFF, (d >> (8 * (k + 1))) & 0xFF
                if exp:
                    types.append({"size": 1 << exp, "op": op})
        d10, d11 = dw(10), dw(11)
        if d10 is not None:
            mult = 2 * ((d10 & 0xF) + 1)
            for j, t in enumerate(types[:4]):
                f = (d10 >> (4 + 7 * j)) & 0x7F
                typ = ((f & 0x1F) + 1) * (1, 16, 128, 1000)[(f >> 5) & 3]
                t["typ_ms"], t["max_ms"] = typ, typ * mult
        out["erase_types"] = types
        if d11 is not None:
            pmult = 2 * ((d11 & 0xF) + 1)
            out["page_size"] = 1 << ((d11 >> 4) & 0xF)
            pp_typ_us = (((d11 >> 8) & 0x1F) + 1) * (64 if (d11 >> 13) & 1 else 8)
            out["pp_typ_us"], out["pp_max_us"] = pp_typ_us, pp_typ_us * pmult
            ce = (d11 >> 24) & 0x7F
            out["chip_erase_typ_ms"] = ((ce & 0x1F) + 1) * (16, 256, 4000, 64000)[(ce >> 5) & 3]
        return out
    return out


def cal_scan(link):
    """The firmware's scan (baofeng_cal.c bf_cal_load): the first page in 0x1000..0xC8FFF whose last byte is 2, and every
    page that has that ID (the verifier's 'exactly one' rule)."""
    hits = []
    for a in range(CAL_FIRST, CAL_END, CAL_PAGE):
        if link.read(DATA, a + CAL_PAGE - 1, 1)[0] == CAL_ID:
            hits.append(a)
    return hits


def in_git_tree(path):
    d = os.path.dirname(os.path.abspath(path)) or "."
    while not os.path.isdir(d):
        d = os.path.dirname(d)
    try:
        r = subprocess.run(["git", "-C", d, "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
    except OSError:
        return False
    return r.returncode == 0 and r.stdout.strip() == "true"


def probe(link, cal_page=None, cal_addr=None, out=print):
    """Runs every check through `link`; returns the number of FAIL lines."""
    fails = 0

    def res(ok, text):
        nonlocal fails
        tag = {True: "PASS", False: "FAIL", None: "INFO"}[ok]
        fails += ok is False
        out("[%s] %s" % (tag, text))

    for mem, name in ((PROG, "program flash"), (DATA, "data flash")):
        jid = link.jedec(mem).hex()
        res(jid == EXPECT_JEDEC[mem], "%s JEDEC %s (expected %s)" % (name, jid, EXPECT_JEDEC[mem]))
        st = decode_status(link.status(mem, 1), link.status(mem, 2), link.status(mem, 3))
        out("       SR1 BP=0x%02X SRP0=%d WEL=%d BUSY=%d; SR2 SRP1=%d QE=%d EP_FAIL=%d LB=%d CMP=%d SUS=%d; 15h=0x%02X WPS=%d"
            % (st["bp"], st["srp0"], st["wel"], st["busy"], st["srp1"], st["qe"], st["ep_fail"], st["lb"], st["cmp"],
               st["sus"], st["sr3"], st["wps"]))
        res(not st["busy"], "%s not busy" % name)
        if mem == DATA:
            res(not st["protected"], "data flash: no block write-protected (BP bits, CMP and WPS clear), so the "
                "firmware's writes at 0x700000 and up are not blocked by the chip")
            res(not (st["srp0"] or st["srp1"]), "data flash status registers not locked (SRP0/SRP1 clear)")
            res(not st["sus"] and not st["ep_fail"], "data flash: no suspended or failed erase/program (SUS, EP_FAIL clear)")
            if st["lb"]:
                out("       security-register lock bits set (LB=%d): factory-locked, not used by the firmware" % st["lb"])
        else:
            res(None, "program flash protection bits as read (the Baofeng bootloader and the boot ROM route manage it)")
        s = parse_sfdp(lambda a, n: link.sfdp(mem, a, n))
        if s is None:
            res(None, "%s: no SFDP table (the driver does not need one)" % name)
            continue
        out("       SFDP %s: %d bytes, 4 KB erase %s (opcode 0x%02X)" % (
            s["rev"], s.get("size_bytes", 0), "yes" if s.get("erase_4k") else "no", s.get("erase_4k_op", 0)))
        for t in s.get("erase_types", []):
            out("       erase %6d B opcode 0x%02X typ %s ms max %s ms" % (t["size"], t["op"], t.get("typ_ms", "?"), t.get("max_ms", "?")))
        if "pp_max_us" in s:
            out("       page %d B program typ %d us max %d us; chip erase typ %d ms" % (
                s["page_size"], s["pp_typ_us"], s["pp_max_us"], s["chip_erase_typ_ms"]))
        if mem == DATA:
            res(s.get("size_bytes") == DATA_FLASH_SIZE, "data flash size from SFDP is 16 MB (the driver takes it from the "
                "JEDEC capacity byte 0x18)")
            res(s.get("erase_4k") and s.get("erase_4k_op") == 0x20, "4 KB sector erase is opcode 0x20, as the driver sends")
            e4 = next((t for t in s.get("erase_types", []) if t["size"] == 4096 and "max_ms" in t), None)
            if e4:
                res(e4["max_ms"] <= DRIVER_ERASE_MS, "4 KB erase worst case %d ms within the driver's %d ms busy limit"
                    % (e4["max_ms"], DRIVER_ERASE_MS))
            if "pp_max_us" in s:
                res(s["pp_max_us"] <= DRIVER_PROGRAM_MS * 1000, "page program worst case %d us within the driver's %d ms limit"
                    % (s["pp_max_us"], DRIVER_PROGRAM_MS))

    hits = cal_scan(link)
    out("       calibration pages (last byte 2): %s" % (", ".join("0x%06X" % a for a in hits) or "none"))
    res(len(hits) == 1, "exactly one calibration page, as the firmware's scan takes the first one")
    if hits:
        page = link.read(DATA, hits[0], CAL_PAGE)
        sha = hashlib.sha256(page).hexdigest()
        out("       page 0x%06X SHA-256 %s" % (hits[0], sha))
        if cal_addr is not None:
            res(hits[0] == cal_addr, "the firmware would load the page at 0x%06X (expected 0x%06X)" % (hits[0], cal_addr))
        if cal_page is not None:
            res(page == cal_page, "the page on the radio equals cal_page.bin from the backup")
    for addr, what in FW_AREAS:
        head = link.read(DATA, addr, 16)
        out("       0x%06X %-36s %s" % (addr, what, "blank" if head == b"\xff" * 16 else "holds data: " + head.hex()))
    return fails


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("port")
    ap.add_argument("--upstream", required=True, help="RadioFoundry checkout at the pinned commit (its stub/stubtool.py)")
    ap.add_argument("--slow-cable", action="store_true", help="as the backups: answer the boot ROM every 30 ms")
    ap.add_argument("--wait", type=int, default=120, help="seconds to wait for the radio to be switched on")
    ap.add_argument("--cal-page", help="cal_page.bin from the verified backup, to compare with the radio's page")
    ap.add_argument("--cal-addr", type=lambda s: int(s, 0), help="the page's address found by the verifier, e.g. 0xB3000")
    ap.add_argument("--report", help="also write the report to this file (never inside a Git working tree)")
    a = ap.parse_args(argv)
    if a.report and in_git_tree(a.report):
        ap.error("--report is inside a Git working tree: the report holds radio data, keep it with the private logs")
    cal = None
    if a.cal_page:
        with open(a.cal_page, "rb") as f:
            cal = f.read()
        if len(cal) != CAL_PAGE:
            ap.error("--cal-page is %d bytes, not 4096" % len(cal))
    sys.path.insert(0, os.path.join(os.path.abspath(a.upstream), "stub"))
    import serial
    import stubtool
    for name in ("Radio", "open_port", "MEM", "LOAD_ADDR", "settle"):
        if not hasattr(stubtool, name):
            print("upstream stubtool.py has no %s: not the pinned commit? Nothing was sent." % name, file=sys.stderr)
            return 2
    lines = []

    def out(s):
        print(s)
        lines.append(s)
    port = stubtool.open_port(serial, a.port)
    try:
        radio = stubtool.Radio(port)
        print("radio OFF, cable in: switch it ON now (waiting up to %d s)" % a.wait)
        radio.start(a.wait, None, stubtool.LOAD_ADDR, slow=a.slow_cable, board=None)
        radio.configure(None)               # no board: the stub refuses every write (stub/README.md)
        link = ReadOnlyLink(radio, stubtool.MEM)
        fails = probe(link, cal, a.cal_addr, out)
        out("transactions sent: %d, opcodes %s" % (len(link.sent), " ".join(sorted({"%02X" % o for _, o in link.sent}))))
        out("RESULT: %s" % ("all checks passed" if not fails else "%d check(s) FAILED" % fails))
    finally:
        stubtool.settle(port)
        port.close()
    print("Switch the radio OFF and ON: it starts its own firmware. Nothing was written.")
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
