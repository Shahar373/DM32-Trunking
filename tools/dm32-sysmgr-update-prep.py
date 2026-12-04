#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline preparation of the System Manager UPDATE (Phase 10, research/29): from the installed integrated image (the
Phase 9 System Manager application + the owner's NRF-049 codec slot, SHA-256 baseline-merged-sha256 of
SYSMGR_UPDATE_MANIFEST.txt) to the Phase 10 application with the SAME codec slot, and the way back to the installed
image. No radio, no serial port, no stock file. Nothing proprietary is written to Git: --out must be outside any Git
working tree.

The update image is derived, not merged: the Phase 10 application + 0xFF + the installed image's codec slot, byte for
byte. So the codec the radio runs now is the codec it runs after the update, and no stock file is read.

Inputs: the verified backup (progmem.bin); in --fw: rfoundry_dm32_rx-only-sysmgr_codec.bin (the installed image, the
rollback target), expected_sysmgr_progmem.bin (the radio's program flash now, from the Phase 9 preparation and its
-Against sysmgr check) and app_from_dump.bin (the way back to stock); the Phase 10 application image (--image); the
repository's SYSMGR_UPDATE_MANIFEST.txt, SYSMGR_MANIFEST.txt and CODEC_MANIFEST.txt (read only); the upstream checkout.
Optional in --fw: rfoundry_dm32_rx-only-lab_codec.bin and expected_codec_progmem.bin (the older fallback).

Checks (any FAIL: nothing is written):
  1. the Phase 10 image has the update manifest's SHA-256 and size; the installed image has baseline-merged-sha256;
  2. the installed image is the Phase 9 application (SYSMGR_MANIFEST.txt image-sha256 = baseline-app-sha256) + 0xFF +
     a codec slot whose code and tables have CODEC_MANIFEST.txt's SHA-256 values;
  3. the update image passes tools/dm32-codec-check.py against the Phase 10 image (application byte-identical, 0xFF
     padding, slot header, bounds, CRC, relocations, tag 49);
  4. layout: the Phase 10 application ends below the codec slot with no shared sector; keep-from is the end of the
     update window, the sector after the larger of the two applications (0x7A000: 110 sectors from 0xC000), so the
     write front end refuses, before the first write, any change to the empty sectors above it or to the codec slot;
  5. expected_sysmgr_progmem.bin is the backup's bootloader + the installed image (the radio now);
  6. after the update: bootloader identical, the slot identical, only application sectors changed.
Rehearsals with upstream's real stubtool.Radio on its FakeRadio, through tools/dm32-stubtool.py, with a random data
flash (calibration page marked) that must come out unchanged:
  a. the update (--keep-from 0x7A000) over the radio now -> exactly expected_p10_progmem.bin;
  b. the update interrupted half-way -> bootloader and slot intact; the same update again completes it;
  c. the update interrupted, then the rollback instead -> exactly the radio now;
  d. refused before any write: over a radio without the codec slot, over the stock flash, over a radio with data in
     the empty sectors between the application and the slot;
  e. the rollback (the installed image, --keep-from 0x7A000) from the updated state -> exactly the radio now;
  f. the rollback interrupted, then run again -> exactly the radio now;
  g. return to stock (app_from_dump.bin) from the updated state -> exactly the backup;
  h. (with the optional files) the older fallback, the codec baseline, from the updated state -> exactly
     expected_codec_progmem.bin;
  i. update, rollback, update again -> exactly expected_p10_progmem.bin.
