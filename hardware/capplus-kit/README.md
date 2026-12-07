<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Capacity Plus pilot install, Phase 10.3 to the pilot (PROPOSED, PENDING VERIFICATION)

**Status: PROPOSED, PENDING VERIFICATION. Not approved for a radio.** `CAPPLUS_MANIFEST.txt` says
`approval-status: PROPOSED` and `verification-status: PENDING`; `tools/check-repo.sh` fails if either changes, or if
this folder holds anything but the manifest and this file. There is **no script here that writes a radio**: the
preparation and its rehearsals are offline only ([research/30](../../research/30_CAPPLUS_REST_PILOT.md) §9).

## What it would install

| Image | Config | SHA-256 | Size | Sectors |
|---|---|---|---|---|
| Capacity Plus pilot (profile B + patch 0015) | `firmware/configs/rx-only-capplus.cfg` | `d996921850bd53f14cdbaadd78a1c112707b051d7b7780f25e09c64865822c7e` | 451,896 B | 111 |

Firmware `b371d2ba` (overlay `rx-only-capplus`), RX-only (`check-no-rf.sh` PASS), reproducible (`make fw-capplus`),
the same codec slot as the radio now (`dm32-049`), update window `0xC000..0x7B000` (111 sectors,
`--keep-from 0x7B000`: the Phase 10.3 window, not widened). Bootloader, codec slot and data flash (calibration,
settings, channels, profiles) are never written. The observer is off at every start: `radio capplus on` turns it on.

## Ways back

| Route | Image | Application verified here |
|---|---|---|
| Primary rollback | installed Phase 10.3 (`0a261aa4…`, app `7ef684f5`, firmware 31278dd3) | yes: rebuilt byte-identical from overlay `31278dd3` |
| Secondary recovery | Phase 10 (`4bbc68e9…`, app `4e1d0140`, firmware 928a40b9) | yes: rebuilt byte-identical from overlay `928a40b9` |
| Stock | `app_from_dump.bin` | the owner's backup |

## Preparation (offline, on the owner's PC)

`tools/dm32-capplus-prep.py` takes the same files as the Phase 10.9 kit (`C:\dm32\fw`: the installed Phase 10.3 and
Phase 10 images, their expected program flash, `app_from_dump.bin`; the verified backup) and the pilot's image. It runs
every check and rehearsal of `tools/dm32-sysmgr-p103-prep.py` on upstream's real `stubtool.Radio` and `FakeRadio`
(rehearsals a..n: update, interruptions, refusals, rollback, return to stock, recovery) and only then writes
`rfoundry_dm32_rx-only-capplus_codec.bin`, `expected_capplus_progmem.bin` and `PREP-CAPPLUS.txt`, outside any Git tree.

```
py tools\dm32-capplus-prep.py --upstream C:\dm32\RadioFoundry --progmem C:\dm32\backup\read1\progmem.bin ^
   --fw C:\dm32\fw --image C:\dm32\fw\rfoundry_dm32_rx-only-capplus.bin --out C:\dm32\fw
```

## What is missing before PENDING can become VERIFIED

| Item | Why it cannot be checked here |
|---|---|
| `rfoundry_dm32_rx-only-sysmgr-p103_codec.bin` = `0a261aa4…` and `expected_p103_progmem.bin` = `60aa73a6…` | they hold the owner's codec; never in Git |
| `rfoundry_dm32_rx-only-sysmgr-p10_codec.bin` = `4bbc68e9…`, `expected_p10_progmem.bin` | the same |
| the verified backup `progmem.bin` and `app_from_dump.bin` | the same |
| that the radio still runs Phase 10.3 (firmware 31278dd3) | owner-reported (research/29n); read with `rfoundry_debug.py version` before anything |
| `dm32-capplus-prep.py` ending in `RESULT: Capacity Plus pilot update ready` on those files | needs them |

After that, physical installation still needs a reviewed Windows write path for this image (none is written), this
manifest changed to VERIFIED and APPROVED in Git, and the owner's separate written flash approval.

## Tests

`tests/tools/test_capplus_prep.py` (`make test-tools`): the 111-sector window, checks and rehearsals a..n with the
protected sectors (bootloader, `0x7B000..0x100000`) compared after the update and the rollback, the refusals (wrong
image, baseline, program flash, secondary, a widened window, a wrong sector count, a radio not at Phase 10.3, an image
over the window), the command line, and the Git manifest against the patch, the built image and the Phase 10.3 kit.
The codec, backup and data flash there are synthetic; the applications are the real ones when `build/` holds them.
