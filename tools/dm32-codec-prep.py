#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Offline preparation of the codec install on the DM-32UV that runs the lab RX-only image (research/23). No radio,
no serial port. Nothing proprietary is written to Git: --out must be outside any Git working tree.

Inputs: the verified backup (progmem.bin), the files of the lab install's prep (expected_progmem.bin =
what the radio holds now, app_from_dump.bin = the way back to stock), the lab image, the owner's codec-merged image,
the repository's MANIFEST.txt and CODEC_MANIFEST.txt, and the upstream checkout.

Checks (any FAIL: nothing is written):
  1. the lab image and the merged image have the manifests' SHA-256 values; the merged image passes
     tools/dm32-codec-check.py (application byte-identical, 0xFF padding, slot header, bounds, CRC, relocations, tag)
     and its codec code and tables have the codec map's SHA-256 values;
  2. expected_progmem.bin is exactly the backup with the lab image at 0xC000 (what the lab install left);
     app_from_dump.bin is the backup's 0xC000..0x100000;
  3. the expected program flash after each write, whole 1 MB: the bootloader 0x0000..0xBFFF identical to the backup,
     the application sectors identical to the lab image, the rest as written;
  4. rehearsals with upstream's real stubtool.Radio on its FakeRadio emulation, through tools/dm32-stubtool.py:
     a. codec install with --keep-below 0x77000 over the installed lab image -> exactly expected_codec_progmem.bin,
        and no sector below 0x77000 written;
     b. the same install interrupted after its first slot sector -> application sectors intact (still the lab image),
        the slot invalid (the firmware then runs without a codec); run again -> exactly expected_codec_progmem.bin;
     c. the guard: the same install over the stock flash (the backup) is refused before any write;
     d. RX-only recovery (rx-only-recovery.bin) from the codec state -> exactly expected_recovery_progmem.bin, no
        codec slot magic left, application sectors not written;
     e. return to stock (app_from_dump.bin) from the codec state -> exactly the backup;
     f. the codec install again after the recovery -> exactly expected_codec_progmem.bin.
Writes into --out:
  expected_codec_progmem.bin     what Test-Dm32Progmem.ps1 -Against codec must find after the codec install
  rx-only-recovery.bin           the lab image padded with 0xFF to 0x100000 (no codec): the RX-only recovery
  expected_recovery_progmem.bin  what -Against recovery must find after it
  PREP-CODEC.txt                 every result and SHA-256, for the lab log and the install script's gate

  py tools\\dm32-codec-prep.py --upstream C:\\dm32\\RadioFoundry --progmem C:\\dm32\\backup\\read1\\progmem.bin ^
     --fw C:\\dm32\\fw --image C:\\dm32\\fw\\rfoundry_dm32_rx-only-lab.bin ^
     --codec-image C:\\dm32\\fw\\rfoundry_dm32_rx-only-lab_codec.bin --out C:\\dm32\\fw
