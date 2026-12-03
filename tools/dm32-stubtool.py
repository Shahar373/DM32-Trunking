#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
"""Board-aware front end to upstream's stub/stubtool.py for the install kit's program-flash writes.

Why (research/17): upstream's write_image() refuses to write when the 4 bytes at 0xC000 are STAGE_MAGIC (2c1101c0),
the first word of RadioFoundry's DB25-D first stage. That word is the HR_C7000 vendor application's entry (upstream
boot/README.md: the stage "starts with the 6 bytes of the stock entry"), so a DM-32UV still running its stock
DM32.NRF.01.049 firmware has it at 0xC000 too, and the first install of a plain RadioFoundry image is refused:

  this radio has RadioFoundry's first stage at 0xC000 and the image does not start with it ...

The check never asks whether the board has a first stage. Here it does, from upstream's own board registry
(rfoundry.boards: first_stage), for the board the stub CONFIRMED by its HELLO echo:

  board confirmed and it has a first stage (DB25-D)   upstream's check, unchanged
  no board confirmed (GENERIC)                        upstream's check, unchanged
  0xC000 does not hold 2c1101c0, or the image starts with it          the check does not apply, as upstream
  board without a first stage (DM-32UV), 0xC000 holds 2c1101c0,
  image is a RadioFoundry build for that board         written: the word is the vendor's entry, not a stage
  the same, image anything else                        refused before anything is written

Everything else is upstream's code, unmodified: CONFIG echo, check_write_range (0xC000..0x100000 only), the flash ID,
image sanity, CRC read-back per sector and the final CRC pass. This front end itself refuses --force,
--replace-stage, --boot*, --attach and the other flags the install kit never uses, and needs --board with --write-app.

--keep-below ADDR (this front end's own option, not passed to upstream): with --write-app, every sector the write would
change must lie at or above ADDR. The codec install (research/23) uses --keep-below 0x77000: over the installed lab
image the merged codec image differs only in 0x77000..0x100000 (upstream's write_image skips sectors whose CRC already
matches), so the RX-only application sectors are never erased. Any sector below ADDR to write: refused before the
first sector write (exit 2), e.g. when the radio does not hold the lab image the merge was made from.

Exit codes, so the caller can tell the two failures apart:
  0  done (written and verified, or a non-write command succeeded)
  2  failed BEFORE the first sector write: the radio's program flash is as it was
  3  failed AFTER sector writes began: the application area may be mixed; rerun the same command (it resumes)

  py tools\\dm32-stubtool.py --upstream C:\\dm32\\RadioFoundry COM4 --board dm32 --slow-cable --baud off \\
     --write-app C:\\dm32\\fw\\rfoundry_dm32_rx-only-lab.bin
"""
import os
import sys

EXIT_OK, EXIT_NOT_WRITTEN, EXIT_INTERRUPTED = 0, 2, 3
REFUSED = ("--force", "--replace-stage", "--attach", "--rfoundry-enter", "--write-test", "--write-q128", "--yes", "-y",
           "--stub", "--load-base", "--legacy-stub", "--write-progmem")
REFUSED_PREFIX = ("--boot", "--erase")


class Refused(Exception):
    pass


def check_args(argv):
    for a in argv:
        flag = a.split("=", 1)[0]
        if flag in REFUSED or flag.startswith(REFUSED_PREFIX):
            raise Refused("%s is never used by the install kit" % flag)
    if any(a.split("=", 1)[0] == "--write-app" for a in argv):
        if not any(a.split("=", 1)[0] == "--board" for a in argv):
            raise Refused("--write-app needs --board (without it no board check runs and the stub stays GENERIC)")


def load_stubtool(upstream):
    stub = os.path.join(upstream, "stub")
    if not os.path.isfile(os.path.join(stub, "stubtool.py")):
        raise Refused("no stub/stubtool.py under %s" % upstream)
    if stub not in sys.path:
        sys.path.insert(0, stub)
    import stubtool
    return stubtool


def board_key(st, prof):
    """The board id of a confirmed stub profile, or None (GENERIC, or no CONFIG echo)."""
    if prof is None:
        return None
    return next((k for k, b in st.C7_BOARDS.items() if b is prof), None)


def has_first_stage(st, key):
    return st.rfoundryboards.BOARDS[key].first_stage is not None


def stage_decision(st, key, head, image):
    """(replace_stage, note) for upstream's write_image. Raises st.DumpError when the write must not happen."""
    if key is None or has_first_stage(st, key) or head != st.STAGE_MAGIC or image[:4] == st.STAGE_MAGIC:
        return False, None
    why = st.image_board_check(image, key)
    if why is not None or b"RadioFoundry" not in image:
        raise st.DumpError("0x%X holds the vendor entry %s and the %s has no RadioFoundry first stage, but the image is "
                           "not a RadioFoundry build for it%s: nothing written"
                           % (st.APP_START, head.hex(), st.C7_BOARDS[key]["name"], ": " + why if why else ""))
    return True, ("0x%X holds %s, the stock application's entry word (the %s has no RadioFoundry first stage, "
                  "upstream registry first_stage = null): writing the RadioFoundry image over it"
                  % (st.APP_START, head.hex(), st.C7_BOARDS[key]["name"]))


