#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Builds the SYNTHETIC C:\\dm32 tree the Windows CI runs the PROPOSED Phase 10.3 -> 10.9 update kit in
(Invoke-SysmgrP109Tests.ps1). Everything here is made up and says so: random "firmware" stand-ins of the real sizes,
a random codec in the NRF-049 layout merged by upstream's own hrc7000_codec.merge, a random backup and data flash
(tests/tools/test_sysmgr_p109_prep.make_world), manifests naming THESE files' SHA-256 (never the real ones). The radio
is upstream's FakeRadio behind tests/windows/fake/dm32-stubtool.py, in the installed Phase 10.3 state.

  make_p109_world.py --repo REPO --root ROOT [--approved]
--approved writes approval-status APPROVED (test) into the TEMPORARY tree's manifest only, to check that the other
gates still hold; the Git manifest says PROPOSED (tools/check-repo.sh).
"""
import argparse
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import make_update_world as mu  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--approved", action="store_true")
    a = ap.parse_args(argv)
    repo, root = os.path.abspath(a.repo), os.path.abspath(a.root)
    os.environ["DM32_STANDINS_ONLY"] = "1"
    sys.path.insert(0, os.path.join(repo, "tests", "tools"))
    import test_sysmgr_p109_prep as tp
    wa, wb = tp.make_world("A"), tp.make_world("B")
    sha = tp.sha
    assert wa["now"] == wb["now"] and wa["installed"] == wb["installed"] and wa["win"] == wb["win"] == 0x7B000
    proj = os.path.join(root, "DM32-Trunking")
    if not os.path.isdir(proj):
        for d in ("tools", "hardware"):
            shutil.copytree(os.path.join(repo, d), os.path.join(proj, d),
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        t = os.path.join(proj, "tools")
        for name in ("dm32-stubtool", "dm32-t3-export"):
            shutil.copy(os.path.join(t, name + ".py"), os.path.join(t, name + "-real.py"))
            shutil.copy(os.path.join(repo, "tests", "windows", "fake", name + ".py"), os.path.join(t, name + ".py"))
    hw = os.path.join(proj, "hardware")
    mu.manifest(os.path.join(hw, "install-kit", "CODEC_MANIFEST.txt"), dict(wa["cman"], **{"keep-below": "0x77000",
                "codec-id": "dm32-049"}), "codec")
    mu.manifest(os.path.join(hw, "sysmgr-kit", "SYSMGR_UPDATE_MANIFEST.txt"), dict(wa["uman"], **{
        "codec-id": "dm32-049", "firmware-git": "928a40b9", "keep-from": "0x7A000", "update-sectors-max": "110",
        "codec-slot": "0xE8000"}), "Phase 10")
    mu.manifest(os.path.join(hw, "sysmgr-p103-kit", "SYSMGR_P103_MANIFEST.txt"), dict(wa["p103man"], **{
        "codec-id": "dm32-049", "firmware-git": "31278dd3", "baseline-firmware-git": "928a40b9",
        "keep-from": "0x7B000", "update-sectors-max": "111", "codec-slot": "0xE8000"}), "Phase 10.3")
    man = dict(wa["man"])
    man.update(wb["man"])
    man.update({"approval-status": "APPROVED (test tree only)" if a.approved else "PROPOSED (test)",
                "codec-id": "dm32-049", "firmware-git": "b8e4341c", "baseline-firmware-git": "31278dd3",
                "secondary-firmware-git": "928a40b9", "codec-slot": "0xE8000"})
    mu.manifest(os.path.join(hw, "sysmgr-p109-kit", "SYSMGR_P109_MANIFEST.txt"), man, "Phase 10.9")
    if a.approved:
        print("approval-status: APPROVED (test tree only)")
        return 0
    mu.write(os.path.join(root, "backup", "read1", "progmem.bin"), wa["backup"])
    fw = os.path.join(root, "fw")
    mu.write(os.path.join(fw, "expected_p103_progmem.bin"), wa["now"])
    mu.write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr-p103_codec.bin"), wa["installed"])
    mu.write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr-p10_codec.bin"), wa["sec"])
    mu.write(os.path.join(fw, "expected_p10_progmem.bin"), wa["p10_now"])
    mu.write(os.path.join(fw, "app_from_dump.bin"), wa["backup"][0xC000:])
    mu.write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr-p109a.bin"), wa["p109"])
    mu.write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr-p109b.bin"), wb["p109"])
    fake = os.path.join(root, "fake")
    mu.write(os.path.join(fake, "progmem.bin"), wa["now"])
    mu.write(os.path.join(fake, "q128.bin"), tp.sp.data_flash(29))
    print("installed-sha256: %s" % sha(wa["installed"]))
    for wd in (wa, wb):
        x = wd["profile"].lower()
        print("update-sectors-expected-%s: %s" % (x, wd["man"]["update-sectors-expected-" + x]))
    print("window: 0x%X" % wa["win"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
