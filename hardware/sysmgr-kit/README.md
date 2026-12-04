<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# System Manager upgrade kit (RX-only + NRF-049 codec)

**This kit writes the radio's program flash.** It upgrades a DM-32UV that runs the installed codec image
(`rfoundry_dm32_rx-only-lab_codec.bin`, SHA-256 `658c180f…77b1`, the stable baseline of
[`../install-kit/BASELINE.md`](../install-kit/BASELINE.md)) to the RX-only System Manager image with the **same**
codec, and rolls it back. Design and rehearsals: [`research/28`](../../research/28_PHASE9_INTEGRATED_SYSMGR_CODEC.md).
Hebrew step-by-step guide: [`INSTALL_GUIDE_HE.md`](INSTALL_GUIDE_HE.md).

Status: **NEVER RUN ON A RADIO.** Every step was rehearsed offline only, on upstream's emulated radio with the real
images and a synthetic codec. External RF verification stays **NOT RUN** and is still a precondition (the approval
below names it).

Phase 10: the radio now runs this kit's result, `af98e843` (owner-reported). The next step, from `af98e843` to the
Phase 10 application, is described in `SYSMGR_UPDATE_MANIFEST.txt` and
[`docs/sysmgr-update-plan.md`](../../docs/sysmgr-update-plan.md). Its offline preparation is
`tools/dm32-sysmgr-update-prep.py`. Its Windows scripts are in [`../sysmgr-update-kit`](../sysmgr-update-kit/README.md)
(Phase 10.1; never run on a radio).

## What changes on the radio

| Area | Upgrade | Rollback |
|---|---|---|
| Bootloader 0x0000..0xBFFF | never written (stubtool `check_write_range`) | never written |
| Application 0xC000..0x79000 | rewritten where it differs (109 sectors) | rewritten back (109 sectors) |
| 0x79000..0xE8000 | 0xFF in both images: skipped | skipped |
| Codec slot 0xE8000..0x100000 | byte-identical: skipped; `--keep-from 0xE8000` refuses any write there | the same |
| Data flash (calibration 0xB3000, settings, channels) | never written | never written |

The merged image is the System Manager application image + 0xFF + the codec slot that the radio already holds,
byte for byte (`dm32-sysmgr-prep.py` checks this against the installed codec image, so no stock bytes are compared in
the repository). A radio without that slot (lab image without codec, RX-only recovery, stock) is refused before the
first sector write.

## Files

| File | Where it comes from | In Git? |
|---|---|---|
| `SYSMGR_MANIFEST.txt` | this folder | yes: the only accepted image SHA-256 |
| `rfoundry_dm32_rx-only-sysmgr.bin` | `tools/make-sysmgr-package.sh` zip, or your own `make fw-variants-repro` | no (built, reproducible) |
| `rfoundry_dm32_rx-only-sysmgr_codec.bin` | `New-Dm32SysmgrCodecImage.ps1` on your PC | **never** (holds the stock codec) |
| `rfoundry_dm32_rx-only-lab_codec.bin` | already in `C:\dm32\fw` (the codec install) | **never** |
| `expected_sysmgr_progmem.bin`, `PREP-SYSMGR.txt` | `Test-Dm32SysmgrReady.ps1` | never (holds the bootloader and codec) |
| `C:\dm32\logs\FLASH-APPROVAL-SYSMGR.txt` | written by the owner | never |

## Scripts

| Script | Writes the radio? | What |
|---|---|---|
| `Dm32Sysmgr.ps1` | builds the two write commands | the guard; dot-sources `..\install-kit\Dm32Install.ps1` |
| `New-Dm32SysmgrCodecImage.ps1` | no | merges the codec from `C:\dm32\stock\DM32_NRF_049_20251017.bin` (SHA checked), twice, compares, `dm32-codec-check.py` |
| `Test-Dm32SysmgrReady.ps1` | no | tool check, codec prep present, SHA checks, `dm32-sysmgr-prep.py` (rehearsals), approval |
| `Install-Dm32SysmgrImage.ps1` | **yes** | the upgrade; typed `WRITE <sha8>` |
| `Restore-Dm32CodecBaseline.ps1` | **yes** | the rollback to the installed codec image; typed `ROLLBACK <sha8>` |
| `Test-Dm32SysmgrProgmem.ps1` | no | CRC compare of the whole program flash: `-Against sysmgr` or `-Against codec` |