Writes into --out:
  rfoundry_dm32_rx-only-sysmgr-p10_codec.bin   the update image (holds the owner's codec: never in Git)
  expected_p10_progmem.bin                     what the program flash must be after the update
  PREP-SYSMGR-P10.txt                          every result and SHA-256

  py tools\\dm32-sysmgr-update-prep.py --upstream C:\\dm32\\RadioFoundry --progmem C:\\dm32\\backup\\read1\\progmem.bin ^
     --fw C:\\dm32\\fw --image C:\\dm32\\fw\\rfoundry_dm32_rx-only-sysmgr-p10.bin --out C:\\dm32\\fw
Exit 0 ready, 1 a check failed (nothing written), 2 usage or a missing file.
"""
import argparse
import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


sp = load("dm32_sysmgr_prep_u", "dm32-sysmgr-prep.py")
APP_START, APP_END, SECTOR, CODEC_SLOT, SLOT_OFF = sp.APP_START, sp.APP_END, sp.SECTOR, sp.CODEC_SLOT, sp.SLOT_OFF
sha, write_over, changed, sectors = sp.sha, sp.write_over, sp.changed, sp.sectors
OUT_IMAGE = "rfoundry_dm32_rx-only-sysmgr-p10_codec.bin"
OUT_EXPECTED = "expected_p10_progmem.bin"


def derive(image, installed):
    """The update image: the new application, 0xFF to the slot, the installed slot. None if the image is too big."""
    if len(image) > SLOT_OFF or len(installed) <= SLOT_OFF:
        return None
    return image + b"\xff" * (SLOT_OFF - len(image)) + installed[SLOT_OFF:]


def check(backup, now, app_from_dump, installed, p10, uman, sman, cman, lay, out=print):
    """Returns (fails, files)."""
    fails = 0

    def res(ok, text):
        nonlocal fails
        fails += not ok
        out("[%s] %s" % ("PASS" if ok else "FAIL", text))
        return ok

    res(len(backup) == sp.PROGMEM_SIZE, "backup progmem.bin is 1 MB")
    res(sha(p10) == uman.get("image-sha256"), "Phase 10 image SHA-256 %s equals SYSMGR_UPDATE_MANIFEST.txt" % sha(p10))
    res(len(p10) == int(uman.get("image-size", "0")), "Phase 10 image is %d bytes" % len(p10))
    res(sha(installed) == uman.get("baseline-merged-sha256"),
        "installed image (the rollback target) SHA-256 %s equals baseline-merged-sha256" % sha(installed))
    p9_sha = uman.get("baseline-app-sha256")
    res(p9_sha == sman.get("image-sha256"), "baseline-app-sha256 is the Phase 9 image of SYSMGR_MANIFEST.txt")
    p9_len = int(sman.get("image-size", "0"))
    p9 = installed[:p9_len]
    res(len(installed) > SLOT_OFF and sha(p9) == p9_sha and installed[p9_len:SLOT_OFF] == b"\xff" * (SLOT_OFF - p9_len),
        "the installed image is the Phase 9 application (%d bytes) + 0xFF up to the codec slot" % p9_len)
    slot = installed[SLOT_OFF:]
    if len(slot) >= 128:
        f = struct.unpack_from("<8I", slot, 0)
        code, tables = slot[f[2]:f[2] + f[3]], slot[f[5]:f[5] + f[6]]
        res(sha(code) == cman.get("codec-code-sha256"),
            "installed codec code: %d bytes, SHA-256 of the dm32-nrf-049 codec map" % len(code))
        res(sha(tables) == cman.get("codec-tables-sha256"),
            "installed codec tables: %d bytes, SHA-256 of the dm32-nrf-049 codec map" % len(tables))
    else:
        res(False, "the installed image has no codec slot")
    upd = derive(p10, installed)
    res(upd is not None, "the update image is the Phase 10 application + 0xFF + the installed codec slot (%d bytes)"
        % len(upd or b""))
    if upd is None:
        return fails, {}
    cfails = sp.codec_check.check(upd, p10, lay, uman.get("image-sha256"), out=lambda s: out("       " + s))
    res(not cfails, "dm32-codec-check on the update image: only the codec slot was added to the Phase 10 image "
                    "(%d fail(s))" % len(cfails))
    app_end = APP_START + len(p10)
    last = APP_START + sectors(len(p10))
    res(last <= CODEC_SLOT, "layout: application 0x%X..0x%X (sectors to 0x%X), codec slot from 0x%X: no shared sector, "
        "%d bytes (%d sectors) between them" % (APP_START, app_end, last, CODEC_SLOT, CODEC_SLOT - app_end,
                                               (CODEC_SLOT - last) // SECTOR))
    window = APP_START + max(sectors(len(p10)), sectors(p9_len))
    res(int(uman.get("keep-from", "0"), 0) == window <= CODEC_SLOT,
        "SYSMGR_UPDATE_MANIFEST.txt keep-from %s is the end of the update window 0x%X (%d sectors from 0x%X; the "
        "empty sectors above it and the codec slot are never written)"
        % (uman.get("keep-from"), window, (window - APP_START) // SECTOR, APP_START))
    res(int(uman.get("update-sectors-max", "0")) == (window - APP_START) // SECTOR,
        "SYSMGR_UPDATE_MANIFEST.txt update-sectors-max %s is the window's %d sectors"
        % (uman.get("update-sectors-max"), (window - APP_START) // SECTOR))
    res(len(now) == sp.PROGMEM_SIZE and now[:APP_START] == backup[:APP_START]
        and now[APP_START:APP_START + len(installed)] == installed,
        "expected_sysmgr_progmem.bin (the radio now) is the backup's bootloader + the installed image")
    res(app_from_dump == backup[APP_START:APP_END], "app_from_dump.bin is the backup's 0xC000..0x100000")
    after = write_over(now, upd)
    diff = changed(now, after)
    res(after[:APP_START] == backup[:APP_START] and after[CODEC_SLOT:] == now[CODEC_SLOT:],
        "expected_p10_progmem.bin: bootloader 0x0000..0xBFFF and 0x%X..0x100000 identical to the radio now" % CODEC_SLOT)
    res(bool(diff) and all(APP_START <= a < window for a in diff) and after[window:] == now[window:],
        "the update changes %d application sector(s), 0x%X..0x%X, and nothing else"
        % (len(diff), min(diff or [0]), max(diff or [0]) + SECTOR))
    return fails, {"update": upd, OUT_EXPECTED: after, "diff": diff}


def rehearse(st, w, backup, now, installed, app_from_dump, files, keep_from, fallback=None, out=print):
    """Returns the number of FAILs. fallback: (codec image, expected_codec_progmem.bin) or None."""
    fails = 0
    q128 = sp.data_flash(29)

    def res(ok, what):
        nonlocal fails
        out(("[PASS] " if ok else "[FAIL] ") + what)
        fails += not ok

    def run(flash, image, keep_from=None, stop_after=None):
        state = w.install(st, w.State(None, keep_from), out=lambda s: None)
        fake, radio = sp.emulated_radio(st, flash, q128)
        if stop_after is not None:
            orig = radio.write_sector
            count = [0]

            def write_sector(mem, a, sec):
                if count[0] == stop_after:
                    raise sp.Interrupt("power lost at 0x%X" % a)
                count[0] += 1
                return orig(mem, a, sec)
            radio.write_sector = write_sector
        try:
            radio.write_image(image)
            err = None
        except (st.DumpError, sp.Interrupt) as e:
            err = str(e)
        return fake, state, err

    def kept(fake):
        return fake.images["progmem"][:APP_START] == backup[:APP_START] and fake.images["q128"] == q128

    upd, after = files["update"], files[OUT_EXPECTED]
    fake, state, err = run(now, upd, keep_from)
    res(err is None and fake.images["progmem"] == after and all(a < keep_from for a in state.written) and kept(fake)
        and not fake.errors,
        "rehearsal a: the update over the radio now (--keep-from 0x%X) leaves exactly %s; %d sector(s) written, all "
        "below 0x%X; bootloader and data flash (calibration page) unchanged%s"
        % (keep_from, OUT_EXPECTED, len(state.written), keep_from, ": " + err if err else ""))
    n = len(state.written)
    stop = max(1, n // 2)
    fake, state, err = run(now, upd, keep_from, stop_after=stop)
    mid = fake.images["progmem"]
    res(err is not None and state.started and kept(fake) and mid[CODEC_SLOT:] == now[CODEC_SLOT:]
        and mid != now and mid != after,
        "rehearsal b: the update interrupted after %d of %d sector(s): bootloader, codec slot and data flash intact, "
        "the application mixed" % (stop, n))
    fake2, state, err = run(mid, upd, keep_from)
    res(err is None and fake2.images["progmem"] == after and kept(fake2),
        "rehearsal b: the same update run again completes it (exactly %s)" % OUT_EXPECTED)
    fake2, state, err = run(mid, installed, keep_from)
    res(err is None and fake2.images["progmem"] == now and kept(fake2),
        "rehearsal c: after the interrupted update, the rollback instead leaves exactly the radio now")

    no_slot = bytearray(now)
    no_slot[CODEC_SLOT:] = b"\xff" * (sp.PROGMEM_SIZE - CODEC_SLOT)
    gap = bytearray(now)
    gap[keep_from + 0x8000:keep_from + 0x8004] = b"\0\0\0\0"
    for name, flash in (("a radio without the codec slot", bytes(no_slot)), ("the stock flash", backup),
                        ("a radio with data in the empty sectors above 0x%X" % keep_from, bytes(gap))):
        fake, state, err = run(flash, upd, keep_from)
        res(err is not None and "keep-from" in err and not state.started and fake.images["progmem"] == bytes(flash),
            "rehearsal d: the update over %s is refused before any write (%s)" % (name, (err or "accepted!")[:110]))

    fake, state, err = run(after, installed, keep_from)
    res(err is None and fake.images["progmem"] == now and all(a < keep_from for a in state.written) and kept(fake),
        "rehearsal e: the rollback (the installed image, --keep-from 0x%X) from the updated state leaves exactly the "
        "radio now; %d sector(s) written%s" % (keep_from, len(state.written), ": " + err if err else ""))
    m = len(state.written)
    fake, state, err = run(after, installed, keep_from, stop_after=max(1, m // 2))
    fake2, state, err2 = run(fake.images["progmem"], installed, keep_from)
    res(err is not None and err2 is None and fake2.images["progmem"] == now and kept(fake2),
        "rehearsal f: the rollback interrupted, then run again, leaves exactly the radio now")

    fake, state, err = run(after, app_from_dump)
    res(err is None and fake.images["progmem"] == bytes(backup) and kept(fake),
        "rehearsal g: return to stock (app_from_dump.bin) from the updated state leaves exactly the backup%s"
        % (": " + err if err else ""))

    if fallback:
        codec_img, codec_state = fallback
        fake, state, err = run(after, codec_img, keep_from)
        res(err is None and fake.images["progmem"] == codec_state and kept(fake),
            "rehearsal h: the older fallback (the codec baseline, --keep-from 0x%X) from the updated state leaves "
            "exactly expected_codec_progmem.bin%s" % (keep_from, ": " + err if err else ""))
    else:
        out("[SKIP] rehearsal h: no rfoundry_dm32_rx-only-lab_codec.bin / expected_codec_progmem.bin in --fw")

    fake, state, err = run(now, upd, keep_from)
    fake, state, err = run(fake.images["progmem"], installed, keep_from)
    fake, state, err = run(fake.images["progmem"], upd, keep_from)
    res(err is None and fake.images["progmem"] == after and kept(fake),
        "rehearsal i: update, rollback, update again: exactly %s" % OUT_EXPECTED)
    return fails


def put(path, b, out):
    """Write b to path, or leave an identical file; refuse to overwrite a different one."""
    if os.path.exists(path):
        with open(path, "rb") as f:
            if f.read() != b:
                out("[FAIL] %s exists and differs: not overwritten (move it away and run again)" % path)
                return False
        return True
    with open(path, "wb") as f:
        f.write(b)
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("upstream", "progmem", "fw", "image", "out"):
        ap.add_argument("--" + name, required=True)
    kit = os.path.join(ROOT, "hardware")
    ap.add_argument("--update-manifest", default=os.path.join(kit, "sysmgr-kit", "SYSMGR_UPDATE_MANIFEST.txt"))
    ap.add_argument("--sysmgr-manifest", default=os.path.join(kit, "sysmgr-kit", "SYSMGR_MANIFEST.txt"))
    ap.add_argument("--codec-manifest", default=os.path.join(kit, "install-kit", "CODEC_MANIFEST.txt"))
    a = ap.parse_args(argv)
    if sp.prep.in_git_tree(a.out):
        ap.error("--out is inside a Git working tree: these files hold the radio's firmware and the stock codec")
    sys.path.insert(0, os.path.join(os.path.abspath(a.upstream), "stub"))
    import stubtool
    w = load("dm32_stubtool_u", "dm32-stubtool.py")
    lay = sp.codec_check.board_layout(os.path.abspath(a.upstream))
    data = {}
    try:
        for k, path in (("backup", a.progmem), ("now", os.path.join(a.fw, "expected_sysmgr_progmem.bin")),
                        ("app_from_dump", os.path.join(a.fw, "app_from_dump.bin")),
                        ("installed", os.path.join(a.fw, "rfoundry_dm32_rx-only-sysmgr_codec.bin")), ("p10", a.image)):
            with open(path, "rb") as f:
                data[k] = f.read()
    except OSError as e:
        print("dm32-sysmgr-update-prep: %s" % e)
        return 2
    fallback = None
    fb = [os.path.join(a.fw, n) for n in ("rfoundry_dm32_rx-only-lab_codec.bin", "expected_codec_progmem.bin")]
    if all(os.path.exists(p) for p in fb):
        fallback = []
        for p in fb:
            with open(p, "rb") as f:
                fallback.append(f.read())
        fallback = tuple(fallback)
    uman, sman, cman = (sp.read_manifest(p) for p in (a.update_manifest, a.sysmgr_manifest, a.codec_manifest))
    if fallback and sha(fallback[0]) != cman.get("codec-image-sha256"):
        print("[FAIL] rfoundry_dm32_rx-only-lab_codec.bin is not CODEC_MANIFEST.txt's codec image")
        return 1
    keep_from = int(uman.get("keep-from", "0"), 0)
    lines = []

    def out(s):
        print(s)
        lines.append(s)
    fails, files = check(data["backup"], data["now"], data["app_from_dump"], data["installed"], data["p10"], uman, sman,
                         cman, lay, out)
    if not fails:
        fails += rehearse(stubtool, w, data["backup"], data["now"], data["installed"], data["app_from_dump"], files,
                          keep_from, fallback, out)
    if fails:
        out("RESULT: %d check(s) FAILED: nothing written" % fails)
        return 1
    os.makedirs(a.out, exist_ok=True)
    if not (put(os.path.join(a.out, OUT_IMAGE), files["update"], out)
            and put(os.path.join(a.out, OUT_EXPECTED), files[OUT_EXPECTED], out)):
        return 1
    out("[OK]   %s  SHA-256 %s" % (OUT_IMAGE, sha(files["update"])))
    out("[OK]   %s  SHA-256 %s" % (OUT_EXPECTED, sha(files[OUT_EXPECTED])))
    out("p10-image-sha256: %s" % sha(data["p10"]))
    out("p10-codec-image-sha256: %s" % sha(files["update"]))
    out("rollback-image-sha256: %s" % sha(data["installed"]))
    out("update-sectors: %d (0x%X..0x%X)" % (len(files["diff"]), min(files["diff"]), max(files["diff"]) + SECTOR))
    out("keep-from: 0x%X (update window 0x%X..0x%X, %d sectors at most)" % (keep_from, APP_START, keep_from,
                                                                          (keep_from - APP_START) // SECTOR))
    out("RESULT: sysmgr Phase 10 update ready (offline)")
    with open(os.path.join(a.out, "PREP-SYSMGR-P10.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
