#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline preparation of a lab install on the DM-32UV: checks every file and writes the files the install, its check
and the return to stock need. No radio, no serial port.

Inputs: the verified backup's progmem.bin, the official stock file, the lab image and the SHA-256 the repository's
manifest gives for it (hardware/install-kit/MANIFEST.txt), and the upstream checkout (stubtool.py's board check).

Checks (any FAIL: nothing is written):
  - the dump is 1 MB; the stock file has SHA-256 aff6b4dc…52dd and the BFUV32-V2 header; its image (from byte 0x100)
    equals the dump's application area from 0xC000: the radio runs exactly that file;
  - the dump's codec slot (0xE8000) does not hold RadioFoundry's slot magic, so the firmware will not take stock bytes
    there for a codec (upstream platform/hrc7000/codec_slot.h, "DDRC");
  - the lab image has the manifest's SHA-256, is a raw image (not BFUV32-V2-wrapped: stubtool --write-app would put
    the header at 0xC000), fits 0xC000..0x100000, is a RadioFoundry build for the DM-32UV (stubtool.image_board_check);
  - the write itself, rehearsed offline: upstream's real stubtool.Radio against its FakeRadio emulation of the radio
    (universal stub, CONFIG dm32, sector writes with CRC read-back), first unpatched (does upstream's first-stage check
    refuse? on a stock DM-32UV it does: research/17), then through tools/dm32-stubtool.py, which must leave exactly
    expected_progmem.bin; then the route-A restore of app_from_dump.bin, which must leave exactly the dump;
Writes, into --out (never inside a Git working tree):
  app_from_dump.bin      the dump's application area 0xC000..0x100000: the primary return to stock (route A writes
                         it back, and the radio is then byte-identical to the backup)
  expected_progmem.bin   the dump with the lab image (padded with 0xFF to whole sectors, as write_image does) at
                         0xC000: what --verify-progmem must find after the install
  PREP.txt               SHA-256 of every file and the plan, for the lab log

  py tools\\dm32-install-prep.py --upstream C:\\dm32\\RadioFoundry --progmem C:\\dm32\\backup\\read1\\progmem.bin \\
      --stock C:\\dm32\\stock\\DM32_NRF_049_20251017.bin --image C:\\dm32\\fw\\rfoundry_dm32_rx-only-lab.bin \\
      --image-sha256 <from MANIFEST.txt> --out C:\\dm32\\fw