class State:
    def __init__(self, keep_below=None):
        self.started = False        # a sector write was sent to the radio
        self.notes = []
        self.keep_below = keep_below    # no progmem sector below this may be written (None: no limit)
        self.written = []           # sector addresses handed to write_sectors, in order


def take_keep_below(argv):
    """(argv without --keep-below, the address or None). Raises Refused on a bad or misplaced value."""
    out, keep, i = [], None, 0
    while i < len(argv):
        a = argv[i]
        if a == "--keep-below" or a.startswith("--keep-below="):
            v = a.split("=", 1)[1] if "=" in a else (argv[i + 1] if i + 1 < len(argv) else "")
            i += 1 if "=" in a else 2
            try:
                keep = int(v, 0)
            except ValueError:
                raise Refused("--keep-below needs an address, e.g. 0x77000")
            if keep % 0x1000 or not 0xC000 < keep < 0x100000:
                raise Refused("--keep-below 0x%X: a 4 KB boundary inside 0xC000..0x100000" % keep)
            continue
        out.append(a)
        i += 1
    if keep is not None and not any(a.split("=", 1)[0] == "--write-app" for a in out):
        raise Refused("--keep-below only goes with --write-app")
    return out, keep


def install(st, state=None, out=print):
    """Wrap Radio.write_image and Radio.write_sectors (once). Returns the State that records whether writing began."""
    state = state or State()
    R = st.Radio
    orig_image = getattr(R, "_dm32_orig_write_image", R.write_image)
    orig_sectors = getattr(R, "_dm32_orig_write_sectors", R.write_sectors)
    R._dm32_orig_write_image, R._dm32_orig_write_sectors = orig_image, orig_sectors

    def write_image(self, image, progress=None, replace_stage=False):
        if replace_stage:
            raise st.DumpError("--replace-stage is never passed through dm32-stubtool: nothing written")
        image = bytes(image)
        key = board_key(st, self.configured)
        rs = False
        if key is not None and not has_first_stage(st, key):
            self.check_writable()
            head = self.read_flash("progmem", st.APP_START, 4)
            rs, note = stage_decision(st, key, head, image)
            if note:
                state.notes.append(note)
                out("dm32-stubtool: " + note)
        return orig_image(self, image, progress=progress, replace_stage=rs)

    def write_sectors(self, mem, data, start, todo, progress=None):
        todo = list(todo)
        if state.keep_below is not None and mem == "progmem":
            low = [a for a in todo if a < state.keep_below]
            if low and not state.started:
                raise st.DumpError("--keep-below 0x%X: the write would change %d sector(s) below it (from 0x%X): the "
                                   "radio does not hold the application this image was made over. Nothing written"
                                   % (state.keep_below, len(low), min(low)))
            if low:
                raise st.DumpError("--keep-below 0x%X: refused a later write below it at 0x%X" % (state.keep_below, min(low)))
        state.written.extend(a for a in todo if mem == "progmem")
        if todo and not state.started:
            state.started = True
            out("dm32-stubtool: WRITE BEGINS (%d sector(s) of the %s from 0x%X)" % (len(todo), mem, min(todo)))
        return orig_sectors(self, mem, data, start, todo, progress)

    R.write_image, R.write_sectors = write_image, write_sectors
    return state


def main(argv=None, out=print, st=None):
    """st: an already imported stubtool (the tests pass upstream's, or a stand-in)."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 2 or argv[0] != "--upstream":
        out("usage: dm32-stubtool.py --upstream DIR <stubtool arguments>")
        return EXIT_NOT_WRITTEN
    upstream, rest = argv[1], argv[2:]
    try:
        rest, keep = take_keep_below(rest)
        check_args(rest)
        st = st or load_stubtool(upstream)
    except Refused as e:
        out("dm32-stubtool: refused: %s. Nothing was sent to the radio." % e)
        out("dm32-stubtool: RESULT: NOT WRITTEN (refused before any write; the program flash is as it was)")
        return EXIT_NOT_WRITTEN
    sys.modules.setdefault("stubtool", st)
    state = install(st, State(keep), out=out)
    if keep is not None:
        out("dm32-stubtool: --keep-below 0x%X: no sector below it will be written" % keep)
    try:
        rc = st.main(rest)
    except KeyboardInterrupt:
        rc = 1
    if rc == 0:
        out("dm32-stubtool: RESULT: OK")
        return EXIT_OK
    if state.started:
        out("dm32-stubtool: RESULT: WRITE INTERRUPTED (sector writes had begun; the application area may be mixed). "
            "Radio off, then run the same command again: it skips the sectors already right.")
        return EXIT_INTERRUPTED
    out("dm32-stubtool: RESULT: NOT WRITTEN (stopped before the first sector write; the program flash is as it was)")
    return EXIT_NOT_WRITTEN


if __name__ == "__main__":
    sys.exit(main())