The way back to stock stays `..\install-kit\Restore-Dm32Stock.ps1` (rehearsed from the upgraded state too).
The codec kit's `Restore-Dm32RxOnly.ps1` (`--keep-below 0x77000`) is refused from the upgraded state: roll back first.

## Order

1. On the PC: `tools\make-sysmgr-package.sh` zip (or your build) unpacked; copy `rfoundry_dm32_rx-only-sysmgr.bin`
   to `C:\dm32\fw`. Its SHA-256 must be `image-sha256` of `SYSMGR_MANIFEST.txt`.
2. `.\New-Dm32SysmgrCodecImage.ps1`: prints the merged image's SHA-256.
3. `.\Test-Dm32SysmgrReady.ps1`: everything but the approval should PASS.
4. Write the approval file (below), then `.\Test-Dm32SysmgrReady.ps1` again: READY.
5. Before the upgrade, radio OFF: `.\Test-Dm32SysmgrProgmem.ps1 -Port COMx -Against codec` must PASS (the radio holds
   exactly the baseline).
6. `.\Install-Dm32SysmgrImage.ps1 -Port COMx`, then radio OFF, `.\Test-Dm32SysmgrProgmem.ps1 -Port COMx -Against sysmgr`.
7. Post-install tests: `..\windows-kit\Test-Dm32CodecRuntime.ps1 -Expect codec`, `Record-Dm32RfTest.ps1`, FM, DMR
   with AMBE+2 audio, the System Manager screens (`docs/sysmgr-screens/`).
8. Any doubt: `.\Restore-Dm32CodecBaseline.ps1 -Port COMx`, then `-Against codec`.

## Approval file

`C:\dm32\logs\FLASH-APPROVAL-SYSMGR.txt`, written by the owner, never in Git. Every line is required; the date may be
at most 14 days old; `go-no-go` must read exactly `all gates GO`. An approval for the lab or the codec install never
covers this upgrade.

```
image-sha256: <the merged image's SHA-256, as New-Dm32SysmgrCodecImage.ps1 and PREP-SYSMGR.txt print it>
rollback-image-sha256: 658c180f9d202866fa79b770952d4b52bcbe8c7f783f5b7d6589fb5dd43377b1
codec-source: aff6b4dc09dcce45847173defba26e94157cc628af86826e21e5af227bdc52dd
rf-before: C:\dm32\logs\<Record-Dm32RfTest.ps1 log of the INSTALLED codec image, all attempts PASS>
runtime-before: C:\dm32\logs\<Test-Dm32CodecRuntime.ps1 -Expect codec log, PASS>
approved-by: <name of the radio's owner>
date: 2026-12-10
site: <the authorised lab site>
rf-monitor: <instrument and the frequencies it watches>
go-no-go: all gates GO
```

`rf-before` requires the external RF measurement that is still **NOT RUN**: until it exists and passes, the upgrade is
refused. This kit does not relax that precondition.

## Stop rules

The same three outcomes as the install kit ([`../install-kit/README.md`](../install-kit/README.md#stop-rules)):

| Line | Meaning | Do |
|---|---|---|
| `Written and verified by CRC` | done | radio off, `Test-Dm32SysmgrProgmem.ps1` |
| `[STOPPED BEFORE WRITING]` (exit 2) | refused before the first sector write, e.g. `--keep-from 0xE8000: the write would change … sector(s) at or above it`: the program flash is as it was | power-cycle; read the refusal; do not retry with other flags |
| `[WRITE INTERRUPTED]` (exit 3) | application sectors partly written; the codec slot was not touched | radio OFF; run the same script again (it resumes), or `Restore-Dm32CodecBaseline.ps1`; both were rehearsed from a mixed application area |
