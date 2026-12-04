<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10 update plan: Windows upgrade and rollback (prepared, not run)

This plan moves a DM-32UV from the **installed** Phase 9 image to the Phase 10 System Manager image, and back.
Nothing in it was run on a radio. Phase 10 did no flashing and no device operation. Design and results:
[`research/29`](../research/29_PHASE10_SYSTEM_MANAGER_TABLES.md).

## States

| State | Image | SHA-256 | Where |
|---|---|---|---|
| Installed now (rollback target) | Phase 9 System Manager + NRF-049 codec | `af98e843…6b9e` | the owner's `C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin`, never in Git |
| Phase 9 application in it | `rx-only-sysmgr` | `bbcce04a…6a54` | `SYSMGR_MANIFEST.txt` |
| Phase 10 application | `rx-only-sysmgr` + patch 0004 | `d88f8bd5…e020` | `SYSMGR_UPDATE_MANIFEST.txt` |
| Phase 10 update image | Phase 10 application + 0xFF + the **installed** codec slot | derived on the owner's PC | `C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin`, never in Git |
| Older fallback | lab RX-only + NRF-049 codec | `658c180f…77b1` | `CODEC_MANIFEST.txt`, `BASELINE.md` |
| Stock | `app_from_dump.bin` | the owner's backup | `..\install-kit\Restore-Dm32Stock.ps1` |

## What the update writes

| Area | Update | Rollback to `af98e843` |
|---|---|---|
| Bootloader 0x0000..0xBFFF | never written | never written |
| Application 0xC000..0x7A000 | rewritten where it differs (up to 110 sectors) | rewritten back |
| 0x7A000..0xE8000 | 0xFF in both: skipped | skipped |
| Codec slot 0xE8000..0x100000 | byte-identical: skipped; `--keep-from 0xE8000` refuses any write there | the same |
| Data flash (calibration 0xB3000, settings, codeplug, profiles) | never written | never written |

The Phase 10 application is 6,884 bytes larger than Phase 9's and ends at 0x79B88, one sector past Phase 9's
0x79000. It is still 451,704 bytes (110 sectors) below the codec slot. `tools/make-sysmgr-package.sh --update` checks
that the codec windows the firmware links are the same as the lab image's.

## Profiles across the update

Phase 9 profiles stay readable: the system record and channel entries keep their layout. Phase 10 adds site
entries and reads, in the record, markers that Phase 9 never writes (unknown model 0xFF, net 0xFFFF, category 0, cc
0xFF). After a rollback to Phase 9, a profile saved by Phase 10:

| Saved by Phase 10 | Phase 9 reads it as |
|---|---|
| Ready, no sites | the same profile |
| Draft (control channels stored as candidates) | not usable: no control channel; it never starts |
| With sites | site entries ignored; channels of a disabled site are read as system-wide channels |
| With unknown identity fields | only drafts have them, and a draft has no control channel: it never starts |

Before a rollback, delete or re-save profiles that use sites with a disabled site. Nothing in the rollback writes the
data flash. `tools/dm32-t3-profile.py readback` reads exported records offline.

## Steps (when the owner approves a flash, in a later phase)

Every step before the write is offline or read-only.

1. **Get the image.** Run `make fw-variants-repro` and then `tools/make-sysmgr-package.sh --update`, or take the
   `dm32-rx-only-sysmgr-p10-d88f8bd5.zip`. Copy `rfoundry_dm32_rx-only-sysmgr-p10.bin` to `C:\dm32\fw`. Its SHA-256
   must equal `image-sha256` in `SYSMGR_UPDATE_MANIFEST.txt` (the Git copy).
2. **Check the radio now (reads only).** Run `.\Test-Dm32SysmgrProgmem.ps1 -Port COMx -Against sysmgr`. It must say
   identical: the radio holds `af98e843`.