"""
import argparse
import hashlib
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP_START, APP_END, SECTOR, PROGMEM_SIZE = 0xC000, 0x100000, 0x1000, 0x100000
CODEC_SLOT, CODEC_MAGIC = 0xE8000, (0x43524444).to_bytes(4, "little")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


prep = load("dm32_install_prep", "dm32-install-prep.py")
codec_check = load("dm32_codec_check", "dm32-codec-check.py")


def read_manifest(path):
    kv = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            m = re.match(r"^([a-z0-9-]+):\s*(\S+)", line)
            if m and not line.startswith("#"):
                kv[m.group(1)] = m.group(2)
    return kv


def write_over(base, image):
    """The program flash after upstream's write_image(image) over `base`: whole sectors from 0xC000, 0xFF padded."""
    n = -(-len(image) // SECTOR) * SECTOR
    out = bytearray(base)
    out[APP_START:APP_START + n] = image + b"\xff" * (n - len(image))
    return bytes(out)


def recovery_image(lab):
    return lab + b"\xff" * (APP_END - APP_START - len(lab))


def expected_files(backup, lab, merged):
    installed = write_over(backup, lab)
    codec = write_over(installed, merged)
    rec = recovery_image(lab)
    recovered = write_over(codec, rec)
    return {"installed": installed, "expected_codec_progmem.bin": codec, "rx-only-recovery.bin": rec,
            "expected_recovery_progmem.bin": recovered}


class Interrupt(Exception):
    pass


def rehearse(st, w, backup, installed, lab, merged, files, keep, out=print):
    """Returns the number of FAILs. w: tools/dm32-stubtool.py as a module."""
    fails = 0

    def res(ok, what):
        nonlocal fails
        out(("[PASS] " if ok else "[FAIL] ") + what)
        fails += not ok

    def run(flash, image, keep_below=None, stop_after=None):
        """(fake, state, error) after writing image through the front end on an emulated radio holding flash."""
        lines = []
        state = w.install(st, w.State(keep_below), out=lines.append)
        fake, radio = prep.emulated_radio(st, flash)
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

    codec_state = files["expected_codec_progmem.bin"]
    app_n = -(-len(lab) // SECTOR) * SECTOR

    fake, state, err = run(installed, merged, keep)
    low = [a for a in state.written if a < keep]
    res(err is None and fake.images["progmem"] == codec_state and not low and not fake.errors,
        "rehearsal a: codec install over the installed lab image (--keep-below 0x%X) leaves exactly "
        "expected_codec_progmem.bin; %d sector(s) written, all at or above 0x%X%s"
        % (keep, len(state.written), keep, ": " + err if err else ""))
    res(fake.images["progmem"][:APP_START] == backup[:APP_START], "rehearsal a: bootloader 0x0000..0xBFFF unchanged")
    slot_sectors = [a for a in state.written if a >= CODEC_SLOT]
    out("[INFO] codec install writes %d sector(s): 0x%X..0x%X (padding %d, slot %d)"
        % (len(state.written), min(state.written or [0]), max(state.written or [0]) + SECTOR,
           len(state.written) - len(slot_sectors), len(slot_sectors)))

    stop = len(state.written) - len(slot_sectors) + 1      # the padding, then the first slot sector, then power lost
    fake, state, err = run(installed, merged, keep, stop_after=stop)
    mid = fake.images["progmem"]
    res(err is not None and state.started and mid[:APP_START] == backup[:APP_START]
        and mid[APP_START:APP_START + app_n] == installed[APP_START:APP_START + app_n],
        "rehearsal b: interrupted after %d sector(s): bootloader and the RX-only application intact, slot incomplete" % stop)
    slot_ok = mid[CODEC_SLOT:APP_END] == codec_state[CODEC_SLOT:APP_END]
    res(not slot_ok, "rehearsal b: the interrupted slot differs from the complete one (its CRC fails: no codec runs)")
    fake, state, err = run(mid, merged, keep)
    res(err is None and fake.images["progmem"] == codec_state,
        "rehearsal b: running the same install again completes it (exactly expected_codec_progmem.bin)")

    fake, state, err = run(backup, merged, keep)
    res(err is not None and "keep-below" in err and not state.started and fake.images["progmem"] == bytes(backup),
        "rehearsal c: the codec install over the stock flash is refused before any write (%s)" % (err or "accepted!")[:70])

    fake, state, err = run(codec_state, files["rx-only-recovery.bin"], keep)
    rec = fake.images["progmem"]
    res(err is None and rec == files["expected_recovery_progmem.bin"] and rec[CODEC_SLOT:CODEC_SLOT + 4] != CODEC_MAGIC
        and all(a >= keep for a in state.written),
        "rehearsal d: RX-only recovery from the codec state leaves exactly expected_recovery_progmem.bin, no codec "
        "slot, application sectors not written%s" % (": " + err if err else ""))

    fake, state, err = run(codec_state, files["app_from_dump.bin"])
    res(err is None and fake.images["progmem"] == bytes(backup),
        "rehearsal e: return to stock (app_from_dump.bin) from the codec state leaves exactly the backup%s"
        % (": " + err if err else ""))

    fake, state, err = run(files["expected_recovery_progmem.bin"], merged, keep)
    res(err is None and fake.images["progmem"] == codec_state,
        "rehearsal f: the codec install after the RX-only recovery leaves exactly expected_codec_progmem.bin")
    return fails


def check(backup, installed, app_from_dump, lab, merged, man, cman, lay, out=print):
    """Returns (fails, files)."""
    fails = 0

    def res(ok, text):
        nonlocal fails
        fails += not ok
        out("[%s] %s" % ("PASS" if ok else "FAIL", text))

    res(len(backup) == PROGMEM_SIZE, "backup progmem.bin is 1 MB")
    res(sha(lab) == man.get("image-sha256") == cman.get("app-sha256"),
        "lab image SHA-256 %s equals MANIFEST.txt and CODEC_MANIFEST.txt" % sha(lab))
    res(sha(merged) == cman.get("codec-image-sha256"),
        "codec image SHA-256 %s equals CODEC_MANIFEST.txt" % sha(merged))
    res(len(merged) == int(cman.get("codec-image-size", "0")), "codec image is %d bytes" % len(merged))
    cfails = codec_check.check(merged, lab, lay, man.get("image-sha256"), out=lambda s: out("       " + s))
    res(not cfails, "dm32-codec-check: only the codec slot was added (%d fail(s))" % len(cfails))
    slot = merged[CODEC_SLOT - APP_START:]
    if len(slot) >= 128:
        import struct
        f = struct.unpack_from("<8I", slot, 0)
        code, tables = slot[f[2]:f[2] + f[3]], slot[f[5]:f[5] + f[6]]
        res(sha(code) == cman.get("codec-code-sha256") and len(code) == int(cman.get("codec-code-len", "0")),
            "codec code: %d bytes, SHA-256 of the dm32-nrf-049 codec map" % len(code))
        res(sha(tables) == cman.get("codec-tables-sha256") and len(tables) == int(cman.get("codec-tables-len", "0")),
            "codec tables: %d bytes, SHA-256 of the dm32-nrf-049 codec map" % len(tables))
    files = expected_files(backup, lab, merged)
    res(installed == files["installed"], "expected_progmem.bin is the backup with the lab image at 0xC000 (the "
                                         "radio's program flash now, as Test-Dm32Progmem -Against installed showed)")
    res(app_from_dump == backup[APP_START:APP_END], "app_from_dump.bin is the backup's 0xC000..0x100000")
    rec = files["rx-only-recovery.bin"]
    res(sha(rec) == cman.get("recovery-sha256"), "rx-only-recovery.bin SHA-256 %s equals CODEC_MANIFEST.txt" % sha(rec))
    app_n = -(-len(lab) // SECTOR) * SECTOR
    for name in ("expected_codec_progmem.bin", "expected_recovery_progmem.bin"):
        b = files[name]
        res(len(b) == PROGMEM_SIZE and b[:APP_START] == backup[:APP_START]
            and b[APP_START:APP_START + app_n] == installed[APP_START:APP_START + app_n],
            "%s: 1 MB; bootloader identical to the backup; application sectors identical to the lab image" % name)
    c = files["expected_codec_progmem.bin"]
    res(c[APP_START + app_n:CODEC_SLOT] == b"\xff" * (CODEC_SLOT - APP_START - app_n)
        and c[CODEC_SLOT:CODEC_SLOT + 4] == CODEC_MAGIC
        and c[APP_START:APP_START + len(merged)] == merged and c[APP_START + len(merged):] == b"\xff" * (APP_END - APP_START - len(merged)),
        "expected_codec_progmem.bin: 0xFF from 0x%X, the codec slot at 0x%X, 0xFF after the image to 0x100000"
        % (APP_START + app_n, CODEC_SLOT))
    r = files["expected_recovery_progmem.bin"]
    res(r[APP_START + app_n:] == b"\xff" * (APP_END - APP_START - app_n),
        "expected_recovery_progmem.bin: 0xFF from 0x%X to 0x100000 (no codec)" % (APP_START + app_n))
    files["app_from_dump.bin"] = app_from_dump
    return fails, files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("upstream", "progmem", "fw", "image", "codec-image", "out"):
        ap.add_argument("--" + name, required=True)
    ap.add_argument("--manifest", default=os.path.join(ROOT, "hardware", "install-kit", "MANIFEST.txt"))
    ap.add_argument("--codec-manifest", default=os.path.join(ROOT, "hardware", "install-kit", "CODEC_MANIFEST.txt"))
    a = ap.parse_args(argv)
    if prep.in_git_tree(a.out):
        ap.error("--out is inside a Git working tree: these files hold the radio's firmware and the stock codec")
    sys.path.insert(0, os.path.join(os.path.abspath(a.upstream), "stub"))
    import stubtool
    w = load("dm32_stubtool", "dm32-stubtool.py")
    lay = codec_check.board_layout(os.path.abspath(a.upstream))
    data = {}
    for k, path in (("backup", a.progmem), ("installed", os.path.join(a.fw, "expected_progmem.bin")),
                    ("app_from_dump", os.path.join(a.fw, "app_from_dump.bin")), ("lab", a.image),
                    ("merged", a.codec_image)):
        with open(path, "rb") as f:
            data[k] = f.read()
    man, cman = read_manifest(a.manifest), read_manifest(a.codec_manifest)
    keep = int(cman.get("keep-below", "0x77000"), 0)
    lines = []

    def out(s):
        print(s)
        lines.append(s)
    fails, files = check(data["backup"], data["installed"], data["app_from_dump"], data["lab"], data["merged"],
                         man, cman, lay, out)
    if not fails:
        fails += rehearse(stubtool, w, data["backup"], data["installed"], data["lab"], data["merged"], files, keep, out)
    if fails:
        out("RESULT: %d check(s) FAILED: nothing written" % fails)
        return 1
    os.makedirs(a.out, exist_ok=True)
    for name in ("expected_codec_progmem.bin", "rx-only-recovery.bin", "expected_recovery_progmem.bin"):
        b = files[name]
        p = os.path.join(a.out, name)
        if os.path.exists(p):
            with open(p, "rb") as f:
                if f.read() != b:
                    out("[FAIL] %s exists and differs: not overwritten (move it away and run again)" % p)
                    return 1
        else:
            with open(p, "wb") as f:
                f.write(b)
        out("[OK]   %s  SHA-256 %s" % (name, sha(b)))
    out("codec-image-sha256: %s" % sha(data["merged"]))
    out("RESULT: codec install ready (offline)")
    with open(os.path.join(a.out, "PREP-CODEC.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
