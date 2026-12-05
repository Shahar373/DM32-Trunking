#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""PROPOSED, NOT APPROVED FOR A RADIO. Offline preparation of the System Manager UPDATE Phase 10.3 -> Phase 10.9
(research/29i): from the INSTALLED Phase 10.3 image (application 7ef684f5 + the owner's NRF-049 codec slot,
baseline-merged-sha256 of SYSMGR_P109_MANIFEST.txt) to a Phase 10.9 application with the SAME codec slot, profile A
(rx-only-sysmgr.cfg, the standard RX-only System Manager) or B (rx-only-diag.cfg, the modem's receive counters); the
way back to the installed Phase 10.3 image (primary rollback) and to the Phase 10 image 4bbc68e9 (secondary recovery).
No radio, no serial port, no stock file. Nothing proprietary is written to Git: --out must be outside any Git tree.

The checks and rehearsals are tools/dm32-sysmgr-p103-prep.py's, one step later: what that tool calls the installed
Phase 10 image is here the installed Phase 10.3 image, its Phase 9 secondary is here Phase 10, and its manifests move
with them (SYSMGR_P103_MANIFEST.txt names the Phase 10.3 application, SYSMGR_UPDATE_MANIFEST.txt the Phase 10 one).
Its output lines are given here with this step's names. Every check of that tool holds, among them: the update image
is the Phase 10.9 application + 0xFF + the installed codec slot, byte for byte; the window ends at the sector after the
largest of the three applications (0x7B000, 111 sectors) and equals the manifest's keep-from; after the update the
bootloader and 0x7B000..0x100000 are those of the radio now; the sectors that change are exactly the manifest's
update-sectors-expected for the profile. Rehearsals a..n on upstream's real stubtool.Radio and FakeRadio, all with
--keep-from 0x7B000: the update, interrupted and resumed, interrupted and rolled back, the refusals (no codec slot,
stock flash, data above 0x7B000), the rollback to Phase 10.3, interrupted and resumed, the return to stock, the older
fallback (optional files), update-rollback-update, the recovery to Phase 10, interrupted and resumed, and from every
mixed state.

Inputs, in --fw: rfoundry_dm32_rx-only-sysmgr-p103_codec.bin (the installed Phase 10.3 image, the primary rollback),
expected_p103_progmem.bin (the radio's program flash now, verified on the radio), rfoundry_dm32_rx-only-sysmgr-p10_codec.bin
and expected_p10_progmem.bin (Phase 10: the secondary recovery and the program flash after it), app_from_dump.bin;
the verified backup (--progmem); the Phase 10.9 application image of the profile (--image).
Writes into --out (profile a or b):
  rfoundry_dm32_rx-only-sysmgr-p109<a|b>_codec.bin  the update image (holds the owner's codec: never in Git)
  expected_p109<a|b>_progmem.bin                    what the program flash must be after the update
  PREP-SYSMGR-P109<A|B>.txt                         every result and SHA-256

  py tools\\dm32-sysmgr-p109-prep.py --profile A --upstream C:\\dm32\\RadioFoundry ^
     --progmem C:\\dm32\\backup\\read1\\progmem.bin --fw C:\\dm32\\fw ^
     --image C:\\dm32\\fw\\rfoundry_dm32_rx-only-sysmgr-p109a.bin --out C:\\dm32\\fw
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


p103 = load("dm32_sysmgr_p103_prep_p109", "dm32-sysmgr-p103-prep.py")
sp = p103.sp
sha, put = sp.sha, p103.put
PROFILES = ("A", "B")
# Keys of SYSMGR_P109_MANIFEST.txt that differ by profile: image-sha256-a, image-size-b, ...
PROFILE_KEYS = ("image-sha256", "image-size", "update-sectors-expected", "variant")


def names(profile):
    x = profile.lower()
    return {"image": "rfoundry_dm32_rx-only-sysmgr-p109%s.bin" % x,
            "update": "rfoundry_dm32_rx-only-sysmgr-p109%s_codec.bin" % x,
            "expected": "expected_p109%s_progmem.bin" % x, "prep": "PREP-SYSMGR-P109%s.txt" % profile,
            "ready": "RESULT: sysmgr Phase 10.9 profile %s update ready (offline, PROPOSED)" % profile}


def profile_manifest(man, profile):
    """The manifest as the p103 checks read it: the profile's own image keys under the plain names."""
    m = dict(man)
    for k in PROFILE_KEYS:
        m[k] = man.get("%s-%s" % (k, profile.lower()), "")
    return m


def relabel(profile):
    """p103-prep's wording, one step later, in a single pass (no replacement is replaced again)."""
    n = names(profile)
    table = {
        "expected_p103_progmem.bin": n["expected"], "expected_sysmgr_progmem.bin": "expected_p10_progmem.bin",
        "expected_p10_progmem.bin": "expected_p103_progmem.bin", "SYSMGR_P103_MANIFEST.txt": "SYSMGR_P109_MANIFEST.txt",
        "SYSMGR_UPDATE_MANIFEST.txt": "SYSMGR_P103_MANIFEST.txt", "SYSMGR_MANIFEST.txt": "SYSMGR_UPDATE_MANIFEST.txt",
        "Phase 10.3": "Phase 10.9 (profile %s)" % profile, "Phase 10.1": "Phase 10.1", "Phase 10": "Phase 10.3",
        "Phase 9": "Phase 10",
    }
    pat = re.compile("|".join(re.escape(k) for k in sorted(table, key=len, reverse=True)))
    return lambda s: pat.sub(lambda mt: table[mt.group(0)], s)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--profile", choices=PROFILES, required=True)
    for name in ("upstream", "progmem", "fw", "image", "out"):
        ap.add_argument("--" + name, required=True)
    hw = os.path.join(ROOT, "hardware")
    ap.add_argument("--manifest", default=os.path.join(hw, "sysmgr-p109-kit", "SYSMGR_P109_MANIFEST.txt"))
    ap.add_argument("--p103-manifest", default=os.path.join(hw, "sysmgr-p103-kit", "SYSMGR_P103_MANIFEST.txt"))
    ap.add_argument("--update-manifest", default=os.path.join(hw, "sysmgr-kit", "SYSMGR_UPDATE_MANIFEST.txt"))
    ap.add_argument("--codec-manifest", default=os.path.join(hw, "install-kit", "CODEC_MANIFEST.txt"))
    a = ap.parse_args(argv)
    if sp.prep.in_git_tree(a.out):
        ap.error("--out is inside a Git working tree: these files hold the radio's firmware and the stock codec")
    n = names(a.profile)
    sys.path.insert(0, os.path.join(os.path.abspath(a.upstream), "stub"))
    import stubtool
    w = load("dm32_stubtool_p109", "dm32-stubtool.py")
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
        print("dm32-sysmgr-p109-prep: %s" % e)
        return 2
    raw, p103man, uman, cman = (sp.read_manifest(p) for p in (a.manifest, a.p103_manifest, a.update_manifest,
                                                               a.codec_manifest))
    man = profile_manifest(raw, a.profile)
    lines = []
    tr = relabel(a.profile)

    def out(s, relabeled=True):
        s = tr(s) if relabeled else s
        print(s)
        lines.append(s)
    if raw.get("approval-status", "").split(" ")[0] != "PROPOSED":
        out("[NOTE] approval-status: %s" % raw.get("approval-status", "(none)"))
    else:
        out("[NOTE] SYSMGR_P109_MANIFEST.txt approval-status PROPOSED: this prepares and rehearses offline only; the "
            "Windows kit refuses to write a radio while the manifest says PROPOSED")
    fallback = None
    fb = [os.path.join(a.fw, x) for x in ("rfoundry_dm32_rx-only-lab_codec.bin", "expected_codec_progmem.bin")]
    if all(os.path.exists(p) for p in fb):
        fallback = []
        for p in fb:
            with open(p, "rb") as f:
                fallback.append(f.read())
        fallback = tuple(fallback)
        if sha(fallback[0]) != cman.get("codec-image-sha256"):
            out("[FAIL] rfoundry_dm32_rx-only-lab_codec.bin is not CODEC_MANIFEST.txt's codec image")
            return 1
    # p103-prep's roles one step later: its uman (the target's predecessor) is SYSMGR_P103_MANIFEST.txt, which names
    # the Phase 10.3 application and the Phase 10 image as its baseline; its sman is SYSMGR_UPDATE_MANIFEST.txt
    fails, files = p103.check(d, man, p103man, uman, cman, lay, out)
    keep_from = int(man.get("keep-from", "0"), 0)
    if not fails:
        fails += p103.rehearse(stubtool, w, d, files, keep_from, fallback, out)
    if fails:
        out("RESULT: %d check(s) FAILED: nothing written" % fails)
        return 1
    os.makedirs(a.out, exist_ok=True)
    if not (put(os.path.join(a.out, n["update"]), files["update"], out)
            and put(os.path.join(a.out, n["expected"]), files[p103.OUT_EXPECTED], out)):
        return 1
    diff = files["diff"]
    out("[OK]   %s  SHA-256 %s" % (n["update"], sha(files["update"])))
    out("[OK]   %s  SHA-256 %s" % (n["expected"], sha(files[p103.OUT_EXPECTED])))
    out("profile: %s (%s)" % (a.profile, man.get("variant")))
    out("p109-image-sha256: %s" % sha(d["p103"]))
    out("p109-codec-image-sha256: %s" % sha(files["update"]))
    out("rollback-image-sha256: %s" % sha(d["installed"]))
    out("recovery-image-sha256: %s" % sha(d["secondary"]))
    out("update-sectors: %d (0x%X..0x%X)" % (len(diff), min(diff), max(diff) + sp.SECTOR))
    out("rollback-sectors: %d" % len(files["rollback"]))
    out("recovery-sectors: %d" % len(files["recovery"]))
    out("keep-from: 0x%X (update window 0x%X..0x%X, %d sectors at most)" % (keep_from, sp.APP_START, keep_from,
                                                                          (keep_from - sp.APP_START) // sp.SECTOR))
    out(n["ready"], relabeled=False)
    with open(os.path.join(a.out, n["prep"]), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