3. **Prepare offline:**

   ```
   py tools\dm32-sysmgr-update-prep.py --upstream C:\dm32\RadioFoundry --progmem C:\dm32\backup\read1\progmem.bin --fw C:\dm32\fw --image C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10.bin --out C:\dm32\fw
   ```

   It checks the inputs:
   - the installed image is the Phase 9 application plus the owner's codec slot (code and table SHA-256 from
     `CODEC_MANIFEST.txt`);
   - `expected_sysmgr_progmem.bin` is the radio now;
   - the layout.

   It derives the update image, runs `dm32-codec-check` on it, and rehearses on upstream's emulated radio:
   - a: the update;
   - b: the update interrupted, then run again;
   - c: the update interrupted, then rolled back;
   - d: refusals over a radio without the slot, and over stock;
   - e: the rollback;
   - f: the rollback interrupted, then run again;
   - g: return to stock;
   - h: the older fallback 658c180f;
   - i: update, rollback, update.

   It writes `rfoundry_dm32_rx-only-sysmgr-p10_codec.bin`, `expected_p10_progmem.bin` and `PREP-SYSMGR-P10.txt`.
   Nothing is written if any check fails.
4. **Before the write**, the same gates as Phase 9 apply:
   - an all-PASS external RF measurement (`Record-Dm32RfTest.ps1`);
   - `Test-Dm32CodecRuntime.ps1 -Expect codec` on the installed image;
   - battery charged;
   - the authorised site, with the RF monitor running.

   A **separate written approval** must name:
   - the update image's SHA-256 (from `PREP-SYSMGR-P10.txt`);
   - the rollback image `af98e843…`;
   - the RF and runtime logs.
5. **Update.** `dm32-stubtool.py --upstream C:\dm32\RadioFoundry COMx --board dm32 --slow-cable --baud off --write-app
   C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin --keep-from 0xE8000`, run through a kit script with the
   typed `WRITE <sha8>` confirmation.
6. **Verify (reads only).** The program flash must match `expected_p10_progmem.bin` (CRC per sector), then power
   on. Then:
   - `Test-Dm32CodecRuntime.ps1 -Expect codec`;
   - conventional DMR and FM reception;
   - the System Manager screens (Trunked systems, Edit, Channels, Sites, Monitor);
   - firmware TX counters 0;
   - the RF measurement again.
7. **Rollback** (any failure, or the owner's choice). The same command with `--write-app
   C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin` (`af98e843`) and `--keep-from 0xE8000`. Then step 2 must say
   identical. Older fallbacks:
   - `Restore-Dm32CodecBaseline.ps1` (to `658c180f`, rehearsal h);
   - `..\install-kit\Restore-Dm32Stock.ps1` (stock, rehearsal g).

## Stop rules

| Event | Do |
|---|---|
| A step 1-3 check fails | Stop. Nothing was written. Report the failing line. |
| The tool refuses before the first sector (`keep-from`) | The radio does not hold the expected codec slot. Do not retry. Run step 2 and compare. |
| Interrupted mid-write | Radio OFF. Do not power on normally. Run the same update again, or the rollback; both complete from a mixed application area (rehearsals b, c, f). |
| Step 6 fails | Roll back (step 7), then step 2. |

## What is not done

| Item | Status |
|---|---|
| Offline preparation and rehearsals (`dm32-sysmgr-update-prep.py`) | IMPLEMENTED; tested on synthetic codec, backup and stand-in images (`tests/tools/test_sysmgr_update_prep.py`) |
| Package and layout check (`make-sysmgr-package.sh --update`) | IMPLEMENTED; run on the Phase 10 build |
| Windows scripts for steps 5 and 7 (`Install-Dm32SysmgrUpdate.ps1`, `Restore-Dm32SysmgrInstalled.ps1`) | NOT_IMPLEMENTED: they write the radio. They will be written with the guard of `Dm32Sysmgr.ps1` and reviewed when the owner schedules the flash. Until then, nothing in Git can perform this update. |
| Program flash verify against `expected_p10_progmem.bin` | NOT_IMPLEMENTED in the kit (`Test-Dm32SysmgrProgmem.ps1` knows only `sysmgr` and `codec`); `dm32-stubtool.py --verify-progmem FILE` reads only and works today |
| Run on a radio | NOT RUN |
