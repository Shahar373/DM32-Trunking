#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Builds the SYNTHETIC C:\\dm32 tree the Windows CI runs the Phase 10 -> 10.3 update kit in
(Invoke-SysmgrP103Tests.ps1). Everything here is made up and says so: random "firmware" stand-ins of the real sizes
(Phase 9 109 sectors, Phase 10 110, Phase 10.3 111), a random codec in the NRF-049 layout merged by upstream's own
hrc7000_codec.merge, a random backup and data flash (tests/tools/test_sysmgr_p103_prep.make_world), manifests naming
THESE files' SHA-256 (never the real ones), synthetic System Manager profiles. No stock file, codec, dump or real
image. The radio is upstream's FakeRadio behind tests/windows/fake/dm32-stubtool.py, in the installed Phase 10 state.

  make_p103_world.py --repo REPO --root ROOT              the tree
  make_p103_world.py --repo REPO --root ROOT --profiles safe|warn|hazard   (re)write the fake radio's profiles
"""
import argparse
import json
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
    ap.add_argument("--profiles", choices=("safe", "warn", "hazard"))
    a = ap.parse_args(argv)
    repo, root = os.path.abspath(a.repo), os.path.abspath(a.root)
    fake = os.path.join(root, "fake")
    if a.profiles:
        with open(os.path.join(fake, "cpkv.json"), "w") as f:
            json.dump(mu.profiles(repo, a.profiles), f, indent=1)
        print("profiles: %s" % a.profiles)
        return 0
    os.environ["DM32_STANDINS_ONLY"] = "1"
    sys.path.insert(0, os.path.join(repo, "tests", "tools"))
    import test_sysmgr_p103_prep as tp
    w = tp.make_world()
    sha = tp.sha
    assert w["win"] == 0x7B000, hex(w["win"])
    proj = os.path.join(root, "DM32-Trunking")
    for d in ("tools", "hardware"):
        shutil.copytree(os.path.join(repo, d), os.path.join(proj, d),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    t = os.path.join(proj, "tools")
    for name in ("dm32-stubtool", "dm32-t3-export"):
        shutil.copy(os.path.join(t, name + ".py"), os.path.join(t, name + "-real.py"))
        shutil.copy(os.path.join(repo, "tests", "windows", "fake", name + ".py"), os.path.join(t, name + ".py"))
    hw = os.path.join(proj, "hardware")
    mu.manifest(os.path.join(hw, "install-kit", "CODEC_MANIFEST.txt"), dict(w["cman"], **{"keep-below": "0x77000",
                "codec-id": "dm32-049"}), "codec")
    mu.manifest(os.path.join(hw, "sysmgr-kit", "SYSMGR_MANIFEST.txt"), dict(w["sman"], **{"keep-from": "0xE8000"}),
                "Phase 9")
    mu.manifest(os.path.join(hw, "sysmgr-kit", "SYSMGR_UPDATE_MANIFEST.txt"), dict(w["uman"], **{
        "baseline-app-sha256": sha(w["p9"]), "older-fallback-codec-image-sha256": w["cman"]["codec-image-sha256"],
        "codec-id": "dm32-049", "firmware-git": "928a40b9", "baseline-firmware-git": "4dd4e9d4",
        "keep-from": "0x7A000", "update-sectors-max": "110", "codec-slot": "0xE8000"}), "Phase 10")
    mu.manifest(os.path.join(hw, "sysmgr-p103-kit", "SYSMGR_P103_MANIFEST.txt"), dict(w["man"], **{
        "older-fallback-codec-image-sha256": w["cman"]["codec-image-sha256"], "codec-id": "dm32-049",
        "firmware-git": "31278dd3", "baseline-firmware-git": "928a40b9", "secondary-firmware-git": "4dd4e9d4",
        "codec-slot": "0xE8000"}), "Phase 10.3")
    mu.write(os.path.join(root, "backup", "read1", "progmem.bin"), w["backup"])
    fw = os.path.join(root, "fw")
    mu.write(os.path.join(fw, "expected_p10_progmem.bin"), w["now"])
    mu.write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr-p10_codec.bin"), w["installed"])
    mu.write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr-p10.bin"), w["p10"])
    mu.write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr_codec.bin"), w["sec"])
    mu.write(os.path.join(fw, "expected_sysmgr_progmem.bin"), w["sysmgr_now"])
    mu.write(os.path.join(fw, "app_from_dump.bin"), w["backup"][0xC000:])
    mu.write(os.path.join(fw, "rfoundry_dm32_rx-only-lab_codec.bin"), w["codec_img"])
    mu.write(os.path.join(fw, "expected_codec_progmem.bin"), w["codec_state"])
    mu.write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr-p103.bin"), w["p103"])
    mu.write(os.path.join(fake, "progmem.bin"), w["now"])
    mu.write(os.path.join(fake, "q128.bin"), tp.sp.data_flash(29))
    with open(os.path.join(fake, "cpkv.json"), "w") as f:
        json.dump(mu.profiles(repo, "warn"), f, indent=1)
    mu.write(os.path.join(fake, "updated_expected.bin"), tp.sp.write_over(w["now"], w["p103_merged"]))
    print("installed-sha256: %s" % sha(w["installed"]))
    print("update-image-sha256: %s" % sha(w["p103_merged"]))
    print("update-sectors-expected: %s" % w["man"]["update-sectors-expected"])
    print("window: 0x%X" % w["win"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
