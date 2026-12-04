#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline preparation of the System Manager upgrade (research/28): from the installed codec baseline (the lab RX-only
image + the owner's NRF-049 codec, CODEC_MANIFEST.txt) to the integrated image (the rx-only-sysmgr application + the
same codec slot), and the way back. No radio, no serial port. Nothing proprietary is written to Git: --out must be
outside any Git working tree.

Inputs: the verified backup (progmem.bin); in --fw the codec install's files (expected_codec_progmem.bin = what the
radio holds now, app_from_dump.bin = the way back to stock) and the installed codec image
(rfoundry_dm32_rx-only-lab_codec.bin = the rollback image); the System Manager application image; the owner's
codec-merged System Manager image (made with upstream's hrc7000_codec.py from their own stock file); the repository's
MANIFEST.txt, CODEC_MANIFEST.txt and SYSMGR_MANIFEST.txt (read only); the upstream checkout.

Checks (any FAIL: nothing is written):
  1. the System Manager image, the lab image and the installed codec image have their manifests' SHA-256 values;
  2. the merged image passes tools/dm32-codec-check.py against the System Manager image (application byte-identical,
     0xFF padding, slot header, bounds, CRC, relocations, tag 49), and its codec code and tables have the codec map's
     SHA-256 values;
  3. the codec slot of the merged image is byte-identical to the installed one (0xE8000..0x100000), and the merged image
     equals the System Manager image + 0xFF + that slot (a second derivation, without the stock file);
  4. the layout: the application ends below the slot with no shared sector (the margin is reported), the bootloader
     0x0000..0xBFFF is outside every write;
  5. expected_codec_progmem.bin is exactly the backup with the lab image and then the codec image written (the
     radio's program flash now, as Test-Dm32Progmem -Against codec showed);
  6. the program flash after the upgrade: bootloader identical to the backup, the slot identical to the installed
     one, only application sectors changed;
  7. rehearsals with upstream's real stubtool.Radio on its FakeRadio, through tools/dm32-stubtool.py, with a data flash
     of random content (calibration page included) that must come out unchanged:
     a. the upgrade (--keep-from 0xE8000) over the codec baseline -> exactly expected_sysmgr_progmem.bin, every sector
        written below 0xE8000;
     b. the upgrade interrupted half-way -> bootloader and codec slot intact; the same upgrade again completes it;
     c. the upgrade interrupted, then the rollback instead -> exactly the codec baseline;
     d. refusals before any write: the upgrade over the lab image without codec, over the RX-only recovery state, over
        the stock flash;
     e. the rollback (the installed codec image, --keep-from 0xE8000) from the upgraded state -> exactly
        expected_codec_progmem.bin;
     f. the rollback interrupted, then run again -> exactly the codec baseline;
     g. the RX-only recovery of the codec kit (--keep-below 0x77000) from the upgraded state is refused before any
        write (roll back first);
     h. return to stock (app_from_dump.bin) from the upgraded state -> exactly the backup;
     i. the upgrade again after the rollback -> exactly expected_sysmgr_progmem.bin.
Writes into --out:
  expected_sysmgr_progmem.bin   what Test-Dm32SysmgrProgmem.ps1 -Against sysmgr must find after the upgrade
  PREP-SYSMGR.txt               every result and SHA-256, for the lab log and the install script's gate

  py tools\\dm32-sysmgr-prep.py --upstream C:\\dm32\\RadioFoundry --progmem C:\\dm32\\backup\\read1\\progmem.bin ^
     --fw C:\\dm32\\fw --image C:\\dm32\\fw\\rfoundry_dm32_rx-only-sysmgr.bin ^
     --merged C:\\dm32\\fw\\rfoundry_dm32_rx-only-sysmgr_codec.bin --out C:\\dm32\\fw
Exit 0 ready, 1 a check failed (nothing written), 2 usage or a missing file.
"""
import argparse
import hashlib
import importlib.util
import os
import random
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP_START, APP_END, SECTOR, PROGMEM_SIZE = 0xC000, 0x100000, 0x1000, 0x100000
CODEC_SLOT = 0xE8000
SLOT_OFF = CODEC_SLOT - APP_START
CAL_PAGE = 0xB3000        # the factory calibration page in the data flash (research/14): it must never change


def sha(b):
    return hashlib.sha256(b).hexdigest()


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


prep = load("dm32_install_prep", "dm32-install-prep.py")
codec_prep = load("dm32_codec_prep", "dm32-codec-prep.py")
codec_check = codec_prep.codec_check
write_over = codec_prep.write_over
read_manifest = codec_prep.read_manifest


def sectors(n):
    return -(-n // SECTOR) * SECTOR


def changed(a, b):
    """Program-flash sectors that differ between two 1 MB images."""
    return [x for x in range(0, PROGMEM_SIZE, SECTOR) if a[x:x + SECTOR] != b[x:x + SECTOR]]


def data_flash(seed=28):
    """A stand-in for the radio's 16 MB data flash: random, with a marked calibration page. Never the radio's."""
    r = random.Random(seed)
    q = bytearray(r.getrandbits(8) for _ in range(0x20000)) * 128
    q[CAL_PAGE:CAL_PAGE + 16] = b"CAL-PAGE-MARKER!"
    return bytes(q)


def emulated_radio(st, progmem, q128):
    """Upstream's FakeRadio with this program flash and data flash, the universal stub started and dm32 configured."""
    univ = st.stub_univ_image()
    lay = st.univ_layout(univ)
    fake = st.FakeRadio({"progmem": bytes(progmem), "q128": bytes(q128)},
                        stub_len=(len(univ) + st.BLOCK - 1) // st.BLOCK * st.BLOCK)
    fake.univ = {"run": 0x30000, "end": lay[1], "board": 0, "flags": 0, "honor": True}
    radio = st.Radio(fake, log=lambda *a: None)
    radio.start(wait=2, board="dm32", slow=True)
    radio.configure("dm32")
    return fake, radio


class Interrupt(Exception):
    pass


def expected_files(backup, lab, codec_img, merged):
    installed = write_over(backup, lab)
    codec_state = write_over(installed, codec_img)
    return {"installed": installed, "codec_state": codec_state,
            "recovery_state": write_over(codec_state, codec_prep.recovery_image(lab)),
            "expected_sysmgr_progmem.bin": write_over(codec_state, merged)}


def check(backup, codec_state, app_from_dump, lab, codec_img, sysmgr, merged, man, cman, sman, lay, out=print):
    """Returns (fails, files)."""
    fails = 0

    def res(ok, text):
        nonlocal fails
        fails += not ok
        out("[%s] %s" % ("PASS" if ok else "FAIL", text))
        return ok

    res(len(backup) == PROGMEM_SIZE, "backup progmem.bin is 1 MB")
    res(sha(sysmgr) == sman.get("image-sha256"), "System Manager image SHA-256 %s equals SYSMGR_MANIFEST.txt" % sha(sysmgr))
    res(len(sysmgr) == int(sman.get("image-size", "0")), "System Manager image is %d bytes" % len(sysmgr))
    res(sha(lab) == man.get("image-sha256") == cman.get("app-sha256") == sman.get("baseline-app-sha256"),
        "lab image SHA-256 %s equals MANIFEST.txt, CODEC_MANIFEST.txt and SYSMGR_MANIFEST.txt" % sha(lab))
    res(sha(codec_img) == cman.get("codec-image-sha256") == sman.get("baseline-codec-image-sha256"),
        "installed codec image (the rollback image) SHA-256 %s equals CODEC_MANIFEST.txt" % sha(codec_img))
    cfails = codec_check.check(merged, sysmgr, lay, sman.get("image-sha256"), out=lambda s: out("       " + s))
    res(not cfails, "dm32-codec-check on the merged image: only the codec slot was added to the System Manager image "
                    "(%d fail(s))" % len(cfails))
    slot = merged[SLOT_OFF:]
    if len(slot) >= 128:
        f = struct.unpack_from("<8I", slot, 0)
        code, tables = slot[f[2]:f[2] + f[3]], slot[f[5]:f[5] + f[6]]
        res(sha(code) == cman.get("codec-code-sha256"), "codec code: %d bytes, SHA-256 of the dm32-nrf-049 codec map" % len(code))
        res(sha(tables) == cman.get("codec-tables-sha256"),
            "codec tables: %d bytes, SHA-256 of the dm32-nrf-049 codec map" % len(tables))
    res(slot == codec_img[SLOT_OFF:], "the merged codec slot (0x%X..0x%X, %d bytes) is byte-identical to the installed one"
        % (CODEC_SLOT, APP_START + len(merged), len(slot)))
    res(len(sysmgr) <= SLOT_OFF and merged == sysmgr + b"\xff" * (SLOT_OFF - len(sysmgr)) + codec_img[SLOT_OFF:],
        "the merged image equals the System Manager image + 0xFF + the installed slot (derived without the stock file)")
    app_end = APP_START + len(sysmgr)
    last = APP_START + sectors(len(sysmgr))
    res(last <= CODEC_SLOT, "layout: application 0x%X..0x%X (sectors to 0x%X), codec slot from 0x%X: no shared sector, "
        "%d bytes (%d sectors) between them" % (APP_START, app_end, last, CODEC_SLOT, CODEC_SLOT - app_end,
                                               (CODEC_SLOT - last) // SECTOR))
    res(int(sman.get("keep-from", "0"), 0) == CODEC_SLOT, "SYSMGR_MANIFEST.txt keep-from is the codec slot 0x%X" % CODEC_SLOT)
    files = expected_files(backup, lab, codec_img, merged)
    res(codec_state == files["codec_state"], "expected_codec_progmem.bin is the backup with the lab image and the codec "
                                             "image written (the radio's program flash now)")
    res(app_from_dump == backup[APP_START:APP_END], "app_from_dump.bin is the backup's 0xC000..0x100000")
    up = files["expected_sysmgr_progmem.bin"]
    diff = changed(codec_state, up)
    res(len(up) == PROGMEM_SIZE and up[:APP_START] == backup[:APP_START], "expected_sysmgr_progmem.bin: 1 MB, "
        "bootloader 0x0000..0xBFFF identical to the backup")
    res(up[CODEC_SLOT:] == codec_state[CODEC_SLOT:], "expected_sysmgr_progmem.bin: 0x%X..0x100000 identical to the "
        "codec baseline (the codec slot is not rewritten)" % CODEC_SLOT)
    res(all(APP_START <= a < last for a in diff) and up[APP_START:APP_START + len(sysmgr)] == sysmgr,
        "the upgrade changes %d application sector(s), 0x%X..0x%X, and nothing else"
        % (len(diff), min(diff or [0]), max(diff or [0]) + SECTOR))
    files["app_from_dump.bin"] = app_from_dump
    files["diff"] = diff
    return fails, files


def rehearse(st, w, backup, lab, codec_img, merged, files, keep_from, keep_below, out=print):
    """Returns the number of FAILs. w: tools/dm32-stubtool.py as a module."""
    fails = 0
    q128 = data_flash()

    def res(ok, what):
        nonlocal fails
        out(("[PASS] " if ok else "[FAIL] ") + what)
        fails += not ok

    def run(flash, image, keep_from=None, keep_below=None, stop_after=None):
        state = w.install(st, w.State(keep_below, keep_from), out=lambda s: None)
        fake, radio = emulated_radio(st, flash, q128)
        if stop_after is not None:
            orig = radio.write_sector
            count = [0]

            def write_sector(mem, a, sec):
                if count[0] == stop_after:
                    raise Interrupt("power lost at 0x%X" % a)
                count[0] += 1
                return orig(mem, a, sec)
            radio.write_sector = write_sector
        try:
            radio.write_image(image)
            err = None
        except (st.DumpError, Interrupt) as e:
            err = str(e)
        return fake, state, err

    def kept(fake):
        return fake.images["progmem"][:APP_START] == backup[:APP_START] and fake.images["q128"] == q128

    codec_state, up = files["codec_state"], files["expected_sysmgr_progmem.bin"]

    fake, state, err = run(codec_state, merged, keep_from)
    res(err is None and fake.images["progmem"] == up and all(a < keep_from for a in state.written) and kept(fake)
        and not fake.errors,
        "rehearsal a: the upgrade over the codec baseline (--keep-from 0x%X) leaves exactly expected_sysmgr_progmem.bin; "
        "%d sector(s) written, all below 0x%X; bootloader and data flash (calibration page) unchanged%s"
        % (keep_from, len(state.written), keep_from, ": " + err if err else ""))
    n = len(state.written)

    stop = max(1, n // 2)
    fake, state, err = run(codec_state, merged, keep_from, stop_after=stop)
    mid = fake.images["progmem"]
    res(err is not None and state.started and kept(fake) and mid[CODEC_SLOT:] == codec_state[CODEC_SLOT:]
        and mid != codec_state and mid != up,
        "rehearsal b: the upgrade interrupted after %d of %d sector(s): bootloader, codec slot and data flash intact, "
        "the application mixed (the radio may not start: power-on boot ROM route still there)" % (stop, n))
    fake2, state, err = run(mid, merged, keep_from)
    res(err is None and fake2.images["progmem"] == up and kept(fake2),
        "rehearsal b: the same upgrade run again completes it (exactly expected_sysmgr_progmem.bin)")
    fake2, state, err = run(mid, codec_img, keep_from)
    res(err is None and fake2.images["progmem"] == codec_state and kept(fake2),
        "rehearsal c: after the interrupted upgrade, the rollback instead leaves exactly the codec baseline")

    for name, flash in (("the lab image without codec", files["installed"]),
                        ("the RX-only recovery state", files["recovery_state"]), ("the stock flash", backup)):
        fake, state, err = run(flash, merged, keep_from)
        res(err is not None and "keep-from" in err and not state.started and fake.images["progmem"] == bytes(flash),
            "rehearsal d: the upgrade over %s is refused before any write (%s)" % (name, (err or "accepted!")[:110]))

    fake, state, err = run(up, codec_img, keep_from)
    res(err is None and fake.images["progmem"] == codec_state and all(a < keep_from for a in state.written) and kept(fake),
        "rehearsal e: the rollback (installed codec image, --keep-from 0x%X) from the upgraded state leaves exactly "
        "expected_codec_progmem.bin; %d sector(s) written%s" % (keep_from, len(state.written), ": " + err if err else ""))
    m = len(state.written)
    fake, state, err = run(up, codec_img, keep_from, stop_after=max(1, m // 2))
    fake2, state, err2 = run(fake.images["progmem"], codec_img, keep_from)
    res(err is not None and err2 is None and fake2.images["progmem"] == codec_state and kept(fake2),
        "rehearsal f: the rollback interrupted, then run again, leaves exactly the codec baseline")

    fake, state, err = run(up, codec_prep.recovery_image(lab), keep_below=keep_below)
    res(err is not None and "keep-below" in err and not state.started and fake.images["progmem"] == up,
        "rehearsal g: the codec kit's RX-only recovery (--keep-below 0x%X) from the upgraded state is refused before "
        "any write: roll back first" % keep_below)

    fake, state, err = run(up, files["app_from_dump.bin"])
    res(err is None and fake.images["progmem"] == bytes(backup) and kept(fake),
        "rehearsal h: return to stock (app_from_dump.bin) from the upgraded state leaves exactly the backup%s"
        % (": " + err if err else ""))

    fake, state, err = run(codec_state, merged, keep_from)
    fake, state, err = run(fake.images["progmem"], codec_img, keep_from)
    fake, state, err = run(fake.images["progmem"], merged, keep_from)
    res(err is None and fake.images["progmem"] == up and kept(fake),
        "rehearsal i: upgrade, rollback, upgrade again: exactly expected_sysmgr_progmem.bin")
    return fails


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("upstream", "progmem", "fw", "image", "merged", "out"):
        ap.add_argument("--" + name, required=True)
    kit = os.path.join(ROOT, "hardware", "install-kit")
    ap.add_argument("--manifest", default=os.path.join(kit, "MANIFEST.txt"))
    ap.add_argument("--codec-manifest", default=os.path.join(kit, "CODEC_MANIFEST.txt"))
    ap.add_argument("--sysmgr-manifest", default=os.path.join(ROOT, "hardware", "sysmgr-kit", "SYSMGR_MANIFEST.txt"))
    ap.add_argument("--lab", help="the lab RX-only image (default: <fw>/rfoundry_dm32_rx-only-lab.bin)")
    a = ap.parse_args(argv)
    if prep.in_git_tree(a.out):
        ap.error("--out is inside a Git working tree: these files hold the radio's firmware and the stock codec")
    sys.path.insert(0, os.path.join(os.path.abspath(a.upstream), "stub"))
    import stubtool
    w = load("dm32_stubtool", "dm32-stubtool.py")
    lay = codec_check.board_layout(os.path.abspath(a.upstream))
    data = {}
    try:
        for k, path in (("backup", a.progmem), ("codec_state", os.path.join(a.fw, "expected_codec_progmem.bin")),
                        ("app_from_dump", os.path.join(a.fw, "app_from_dump.bin")),
                        ("lab", a.lab or os.path.join(a.fw, "rfoundry_dm32_rx-only-lab.bin")),
                        ("codec_img", os.path.join(a.fw, "rfoundry_dm32_rx-only-lab_codec.bin")),
                        ("sysmgr", a.image), ("merged", a.merged)):
            with open(path, "rb") as f:
                data[k] = f.read()
    except OSError as e:
        print("dm32-sysmgr-prep: %s" % e)
        return 2
    man, cman, sman = (read_manifest(p) for p in (a.manifest, a.codec_manifest, a.sysmgr_manifest))
    keep_from = int(sman.get("keep-from", "0xE8000"), 0)
    keep_below = int(cman.get("keep-below", "0x77000"), 0)
    lines = []

    def out(s):
        print(s)
        lines.append(s)
    fails, files = check(data["backup"], data["codec_state"], data["app_from_dump"], data["lab"], data["codec_img"],
                         data["sysmgr"], data["merged"], man, cman, sman, lay, out)
    if not fails:
        fails += rehearse(stubtool, w, data["backup"], data["lab"], data["codec_img"], data["merged"], files,
                          keep_from, keep_below, out)
    if fails:
        out("RESULT: %d check(s) FAILED: nothing written" % fails)
        return 1
    os.makedirs(a.out, exist_ok=True)
    b = files["expected_sysmgr_progmem.bin"]
    p = os.path.join(a.out, "expected_sysmgr_progmem.bin")
    if os.path.exists(p):
        with open(p, "rb") as f:
            if f.read() != b:
                out("[FAIL] %s exists and differs: not overwritten (move it away and run again)" % p)
                return 1
    else:
        with open(p, "wb") as f:
            f.write(b)
    out("[OK]   expected_sysmgr_progmem.bin  SHA-256 %s" % sha(b))
    out("sysmgr-image-sha256: %s" % sha(data["sysmgr"]))
    out("sysmgr-codec-image-sha256: %s" % sha(data["merged"]))
    out("rollback-image-sha256: %s" % sha(data["codec_img"]))
    out("upgrade-sectors: %d (0x%X..0x%X)" % (len(files["diff"]), min(files["diff"]), max(files["diff"]) + SECTOR))
    out("RESULT: sysmgr upgrade ready (offline)")
    with open(os.path.join(a.out, "PREP-SYSMGR.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
