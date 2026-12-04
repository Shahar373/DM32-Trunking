#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""TEST SHIM, never on a lab PC: stands in for tools/dm32-stubtool.py in the Windows CI's synthetic C:\\dm32 tree
(tests/windows/Invoke-SysmgrUpdateTests.ps1). It runs the REAL front end (dm32-stubtool-real.py beside it, a copy of
tools/dm32-stubtool.py) and upstream's REAL stubtool.main, with one change: the serial port is upstream's own FakeRadio
(stubtool.FakeRadio, the emulated boot ROM, stub and flash), whose program flash and data flash are kept in files in
DM32_FAKE_DIR (progmem.bin, q128.bin) between runs, as a radio keeps its flash between power cycles.
  DM32_FAKE_STOP_AFTER=N   power lost before the N+1th sector write (an interrupted write)
  DM32_FAKE_LOG=FILE       every sector address written is appended there
No serial port is opened; nothing here can reach a radio."""
import importlib.util
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("dm32_stubtool_real", os.path.join(HERE, "dm32-stubtool-real.py"))
w = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(w)
# imported as a module (dm32-sysmgr-update-prep.py's rehearsals load the front end by path): the real one's functions
for _k, _v in vars(w).items():
    if not _k.startswith("__") and _k != "main":
        globals().setdefault(_k, _v)


def main(argv):
    fake_dir = os.environ["DM32_FAKE_DIR"]
    if len(argv) < 2 or argv[0] != "--upstream":
        return w.main(argv)
    sys.path.insert(0, os.path.join(argv[1], "stub"))
    import stubtool as st
    try:
        import serial  # noqa: F401  (never used: open_port is replaced below)
    except ImportError:
        # upstream's main imports pyserial before it opens a port; no port is opened here, so a stand-in module is
        # enough (upstream allows one: "A stand-in serial module (tests, wrappers) may lack it")
        sys.modules["serial"] = types.ModuleType("serial")
    with open(os.path.join(fake_dir, "progmem.bin"), "rb") as f:
        progmem = f.read()
    with open(os.path.join(fake_dir, "q128.bin"), "rb") as f:
        q128 = f.read()
    univ = st.stub_univ_image()
    lay = st.univ_layout(univ)
    fake = st.FakeRadio({"progmem": progmem, "q128": q128}, stub_len=(len(univ) + st.BLOCK - 1) // st.BLOCK * st.BLOCK)
    fake.univ = {"run": 0x30000, "end": lay[1], "board": 0, "flags": 0, "honor": True}
    fake.port = "fake"
    st.open_port = lambda serial, path: fake

    stop = os.environ.get("DM32_FAKE_STOP_AFTER")
    log = os.environ.get("DM32_FAKE_LOG")
    orig = st.Radio.write_sector
    count = [0]

    def write_sector(self, mem, a, sec):
        if stop is not None and count[0] == int(stop):
            raise st.DumpError("TEST: power lost before the sector write at 0x%X" % a)
        count[0] += 1
        if log:
            with open(log, "a") as f:
                f.write("%s 0x%06X\n" % (mem, a))
        return orig(self, mem, a, sec)
    st.Radio.write_sector = write_sector
    try:
        return w.main(argv, st=st)
    finally:
        for name in ("progmem", "q128"):
            with open(os.path.join(fake_dir, name + ".bin"), "wb") as f:
                f.write(bytes(fake.images[name]))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