"""
import argparse
import hashlib
import os
import subprocess
import sys

PROGMEM_SIZE, APP_START, APP_END, SECTOR = 0x100000, 0xC000, 0x100000, 0x1000
STOCK_SHA256 = "aff6b4dc09dcce45847173defba26e94157cc628af86826e21e5af227bdc52dd"
STOCK_HEADER = b"BFUV32-V2"
CODEC_SLOT, CODEC_MAGIC = 0xE8000, (0x43524444).to_bytes(4, "little")   # "DDRC"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def in_git_tree(path):
    d = os.path.abspath(path)
    while not os.path.isdir(d):
        d = os.path.dirname(d)
    try:
        r = subprocess.run(["git", "-C", d, "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True)
    except OSError:
        return False
    return r.returncode == 0 and r.stdout.strip() == "true"


# The firmware's settings ring and sector journal on the DM-32UV (boards/dm32/board.c), and the magics of its records
# (core/storage/storage.h, storage.c): what storage_init() finds there decides whether the first boot writes at all
STORE_START, STORE_END, SLOT = 0x711000, 0x71B000, 256
OUR_MAGICS = (b"OSET", b"OJNL", b"OJN2")


def first_boot(q128):
    """Upstream docs/spec/settings-store.md 5 (foreign region guard, ownership mark), from the data flash dump:
    returns (kind, text). 'blank': storage_init() programs one ownership record (256 bytes at 0x711000), the only data
    flash write a first boot makes by itself. 'foreign': other bytes and none of ours, so every erase and program there
    is refused and the settings stay in RAM: the first boot writes nothing. 'ours': records of RadioFoundry already."""
    region = q128[STORE_START:STORE_END]
    if region == b"\xff" * len(region):
        return "blank", ("settings ring and journal 0x711000..0x71AFFF are blank: the first boot programs one ownership "
                         "record at 0x711000 (256 bytes), its only data flash write by itself; later saves stay in "
                         "0x711000..0x71AFFF")
    if any(region[a:a + 4] in OUR_MAGICS for a in range(0, len(region), SLOT)):
        return "ours", "0x711000..0x71AFFF already holds RadioFoundry records (unexpected on a radio that only ran stock)"
    return "foreign", ("0x711000..0x71AFFF holds other firmware's bytes: the region is foreign, the firmware refuses every "
                       "write there and keeps settings in RAM only; the first boot writes nothing to the data flash")


def load_wrapper():
    import importlib.util
    spec = importlib.util.spec_from_file_location("dm32_stubtool", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                                  "dm32-stubtool.py"))
    w = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(w)
    return w


def emulated_radio(st, progmem):
    """Upstream's FakeRadio holding this program flash, powered on with the universal stub and configured for dm32."""
    univ = st.stub_univ_image()
    lay = st.univ_layout(univ)
    fake = st.FakeRadio({"progmem": bytes(progmem), "q128": b"\xff" * 0x1000000},
                        stub_len=(len(univ) + st.BLOCK - 1) // st.BLOCK * st.BLOCK)
    fake.univ = {"run": 0x30000, "end": lay[1], "board": 0, "flags": 0, "honor": True}
    radio = st.Radio(fake, log=lambda *a: None)
    radio.start(wait=2, board="dm32", slow=True)
    radio.configure("dm32")
    return fake, radio


def rehearse(st, w, progmem, image, files, out=print):
    """The install and the restore, written to an emulated radio by upstream's own code. Returns the number of FAILs."""
    fails = 0

    def res(ok, what):
        nonlocal fails
        out(("[PASS] " if ok else "[FAIL] ") + what)
        fails += not ok
    head = bytes(progmem[APP_START:APP_START + 4])
    vendor = head == st.STAGE_MAGIC
    out("[INFO] 0x%X holds %s%s" % (APP_START, head.hex(), ": upstream's STAGE_MAGIC, here the stock application's entry "
                                    "word (the DM-32UV has no RadioFoundry first stage)" if vendor else ""))
    orig = getattr(st.Radio, "_dm32_orig_write_image", st.Radio.write_image)
    fake, radio = emulated_radio(st, progmem)
    try:
        orig(radio, image)
        refused = None
    except st.DumpError as e:
        refused = str(e)
    if refused:
        out("[INFO] plain upstream stubtool --write-app on this flash: REFUSED before writing (%s)" % refused[:90])
    else:
        out("[INFO] plain upstream stubtool --write-app on this flash: accepted")
    res(not vendor or (refused is not None and "first stage" in refused and fake.images["progmem"] == bytes(progmem)),
        "rehearsal: upstream's refusal is reproduced exactly when 0x%X holds the vendor entry, with nothing written" % APP_START)
    lines = []
    state = w.install(st, out=lines.append)
    fake, radio = emulated_radio(st, progmem)
    try:
        radio.write_image(image)
        err = None
    except st.DumpError as e:
        err = str(e)
    res(err is None and fake.images["progmem"] == files["expected_progmem.bin"] and not fake.errors,
        "rehearsal: install through tools/dm32-stubtool.py leaves exactly expected_progmem.bin%s" % (": " + err if err else ""))
    for line in lines:
        out("[INFO] " + line)
    try:
        radio.write_image(files["app_from_dump.bin"])
        err = None
    except st.DumpError as e:
        err = str(e)
    res(err is None and fake.images["progmem"] == bytes(progmem) and not fake.errors,
        "rehearsal: restore (route A, app_from_dump.bin) leaves exactly the backup%s" % (": " + err if err else ""))
    return fails


def check(progmem, stock, image, image_sha, board_check, out=print):
    """Returns (fails, derived files as {name: bytes}). board_check(image) -> None or the reason it is refused."""
    fails = 0

    def res(ok, text):
        nonlocal fails
        fails += not ok
        out("[%s] %s" % ("PASS" if ok else "FAIL", text))

    res(len(progmem) == PROGMEM_SIZE, "dump progmem.bin is 1 MB (%d bytes)" % len(progmem))
    res(sha(stock) == STOCK_SHA256, "stock file SHA-256 %s" % sha(stock))
    res(stock[:len(STOCK_HEADER)] == STOCK_HEADER, "stock file starts with BFUV32-V2")
    stock_app = stock[0x100:]
    res(0 < len(stock_app) <= APP_END - APP_START and progmem[APP_START:APP_START + len(stock_app)] == stock_app,
        "the dump's application area equals the stock image (%d bytes): the radio runs exactly this file" % len(stock_app))
    tail = progmem[APP_START + len(stock_app):APP_END]
    out("[INFO] dump 0x%X..0x100000 after the stock image: %s" % (
        APP_START + len(stock_app), "blank" if tail == b"\xff" * len(tail) else "holds data (kept as it is by the install)"))
    res(progmem[CODEC_SLOT:CODEC_SLOT + 4] != CODEC_MAGIC, "no RadioFoundry codec-slot magic at 0x%X in the dump" % CODEC_SLOT)

    res(sha(image) == image_sha.lower(), "lab image SHA-256 %s equals the manifest's" % sha(image))
    res(image[:len(STOCK_HEADER)] != STOCK_HEADER, "lab image is raw, not BFUV32-V2-wrapped")
    n = -(-len(image) // SECTOR) * SECTOR
    res(0 < len(image) and APP_START + n <= APP_END, "lab image fits the application area: %d bytes, %d sectors, "
        "0x%X..0x%X" % (len(image), n // SECTOR, APP_START, APP_START + n))
    res(image[:4] != b"\x00" * 4 and len(set(image[:64])) >= 2, "lab image start looks like code (stubtool's own check)")
    why = board_check(image)
    res(why is None and b"RadioFoundry" in image, "lab image is a RadioFoundry build for the DM-32UV%s" % (": " + why if why else ""))
    back = progmem[APP_START:APP_END]
    why = board_check(back)
    res(why is None and back[:len(STOCK_HEADER)] != STOCK_HEADER and len(set(back[:64])) >= 2,
        "restore file (the dump's application area) passes stubtool's checks with --board dm32, no --force%s"
        % (": " + why if why else ""))
    if fails:
        return fails, {}
    expected = bytearray(progmem)
    expected[APP_START:APP_START + n] = image + b"\xff" * (n - len(image))
    return 0, {"app_from_dump.bin": bytes(progmem[APP_START:APP_END]), "expected_progmem.bin": bytes(expected)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("upstream", "progmem", "stock", "image", "image-sha256", "out"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--q128", help="the verified data flash dump: predicts whether the first boot writes the data flash")
    a = ap.parse_args(argv)
    if in_git_tree(a.out):
        ap.error("--out is inside a Git working tree: these files hold the radio's own firmware")
    sys.path.insert(0, os.path.join(os.path.abspath(a.upstream), "stub"))
    import stubtool
    data = {}
    for k in ("progmem", "stock", "image"):
        with open(getattr(a, k), "rb") as f:
            data[k] = f.read()
    lines = []

    def out(s):
        print(s)
        lines.append(s)
    fails, files = check(data["progmem"], data["stock"], data["image"], a.image_sha256,
                         lambda img: stubtool.image_board_check(img, "dm32"), out)
    if not fails:
        fails += rehearse(stubtool, load_wrapper(), data["progmem"], data["image"], files, out)
    if a.q128:
        with open(a.q128, "rb") as f:
            q = f.read()
        if len(q) != 0x1000000:
            out("[FAIL] --q128 is %d bytes, not 16 MB" % len(q))
            fails += 1
        else:
            out("[INFO] first boot (%s): %s" % first_boot(q))
    if fails:
        out("RESULT: %d check(s) FAILED: nothing written" % fails)
        return 1
    os.makedirs(a.out, exist_ok=True)
    for name, b in files.items():
        p = os.path.join(a.out, name)
        if os.path.exists(p):
            with open(p, "rb") as f:
                old = f.read()
            if old != b:
                out("[FAIL] %s exists and differs: not overwritten (move it away and run again)" % p)
                return 1
        else:
            with open(p, "wb") as f:
                f.write(b)
        out("[OK]   %s  SHA-256 %s" % (name, sha(b)))
    out("RESULT: all checks passed")
    with open(os.path.join(a.out, "PREP.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
