#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""PROPOSED, PENDING VERIFICATION, NOT APPROVED FOR A RADIO. Offline preparation of the Capacity Plus pilot install
(research/30): from the INSTALLED Phase 10.3 image (application 7ef684f5 + the owner's NRF-049 codec slot,
baseline-merged-sha256 of CAPPLUS_MANIFEST.txt) to the pilot's application (rx-only-capplus.cfg: profile B + the
receive-only Capacity Plus observer, overlay patch 0015) with the SAME codec slot; the way back to the installed
Phase 10.3 image (primary rollback) and to the Phase 10 image 4bbc68e9 (secondary recovery). No radio, no serial port,
no stock file. Nothing proprietary is written to Git: --out must be outside any Git tree.

The checks and rehearsals are tools/dm32-sysmgr-p103-prep.py's, as tools/dm32-sysmgr-p109-prep.py uses them, with the
pilot in place of Phase 10.9: the update image is the pilot's application + 0xFF + the installed codec slot, byte for
byte; the window ends at the sector after the largest of the three applications (0x7B000, 111 sectors) and equals the
manifest's keep-from; after the update the bootloader and 0x7B000..0x100000 are those of the radio now; the sectors
that change are exactly the manifest's update-sectors-expected. Rehearsals a..n on upstream's real stubtool.Radio and
FakeRadio, all with --keep-from 0x7B000: the update, interrupted and resumed, interrupted and rolled back, the refusals
(no codec slot, stock flash, data above 0x7B000), the rollback to Phase 10.3, interrupted and resumed, the return to
stock, the older fallback (optional files), update-rollback-update, the recovery to Phase 10, interrupted and resumed,
and from every mixed state.

