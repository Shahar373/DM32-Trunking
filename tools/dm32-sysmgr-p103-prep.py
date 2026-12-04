#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline preparation of the System Manager UPDATE Phase 10 -> Phase 10.3 (research/29c): from the INSTALLED Phase 10
image (the Phase 10 application 4e1d0140 + the owner's NRF-049 codec slot, baseline-merged-sha256 of
SYSMGR_P103_MANIFEST.txt) to the corrected Phase 10.3 application with the SAME codec slot; the way back to the
installed Phase 10 image (primary rollback) and to the Phase 9 image af98e843 (secondary recovery). No radio, no
serial port, no stock file. Nothing proprietary is written to Git: --out must be outside any Git working tree.

The update image is derived, not merged: the Phase 10.3 application + 0xFF + the installed image's codec slot, byte
for byte (tools/dm32-sysmgr-update-prep.py's derive). The codec the radio runs now is the codec it runs after.

Inputs, in --fw: rfoundry_dm32_rx-only-sysmgr-p10_codec.bin (the installed Phase 10 image, the primary rollback),
expected_p10_progmem.bin (the radio's program flash now: the Phase 10.1 preparation's file, verified on the radio),
rfoundry_dm32_rx-only-sysmgr_codec.bin and expected_sysmgr_progmem.bin (Phase 9: the secondary recovery and the
program flash after it), app_from_dump.bin (the way back to stock); the verified backup (--progmem); the Phase 10.3
application image (--image); the repository's manifests (read only); the upstream checkout. Optional in --fw:
rfoundry_dm32_rx-only-lab_codec.bin and expected_codec_progmem.bin (the older fallback).

Checks (any FAIL: nothing is written):
  1. the Phase 10.3 image has the manifest's SHA-256 and size;
  2. the installed image has baseline-merged-sha256 and is the Phase 10 application (baseline-app-sha256, the image of
     SYSMGR_UPDATE_MANIFEST.txt) + 0xFF + a codec slot whose code and tables have CODEC_MANIFEST.txt's SHA-256 values;
  3. expected_p10_progmem.bin has baseline-progmem-sha256 and is the backup's bootloader + the installed image;
  4. the secondary image has secondary-merged-sha256 (= SYSMGR_UPDATE_MANIFEST.txt baseline-merged-sha256), is the
     Phase 9 application (SYSMGR_MANIFEST.txt) + 0xFF + the SAME codec slot; expected_sysmgr_progmem.bin is the
     backup's bootloader + it;
  5. the update image passes tools/dm32-codec-check.py against the Phase 10.3 image;
  6. layout and window, computed here from the three applications: the window ends at the sector after the largest
     (0x7B000, 111 sectors) and must equal the manifest's keep-from and update-sectors-max; the application ends below
     the codec slot;
  7. after the update: bootloader and 0x7B000..0x100000 identical to the radio now; the sectors that change are all
     below 0x7B000 and their number is update-sectors-expected (counted from the bare images, independently of this
     tool); the secondary recovery written over it gives exactly expected_sysmgr_progmem.bin.
Rehearsals with upstream's real stubtool.Radio on its FakeRadio, through tools/dm32-stubtool.py, with a random data
flash (calibration page marked) that must come out unchanged, all with --keep-from 0x7B000:
  a. the update over the radio now -> exactly expected_p103_progmem.bin;
  b. the update interrupted half-way -> bootloader and slot intact; the same update again completes it;
  c. the update interrupted, then the primary rollback instead -> exactly the radio now;
  d. refused before any write: a radio without the codec slot, the stock flash, data in the empty sectors above 0x7B000;
  e. the primary rollback (the installed Phase 10 image) from the updated state -> exactly the radio now;
  f. the primary rollback interrupted, then run again -> exactly the radio now;
  g. return to stock (app_from_dump.bin) from the updated state -> exactly the backup;
  h. (with the optional files) the older fallback, the codec baseline -> exactly expected_codec_progmem.bin;
  i. update, rollback, update again -> exactly expected_p103_progmem.bin;
  j. the secondary recovery (Phase 9) from the updated state -> exactly expected_sysmgr_progmem.bin;
  k. the secondary recovery interrupted, then run again -> exactly expected_sysmgr_progmem.bin;
  l. the update interrupted, then the secondary recovery -> exactly expected_sysmgr_progmem.bin;
  m. the primary rollback interrupted, then the secondary recovery -> exactly expected_sysmgr_progmem.bin;
  n. from the secondary (Phase 9) state, the primary rollback restores Phase 10 -> exactly the radio now.
Writes into --out:
  rfoundry_dm32_rx-only-sysmgr-p103_codec.bin  the update image (holds the owner's codec: never in Git)
  expected_p103_progmem.bin                    what the program flash must be after the update
  PREP-SYSMGR-P103.txt                         every result and SHA-256

  py tools\\dm32-sysmgr-p103-prep.py --upstream C:\\dm32\\RadioFoundry --progmem C:\\dm32\\backup\\read1\\progmem.bin ^
     --fw C:\\dm32\\fw --image C:\\dm32\\fw\\rfoundry_dm32_rx-only-sysmgr-p103.bin --out C:\\dm32\\fw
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


up = load("dm32_sysmgr_update_prep_p103", "dm32-sysmgr-update-prep.py")
sp = up.sp
APP_START, APP_END, SECTOR, CODEC_SLOT, SLOT_OFF = sp.APP_START, sp.APP_END, sp.SECTOR, sp.CODEC_SLOT, sp.SLOT_OFF
sha, write_over, changed, sectors, derive, put = sp.sha, sp.write_over, sp.changed, sp.sectors, up.derive, up.put
OUT_IMAGE = "rfoundry_dm32_rx-only-sysmgr-p103_codec.bin"
OUT_EXPECTED = "expected_p103_progmem.bin"
OUT_PREP = "PREP-SYSMGR-P103.txt"
READY = "RESULT: sysmgr Phase 10.3 update ready (offline)"


def area(app):
    """An application padded with 0xFF to the codec slot: what the application area holds with it."""
    return app + b"\xff" * (SLOT_OFF - len(app))


def sector_diff(a, b):
    """Application-area sectors (addresses) that differ between two applications, each padded to the slot."""
    x, y = area(a), area(b)
    return [APP_START + o for o in range(0, SLOT_OFF, SECTOR) if x[o:o + SECTOR] != y[o:o + SECTOR]]


def merged_parts(merged, app_len, cman, res, what):
    """Checks a merged image = an application of app_len bytes + 0xFF + an NRF-049 slot; returns the application."""
    app = merged[:app_len]
    res(len(merged) > SLOT_OFF and merged[app_len:SLOT_OFF] == b"\xff" * (SLOT_OFF - app_len),
        "%s: the application (%d bytes) + 0xFF up to the codec slot" % (what, app_len))
    slot = merged[SLOT_OFF:]
    if len(slot) >= 128:
        f = struct.unpack_from("<8I", slot, 0)
        code, tables = slot[f[2]:f[2] + f[3]], slot[f[5]:f[5] + f[6]]
        res(sha(code) == cman.get("codec-code-sha256") and sha(tables) == cman.get("codec-tables-sha256"),
            "%s: codec code %d bytes and tables %d bytes have the dm32-nrf-049 codec map's SHA-256" % (what, len(code),
                                                                                                      len(tables)))
    else:
        res(False, "%s: no codec slot" % what)
    return app


def check(d, man, uman, sman, cman, lay, out=print):
    """d: backup, now, installed, secondary, sysmgr_now, app_from_dump, p103. Returns (fails, files)."""
    fails = 0

    def res(ok, text):
        nonlocal fails
        fails += not ok
        out("[%s] %s" % ("PASS" if ok else "FAIL", text))
        return ok

    backup, now, installed, p103 = d["backup"], d["now"], d["installed"], d["p103"]
    res(len(backup) == sp.PROGMEM_SIZE, "backup progmem.bin is 1 MB")
    res(sha(p103) == man.get("image-sha256"), "Phase 10.3 image SHA-256 %s equals SYSMGR_P103_MANIFEST.txt" % sha(p103))
    res(len(p103) == int(man.get("image-size", "0")), "Phase 10.3 image is %d bytes" % len(p103))
    # the installed Phase 10 image: the primary rollback
    res(sha(installed) == man.get("baseline-merged-sha256"),
        "installed Phase 10 image (the primary rollback) SHA-256 %s equals baseline-merged-sha256" % sha(installed))
    res(man.get("baseline-app-sha256") == uman.get("image-sha256") and man.get("baseline-app-size") == uman.get("image-size"),
        "baseline-app-sha256 and -size are the Phase 10 image of SYSMGR_UPDATE_MANIFEST.txt")
    p10_len = int(man.get("baseline-app-size", "0"))
    p10 = merged_parts(installed, p10_len, cman, res, "installed Phase 10 image")
    res(sha(p10) == man.get("baseline-app-sha256"), "installed Phase 10 image: its application is %s" % sha(p10)[:8])
    res(len(now) == sp.PROGMEM_SIZE and sha(now) == man.get("baseline-progmem-sha256"),
        "expected_p10_progmem.bin (the radio now) SHA-256 %s equals baseline-progmem-sha256" % sha(now))
    res(now[:APP_START] == backup[:APP_START] and now[APP_START:APP_START + len(installed)] == installed,
        "expected_p10_progmem.bin is the backup's bootloader + the installed Phase 10 image")
    # the Phase 9 image: the secondary recovery
    sec = d["secondary"]
    res(sha(sec) == man.get("secondary-merged-sha256") == uman.get("baseline-merged-sha256"),
        "Phase 9 image (the secondary recovery) SHA-256 %s equals secondary-merged-sha256" % sha(sec))
    res(man.get("secondary-app-sha256") == sman.get("image-sha256"),
        "secondary-app-sha256 is the Phase 9 image of SYSMGR_MANIFEST.txt")
    p9_len = int(sman.get("image-size", "0"))
    p9 = merged_parts(sec, p9_len, cman, res, "Phase 9 image")
    res(sha(p9) == man.get("secondary-app-sha256"), "Phase 9 image: its application is %s" % sha(p9)[:8])
    res(sec[SLOT_OFF:] == installed[SLOT_OFF:], "the Phase 9 and the installed Phase 10 image hold the same codec slot")
    snow = d["sysmgr_now"]
    res(len(snow) == sp.PROGMEM_SIZE and snow[:APP_START] == backup[:APP_START]
        and snow[APP_START:APP_START + len(sec)] == sec,
        "expected_sysmgr_progmem.bin is the backup's bootloader + the Phase 9 image")
    res(d["app_from_dump"] == backup[APP_START:APP_END], "app_from_dump.bin is the backup's 0xC000..0x100000")
    upd = derive(p103, installed)
    res(upd is not None, "the update image is the Phase 10.3 application + 0xFF + the installed codec slot (%d bytes)"
        % len(upd or b""))
    if upd is None:
        return fails, {}
    cfails = sp.codec_check.check(upd, p103, lay, man.get("image-sha256"), out=lambda s: out("       " + s))
    res(not cfails, "dm32-codec-check on the update image: only the codec slot was added to the Phase 10.3 image "
                    "(%d fail(s))" % len(cfails))
    # the boundary, from the three applications
    app_end = APP_START + len(p103)
    last = APP_START + sectors(len(p103))
    res(last <= CODEC_SLOT, "layout: application 0x%X..0x%X (sectors to 0x%X), codec slot from 0x%X: no shared sector, "
        "%d bytes (%d sectors) between them" % (APP_START, app_end, last, CODEC_SLOT, CODEC_SLOT - app_end,
                                               (CODEC_SLOT - last) // SECTOR))
    window = APP_START + max(sectors(len(p103)), sectors(p10_len), sectors(p9_len))
    nwin = (window - APP_START) // SECTOR
    res(int(man.get("keep-from", "0"), 0) == window <= CODEC_SLOT,
        "SYSMGR_P103_MANIFEST.txt keep-from %s is the end of the update window 0x%X: the sector after the largest "
        "application (Phase 10.3 %d, Phase 10 %d, Phase 9 %d sectors)"
        % (man.get("keep-from"), window, sectors(len(p103)) // SECTOR, sectors(p10_len) // SECTOR, sectors(p9_len) // SECTOR))
    res(int(man.get("update-sectors-max", "0")) == nwin,
        "SYSMGR_P103_MANIFEST.txt update-sectors-max %s is the window's %d sectors" % (man.get("update-sectors-max"), nwin))
    bare = sector_diff(p10, p103)
    res(len(bare) == int(man.get("update-sectors-expected", "-1")) and all(a < window for a in bare),
        "bare images: %d application sector(s) differ between Phase 10 and Phase 10.3 (manifest: %s), all below 0x%X"
        % (len(bare), man.get("update-sectors-expected"), window))
    after = write_over(now, upd)
    diff = changed(now, after)
    res(after[:APP_START] == backup[:APP_START] and after[window:] == now[window:],
        "expected_p103_progmem.bin: bootloader 0x0000..0xBFFF and 0x%X..0x100000 (empty sectors, codec slot) identical "
        "to the radio now" % window)
    res(diff == bare, "the update changes exactly those %d sector(s), 0x%X..0x%X, and nothing else"
        % (len(diff), min(diff or [0]), max(diff or [0]) + SECTOR))
    back = changed(after, write_over(after, sec))
    res(write_over(after, sec) == snow and all(APP_START <= a < window for a in back),
        "the secondary recovery over the updated state gives exactly expected_sysmgr_progmem.bin (%d sector(s), all "
        "below 0x%X)" % (len(back), window))
    return fails, {"update": upd, OUT_EXPECTED: after, "diff": diff, "window": window, "rollback": changed(after, now),
                   "recovery": back}


def rehearse(st, w, d, files, keep_from, fallback=None, out=print):
    """Returns the number of FAILs. fallback: (codec image, expected_codec_progmem.bin) or None."""
    fails = 0
    q128 = sp.data_flash(31)
    backup, now, installed, sec, snow = d["backup"], d["now"], d["installed"], d["secondary"], d["sysmgr_now"]

    def res(ok, what):
        nonlocal fails
        out(("[PASS] " if ok else "[FAIL] ") + what)
        fails += not ok

    def run(flash, image, stop_after=None, keep=keep_from):
        state = w.install(st, w.State(None, keep), out=lambda s: None)
        fake, radio = sp.emulated_radio(st, flash, q128)
        if stop_after is not None:
            orig = radio.write_sector
            count = [0]

            def write_sector(mem, a, s):
                if count[0] == stop_after:
                    raise sp.Interrupt("power lost at 0x%X" % a)
                count[0] += 1
                return orig(mem, a, s)
            radio.write_sector = write_sector
        try:
            radio.write_image(image)
            err = None
        except (st.DumpError, sp.Interrupt) as e:
            err = str(e)
        return fake, state, err

    def kept(fake):
        return fake.images["progmem"][:APP_START] == backup[:APP_START] and fake.images["q128"] == q128

    def below(state):
        return all(a < keep_from for a in state.written)

    def halfway(flash, image):
        """Interrupt a write half-way; returns the mixed flash, or None if it was not interrupted."""
        fake, state, err = run(flash, image)
        n = len(state.written)
        fake, state, err = run(flash, image, stop_after=max(1, n // 2))
        mid = fake.images["progmem"]
        ok = err is not None and state.started and kept(fake) and mid[CODEC_SLOT:] == flash[CODEC_SLOT:]
        return (mid if ok else None), n

    upd, after = files["update"], files[OUT_EXPECTED]
    fake, state, err = run(now, upd)
    res(err is None and fake.images["progmem"] == after and below(state) and kept(fake) and not fake.errors,
        "rehearsal a: the update over the radio now (--keep-from 0x%X) leaves exactly %s; %d sector(s) written, all "
        "below 0x%X; bootloader and data flash (calibration page) unchanged%s"
        % (keep_from, OUT_EXPECTED, len(state.written), keep_from, ": " + err if err else ""))
    mid, n = halfway(now, upd)
    res(mid is not None and mid != now and mid != after,
        "rehearsal b: the update interrupted after %d of %d sector(s): bootloader, codec slot and data flash intact, "
        "the application mixed" % (max(1, n // 2), n))
    mid = mid or now
    fake, state, err = run(mid, upd)
    res(err is None and fake.images["progmem"] == after and kept(fake),
        "rehearsal b: the same update run again completes it (exactly %s)" % OUT_EXPECTED)
    fake, state, err = run(mid, installed)
    res(err is None and fake.images["progmem"] == now and kept(fake),
        "rehearsal c: after the interrupted update, the primary rollback instead leaves exactly the radio now")

    no_slot = bytearray(now)
    no_slot[CODEC_SLOT:] = b"\xff" * (sp.PROGMEM_SIZE - CODEC_SLOT)
    gap = bytearray(now)
    gap[keep_from + 0x8000:keep_from + 0x8004] = b"\0\0\0\0"
    for name, flash in (("a radio without the codec slot", bytes(no_slot)), ("the stock flash", backup),
                        ("a radio with data in the empty sectors above 0x%X" % keep_from, bytes(gap))):
        fake, state, err = run(flash, upd)
        res(err is not None and "keep-from" in err and not state.started and fake.images["progmem"] == bytes(flash),
            "rehearsal d: the update over %s is refused before any write (%s)" % (name, (err or "accepted!")[:110]))

    fake, state, err = run(after, installed)
    res(err is None and fake.images["progmem"] == now and below(state) and kept(fake),
        "rehearsal e: the primary rollback (the installed Phase 10 image, --keep-from 0x%X) from the updated state "
        "leaves exactly the radio now; %d sector(s) written%s" % (keep_from, len(state.written), ": " + err if err else ""))
    mid, m = halfway(after, installed)
    fake, state, err = run(mid or after, installed)
    res(mid is not None and err is None and fake.images["progmem"] == now and kept(fake),
        "rehearsal f: the primary rollback interrupted after %d of %d sector(s), then run again, leaves exactly the "
        "radio now" % (max(1, m // 2), m))
    rb_mid = mid or after

    fake, state, err = run(after, d["app_from_dump"], keep=None)
    res(err is None and fake.images["progmem"] == bytes(backup) and kept(fake),
        "rehearsal g: return to stock (app_from_dump.bin) from the updated state leaves exactly the backup%s"
        % (": " + err if err else ""))

    if fallback:
        codec_img, codec_state = fallback
        fake, state, err = run(after, codec_img)
        res(err is None and fake.images["progmem"] == codec_state and kept(fake),
            "rehearsal h: the older fallback (the codec baseline, --keep-from 0x%X) from the updated state leaves "
            "exactly expected_codec_progmem.bin%s" % (keep_from, ": " + err if err else ""))
    else:
        out("[SKIP] rehearsal h: no rfoundry_dm32_rx-only-lab_codec.bin / expected_codec_progmem.bin in --fw")

    fake, state, err = run(now, upd)
    fake, state, err = run(fake.images["progmem"], installed)
    fake, state, err = run(fake.images["progmem"], upd)
    res(err is None and fake.images["progmem"] == after and kept(fake),
        "rehearsal i: update, rollback, update again: exactly %s" % OUT_EXPECTED)

    fake, state, err = run(after, sec)
    res(err is None and fake.images["progmem"] == snow and below(state) and kept(fake),
        "rehearsal j: the secondary recovery (the Phase 9 image, --keep-from 0x%X) from the updated state leaves "
        "exactly expected_sysmgr_progmem.bin; %d sector(s) written%s"
        % (keep_from, len(state.written), ": " + err if err else ""))
    mid, k = halfway(after, sec)
    fake, state, err = run(mid or after, sec)
    res(mid is not None and err is None and fake.images["progmem"] == snow and kept(fake),
        "rehearsal k: the secondary recovery interrupted after %d of %d sector(s), then run again, leaves exactly "
        "expected_sysmgr_progmem.bin" % (max(1, k // 2), k))
    up_mid, _ = halfway(now, upd)
    fake, state, err = run(up_mid or now, sec)
    res(up_mid is not None and err is None and fake.images["progmem"] == snow and kept(fake),
        "rehearsal l: the update interrupted, then the secondary recovery: exactly expected_sysmgr_progmem.bin")
    fake, state, err = run(rb_mid, sec)
    res(err is None and fake.images["progmem"] == snow and kept(fake),
        "rehearsal m: the primary rollback interrupted, then the secondary recovery: exactly expected_sysmgr_progmem.bin")
    fake, state, err = run(snow, installed)
    res(err is None and fake.images["progmem"] == now and kept(fake),
        "rehearsal n: from the secondary (Phase 9) state, the primary rollback image restores exactly the radio now")
    return fails


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("upstream", "progmem", "fw", "image", "out"):
        ap.add_argument("--" + name, required=True)
    hw = os.path.join(ROOT, "hardware")
    ap.add_argument("--manifest", default=os.path.join(hw, "sysmgr-p103-kit", "SYSMGR_P103_MANIFEST.txt"))
    ap.add_argument("--update-manifest", default=os.path.join(hw, "sysmgr-kit", "SYSMGR_UPDATE_MANIFEST.txt"))
    ap.add_argument("--sysmgr-manifest", default=os.path.join(hw, "sysmgr-kit", "SYSMGR_MANIFEST.txt"))
    ap.add_argument("--codec-manifest", default=os.path.join(hw, "install-kit", "CODEC_MANIFEST.txt"))
    a = ap.parse_args(argv)
    if sp.prep.in_git_tree(a.out):
        ap.error("--out is inside a Git working tree: these files hold the radio's firmware and the stock codec")
    sys.path.insert(0, os.path.join(os.path.abspath(a.upstream), "stub"))
    import stubtool
    w = load("dm32_stubtool_p103", "dm32-stubtool.py")
    lay = sp.codec_check.board_layout(os.path.abspath(a.upstream))
    d = {}
    try:
        for k, path in (("backup", a.progmem), ("now", os.path.join(a.fw, "expected_p10_progmem.bin")),
                        ("installed", os.path.join(a.fw, "rfoundry_dm32_rx-only-sysmgr-p10_codec.bin")),
                        ("secondary", os.path.join(a.fw, "rfoundry_dm32_rx-only-sysmgr_codec.bin")),
                        ("sysmgr_now", os.path.join(a.fw, "expected_sysmgr_progmem.bin")),
                        ("app_from_dump", os.path.join(a.fw, "app_from_dump.bin")), ("p103", a.image)):
            with open(path, "rb") as f:
                d[k] = f.read()
    except OSError as e:
        print("dm32-sysmgr-p103-prep: %s" % e)
        return 2
    man, uman, sman, cman = (sp.read_manifest(p) for p in (a.manifest, a.update_manifest, a.sysmgr_manifest,
                                                            a.codec_manifest))
    fallback = None
    fb = [os.path.join(a.fw, n) for n in ("rfoundry_dm32_rx-only-lab_codec.bin", "expected_codec_progmem.bin")]
    if all(os.path.exists(p) for p in fb):
        fallback = []
        for p in fb:
            with open(p, "rb") as f:
                fallback.append(f.read())
        fallback = tuple(fallback)
        if sha(fallback[0]) != cman.get("codec-image-sha256"):
            print("[FAIL] rfoundry_dm32_rx-only-lab_codec.bin is not CODEC_MANIFEST.txt's codec image")
            return 1
    keep_from = int(man.get("keep-from", "0"), 0)
    lines = []

    def out(s):
        print(s)
        lines.append(s)
    fails, files = check(d, man, uman, sman, cman, lay, out)
    if not fails:
        fails += rehearse(stubtool, w, d, files, keep_from, fallback, out)
    if fails:
        out("RESULT: %d check(s) FAILED: nothing written" % fails)
        return 1
    os.makedirs(a.out, exist_ok=True)
    if not (put(os.path.join(a.out, OUT_IMAGE), files["update"], out)
            and put(os.path.join(a.out, OUT_EXPECTED), files[OUT_EXPECTED], out)):
        return 1
    diff = files["diff"]
    out("[OK]   %s  SHA-256 %s" % (OUT_IMAGE, sha(files["update"])))
    out("[OK]   %s  SHA-256 %s" % (OUT_EXPECTED, sha(files[OUT_EXPECTED])))
    out("p103-image-sha256: %s" % sha(d["p103"]))
    out("p103-codec-image-sha256: %s" % sha(files["update"]))
    out("rollback-image-sha256: %s" % sha(d["installed"]))
    out("recovery-image-sha256: %s" % sha(d["secondary"]))
    out("update-sectors: %d (0x%X..0x%X)" % (len(diff), min(diff), max(diff) + SECTOR))
    out("rollback-sectors: %d" % len(files["rollback"]))
    out("recovery-sectors: %d" % len(files["recovery"]))
    out("keep-from: 0x%X (update window 0x%X..0x%X, %d sectors at most)" % (keep_from, APP_START, keep_from,
                                                                          (keep_from - APP_START) // SECTOR))
    out(READY)
    with open(os.path.join(a.out, OUT_PREP), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
