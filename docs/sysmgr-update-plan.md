<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10 update plan: Windows upgrade and rollback (kit ready, not run on a radio)

This plan moves a DM-32UV from the **installed** Phase 9 image to the Phase 10 System Manager image, and back.
Nothing in it was run on a radio. Design and results: [`research/29`](../research/29_PHASE10_SYSTEM_MANAGER_TABLES.md)
and, for the Windows kit, [`research/29a`](../research/29a_PHASE10_1_UPGRADE_KIT.md). The scripts and the exact
commands are in [`hardware/sysmgr-update-kit`](../hardware/sysmgr-update-kit/README.md) (Hebrew:
[`INSTALL_GUIDE_HE.md`](../hardware/sysmgr-update-kit/INSTALL_GUIDE_HE.md)).

## States

| State | Image | SHA-256 | Where |
|---|---|---|---|
| Installed now (rollback target) | Phase 9 System Manager + NRF-049 codec | `af98e843…6b9e` | the owner's `C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin`, never in Git |
| Phase 9 application in it | `rx-only-sysmgr` | `bbcce04a…6a54` | `SYSMGR_MANIFEST.txt` |
| Phase 10 application | `rx-only-sysmgr` + patches 0004, 0005 (firmware `928a40b9`) | `4e1d0140…0765` | `SYSMGR_UPDATE_MANIFEST.txt` |
| Phase 10 update image | Phase 10 application + 0xFF + the **installed** codec slot | derived on the owner's PC | `C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin`, never in Git |
| Older fallback | lab RX-only + NRF-049 codec | `658c180f…77b1` | `CODEC_MANIFEST.txt`, `BASELINE.md` |
| Stock | `app_from_dump.bin` | the owner's backup | `..\install-kit\Restore-Dm32Stock.ps1` |

## What the update writes

| Area | Update | Rollback to `af98e843` |
|---|---|---|
| Bootloader 0x0000..0xBFFF | never written | never written |
| Application 0xC000..0x7A000 | rewritten where it differs (110 sectors) | rewritten back |
| 0x7A000..0xE8000 | 0xFF in both; `--keep-from 0x7A000` refuses any write there | the same |
| Codec slot 0xE8000..0x100000 | byte-identical; `--keep-from 0x7A000` refuses any write there | the same |
| Data flash (calibration 0xB3000, settings, codeplug, profiles) | never written | never written |

The Phase 10 application (449,576 B) ends at 0x79C28, one sector past Phase 9's 0x79000. It is 451,544 bytes below
the codec slot. `--keep-from 0x7A000` makes the tool refuse, before the first sector, any write at or above the end
of the 110-sector window. `tools/make-sysmgr-package.sh --update` checks
that the codec windows the firmware links are the same as the lab image's.

## Profiles across the update

See [`sysmgr-profile-migration.md`](sysmgr-profile-migration.md). In short:
- patch 0005 stores a disabled site's channels as class `0x80`, which Phase 9 never loads;
- `Export-Dm32Profiles.ps1` backs the profiles up (CPKV GET only) and runs `dm32-t3-profile.py compat`;
- `Restore-Dm32SysmgrBaseline.ps1` refuses a rollback over a HAZARD (exit 2) and needs `-AcceptProfileWarnings` for
  warnings (exit 1).

## Steps (when the owner approves a flash)

Every step before the write is offline or read-only.

1. **Get the image.** Run `make fw-variants-repro` and then `tools/make-sysmgr-package.sh --update`, or take the
   `dm32-rx-only-sysmgr-p10-4e1d0140.zip`. Copy `rfoundry_dm32_rx-only-sysmgr-p10.bin` to `C:\dm32\fw`. Its SHA-256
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
   - d: refusals over a radio without the slot, over stock, and with data in the empty sectors;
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
   C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr-p10_codec.bin --keep-from 0x7A000`, run through a kit script with the
   typed `WRITE <sha8>` confirmation.
6. **Verify (reads only).** The program flash must match `expected_p10_progmem.bin` (CRC per sector), then power
   on. Then:
   - `Test-Dm32CodecRuntime.ps1 -Expect codec`;
   - conventional DMR and FM reception;
   - the System Manager screens (Trunked systems, Edit, Channels, Sites, Monitor);
   - firmware TX counters 0;
   - the RF measurement again.
7. **Rollback** (any failure, or the owner's choice). The same command with `--write-app
   C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin` (`af98e843`) and `--keep-from 0x7A000`. Then step 2 must say
   identical. Older fallbacks:
   - `Restore-Dm32CodecBaseline.ps1` (to `658c180f`, rehearsal h);
   - `..\install-kit\Restore-Dm32Stock.ps1` (stock, rehearsal g).

## Stop rules

| Event | Do |
|---|---|
| A step 1-3 check fails | Stop. Nothing was written. Report the failing line. |
| The tool refuses before the first sector (`keep-from`) | The radio does not hold the expected empty sectors and codec slot. Do not retry. Run step 2 and compare. |
| Interrupted mid-write | Radio OFF. Do not power on normally. Run the same update again, or the rollback; both complete from a mixed application area (rehearsals b, c, f). |
| Step 6 fails | Roll back (step 7), then step 2. |

## What is not done

| Item | Status |
|---|---|
| Offline preparation and rehearsals (`dm32-sysmgr-update-prep.py`) | IMPLEMENTED; tested on synthetic codec, backup and stand-in images (`tests/tools/test_sysmgr_update_prep.py`) and in Windows CI |
| Package and layout check (`make-sysmgr-package.sh --update`) | IMPLEMENTED; run on the Phase 10 build |
| Windows kit (`hardware/sysmgr-update-kit`: prep, readiness, install, progmem verify, rollback, runtime, profile export, approval helper) | IMPLEMENTED_NOT_TESTED on a radio; end to end under PowerShell 5.1 against the emulated radio in CI (`tests/windows/Invoke-SysmgrUpdateTests.ps1`) |
| Run on a radio | NOT RUN |
