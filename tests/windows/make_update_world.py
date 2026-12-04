#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Builds the SYNTHETIC C:\\dm32 tree the Windows CI runs the Phase 10 update kit in (Invoke-SysmgrUpdateTests.ps1).
Everything here is made up and says so: random "firmware" stand-ins, a random codec in the NRF-049 layout merged by
upstream's own hrc7000_codec.merge, a random backup and data flash (tests/tools/test_sysmgr_update_prep.make_world),
manifests naming THESE files' SHA-256 (never the real ones), synthetic System Manager profiles. No stock file, no
codec, no dump, no real image. The radio is upstream's FakeRadio behind tests/windows/fake/dm32-stubtool.py.

  make_update_world.py --repo REPO --root ROOT              the tree, the fake radio in the Phase 9 installed state
  make_update_world.py --repo REPO --root ROOT --profiles safe|warn|hazard   (re)write the fake radio's profiles
"""
import argparse
import json
import os
import shutil
import sys

PROFILES = ("table-only.json", "multisite.json", "draft.json")


def profiles(repo, kind):
    sys.path.insert(0, os.path.join(repo, "tests", "tools"))
    import test_t3_profile as tt
    if kind == "safe":
        recs = tt.export(tt.example("table-only.json"), tt.example("calculated.json"))
    else:
        recs = tt.export(*(tt.example(n) for n in PROFILES))
    if kind == "hazard":                    # a disabled site's channel stored unparked, as an older PC tool would
        for k, v in list(recs.items()):
            if k >= 0x0200 and v[1] == 0x80:
                recs[k] = v[:1] + b"\x00" + v[2:]
    return {"0x%04X" % k: v.hex() for k, v in sorted(recs.items())}


def write(path, b):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b)


def manifest(path, kv, head):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="\n") as f:
        f.write("# SYNTHETIC test manifest (%s): names the CI's made-up files, never a real image\n" % head)
        for k, v in kv.items():
            f.write("%s: %s\n" % (k, v))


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
            json.dump(profiles(repo, a.profiles), f, indent=1)
        print("profiles: %s" % a.profiles)
        return 0
    os.environ["DM32_STANDINS_ONLY"] = "1"
    sys.path.insert(0, os.path.join(repo, "tests", "tools"))
    import test_sysmgr_update_prep as tu
    w = tu.make_world()
    sha = tu.sha
    # the project tree: tools and hardware copied, the radio-facing tools replaced by the test shims
    proj = os.path.join(root, "DM32-Trunking")
    for d in ("tools", "hardware"):
        shutil.copytree(os.path.join(repo, d), os.path.join(proj, d),
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    t = os.path.join(proj, "tools")
    for name in ("dm32-stubtool", "dm32-t3-export"):
        shutil.copy(os.path.join(t, name + ".py"), os.path.join(t, name + "-real.py"))
        shutil.copy(os.path.join(repo, "tests", "windows", "fake", name + ".py"), os.path.join(t, name + ".py"))
    hw = os.path.join(proj, "hardware")
    win = tu.window(w["p9"], w["p10"])
    assert win == 0x7A000, hex(win)
    manifest(os.path.join(hw, "install-kit", "CODEC_MANIFEST.txt"), dict(w["cman"], **{"keep-below": "0x77000",
             "codec-id": "dm32-049"}), "codec")
    manifest(os.path.join(hw, "sysmgr-kit", "SYSMGR_MANIFEST.txt"), dict(w["sman"], **{"keep-from": "0xE8000"}),
             "Phase 9")
    manifest(os.path.join(hw, "sysmgr-kit", "SYSMGR_UPDATE_MANIFEST.txt"), dict(w["uman"], **{
        "older-fallback-codec-image-sha256": w["cman"]["codec-image-sha256"], "codec-id": "dm32-049",
        "firmware-git": "928a40b9", "baseline-firmware-git": "4dd4e9d4", "codec-slot": "0xE8000"}), "Phase 10")
    # the owner's PC: backup, fw, and the fake radio in the installed Phase 9 state
    write(os.path.join(root, "backup", "read1", "progmem.bin"), w["backup"])
    fw = os.path.join(root, "fw")
    write(os.path.join(fw, "expected_sysmgr_progmem.bin"), w["now"])
    write(os.path.join(fw, "app_from_dump.bin"), w["backup"][0xC000:])
    write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr_codec.bin"), w["installed"])
    write(os.path.join(fw, "rfoundry_dm32_rx-only-lab_codec.bin"), w["codec_img"])
    write(os.path.join(fw, "expected_codec_progmem.bin"), w["codec_state"])
    write(os.path.join(fw, "rfoundry_dm32_rx-only-sysmgr-p10.bin"), w["p10"])
    write(os.path.join(fake, "progmem.bin"), w["now"])
    write(os.path.join(fake, "q128.bin"), tu.sp.data_flash(29))
    with open(os.path.join(fake, "cpkv.json"), "w") as f:
        json.dump(profiles(repo, "warn"), f, indent=1)
    write(os.path.join(fake, "updated_expected.bin"), tu.sp.write_over(w["now"], w["p10_merged"]))
    print("installed-sha256: %s" % sha(w["installed"]))
    print("update-image-sha256: %s" % sha(w["p10_merged"]))
    print("window: 0x%X" % win)
    return 0


if __name__ == "__main__":
    sys.exit(main())