Inputs, in --fw (the same as the Phase 10.9 kit's): rfoundry_dm32_rx-only-sysmgr-p103_codec.bin (the installed Phase
10.3 image, the primary rollback), expected_p103_progmem.bin (the radio's program flash now, verified on the radio),
rfoundry_dm32_rx-only-sysmgr-p10_codec.bin and expected_p10_progmem.bin (Phase 10: the secondary recovery and the
program flash after it), app_from_dump.bin; the verified backup (--progmem); the pilot's application image (--image).
Writes into --out:
  rfoundry_dm32_rx-only-capplus_codec.bin  the update image (holds the owner's codec: never in Git)
  expected_capplus_progmem.bin             what the program flash must be after the update
  PREP-CAPPLUS.txt                         every result and SHA-256

  py tools\\dm32-capplus-prep.py --upstream C:\\dm32\\RadioFoundry --progmem C:\\dm32\\backup\\read1\\progmem.bin ^
     --fw C:\\dm32\\fw --image C:\\dm32\\fw\\rfoundry_dm32_rx-only-capplus.bin --out C:\\dm32\\fw
Exit 0 ready, 1 a check failed (nothing written), 2 usage or a missing file.
"""
import argparse
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


p103 = load("dm32_sysmgr_p103_prep_capplus", "dm32-sysmgr-p103-prep.py")
sp = p103.sp
sha, put = sp.sha, p103.put
NAMES = {"image": "rfoundry_dm32_rx-only-capplus.bin", "update": "rfoundry_dm32_rx-only-capplus_codec.bin",
         "expected": "expected_capplus_progmem.bin", "prep": "PREP-CAPPLUS.txt",
         "ready": "RESULT: Capacity Plus pilot update ready (offline, PROPOSED, pending verification)"}


def relabel():
    """p103-prep's wording with the pilot two steps later, in a single pass (no replacement is replaced again): its
    target (Phase 10.3) is the pilot, its installed image (Phase 10) is Phase 10.3, its secondary (Phase 9) Phase 10."""
    table = {
        "expected_p103_progmem.bin": NAMES["expected"], "expected_sysmgr_progmem.bin": "expected_p10_progmem.bin",
        "expected_p10_progmem.bin": "expected_p103_progmem.bin", "SYSMGR_P103_MANIFEST.txt": "CAPPLUS_MANIFEST.txt",
        "SYSMGR_UPDATE_MANIFEST.txt": "SYSMGR_P103_MANIFEST.txt", "SYSMGR_MANIFEST.txt": "SYSMGR_UPDATE_MANIFEST.txt",
        "Phase 10.3": "Cap+ pilot", "Phase 10.1": "Phase 10.1", "Phase 10": "Phase 10.3", "Phase 9": "Phase 10",
    }
    pat = re.compile("|".join(re.escape(k) for k in sorted(table, key=len, reverse=True)))
    return lambda s: pat.sub(lambda mt: table[mt.group(0)], s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    for name in ("upstream", "progmem", "fw", "image", "out"):
        ap.add_argument("--" + name, required=True)
    hw = os.path.join(ROOT, "hardware")
    ap.add_argument("--manifest", default=os.path.join(hw, "capplus-kit", "CAPPLUS_MANIFEST.txt"))
    ap.add_argument("--p103-manifest", default=os.path.join(hw, "sysmgr-p103-kit", "SYSMGR_P103_MANIFEST.txt"))
    ap.add_argument("--update-manifest", default=os.path.join(hw, "sysmgr-kit", "SYSMGR_UPDATE_MANIFEST.txt"))
    ap.add_argument("--codec-manifest", default=os.path.join(hw, "install-kit", "CODEC_MANIFEST.txt"))
    a = ap.parse_args(argv)
    if sp.prep.in_git_tree(a.out):
        ap.error("--out is inside a Git working tree: these files hold the radio's firmware and the stock codec")
    sys.path.insert(0, os.path.join(os.path.abspath(a.upstream), "stub"))
    import stubtool
    w = load("dm32_stubtool_capplus", "dm32-stubtool.py")
    lay = sp.codec_check.board_layout(os.path.abspath(a.upstream))
    d = {}
    try:
        for k, path in (("backup", a.progmem), ("now", os.path.join(a.fw, "expected_p103_progmem.bin")),
                        ("installed", os.path.join(a.fw, "rfoundry_dm32_rx-only-sysmgr-p103_codec.bin")),
                        ("secondary", os.path.join(a.fw, "rfoundry_dm32_rx-only-sysmgr-p10_codec.bin")),
                        ("sysmgr_now", os.path.join(a.fw, "expected_p10_progmem.bin")),
                        ("app_from_dump", os.path.join(a.fw, "app_from_dump.bin")), ("p103", a.image)):
            with open(path, "rb") as f:
                d[k] = f.read()
    except OSError as e:
        print("dm32-capplus-prep: %s" % e)
        return 2
    man, p103man, uman, cman = (sp.read_manifest(p) for p in (a.manifest, a.p103_manifest, a.update_manifest,
                                                               a.codec_manifest))
    lines = []
    tr = relabel()

    def out(s, relabeled=True):
        s = tr(s) if relabeled else s
        print(s)
        lines.append(s)
    status = man.get("approval-status", "(none)")
    if status.split(" ")[0] != "PROPOSED":
        out("[NOTE] approval-status: %s" % status, relabeled=False)
    else:
        out("[NOTE] CAPPLUS_MANIFEST.txt approval-status PROPOSED: this prepares and rehearses offline only; no kit "
            "script writes a radio", relabeled=False)
    fallback = None
    fb = [os.path.join(a.fw, x) for x in ("rfoundry_dm32_rx-only-lab_codec.bin", "expected_codec_progmem.bin")]
    if all(os.path.exists(p) for p in fb):
        fallback = []
        for p in fb:
            with open(p, "rb") as f:
                fallback.append(f.read())
        fallback = tuple(fallback)
        if sha(fallback[0]) != cman.get("codec-image-sha256"):
            out("[FAIL] rfoundry_dm32_rx-only-lab_codec.bin is not CODEC_MANIFEST.txt's codec image", relabeled=False)
            return 1
    # p103-prep's roles two steps later: its uman (the target's predecessor) is SYSMGR_P103_MANIFEST.txt, which names
    # the Phase 10.3 application and the Phase 10 image as its baseline; its sman is SYSMGR_UPDATE_MANIFEST.txt
    fails, files = p103.check(d, man, p103man, uman, cman, lay, out)
    keep_from = int(man.get("keep-from", "0"), 0)
    if not fails:
        fails += p103.rehearse(stubtool, w, d, files, keep_from, fallback, out)
    if fails:
        out("RESULT: %d check(s) FAILED: nothing written" % fails, relabeled=False)
        return 1
    os.makedirs(a.out, exist_ok=True)
    if not (put(os.path.join(a.out, NAMES["update"]), files["update"], out)
            and put(os.path.join(a.out, NAMES["expected"]), files[p103.OUT_EXPECTED], out)):
        return 1
    diff = files["diff"]
    out("[OK]   %s  SHA-256 %s" % (NAMES["update"], sha(files["update"])), relabeled=False)
    out("[OK]   %s  SHA-256 %s" % (NAMES["expected"], sha(files[p103.OUT_EXPECTED])), relabeled=False)
    out("variant: %s" % man.get("variant"), relabeled=False)
    out("capplus-image-sha256: %s" % sha(d["p103"]), relabeled=False)
    out("capplus-codec-image-sha256: %s" % sha(files["update"]), relabeled=False)
    out("rollback-image-sha256: %s" % sha(d["installed"]), relabeled=False)
    out("recovery-image-sha256: %s" % sha(d["secondary"]), relabeled=False)
    out("update-sectors: %d (0x%X..0x%X)" % (len(diff), min(diff), max(diff) + sp.SECTOR), relabeled=False)
    out("rollback-sectors: %d" % len(files["rollback"]), relabeled=False)
    out("recovery-sectors: %d" % len(files["recovery"]), relabeled=False)
    out("keep-from: 0x%X (update window 0x%X..0x%X, %d sectors at most)" % (keep_from, sp.APP_START, keep_from,
                                                                          (keep_from - sp.APP_START) // sp.SECTOR),
        relabeled=False)
    out(NAMES["ready"], relabeled=False)
    with open(os.path.join(a.out, NAMES["prep"]), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
