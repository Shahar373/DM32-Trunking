# Go / No-Go before the first flash of the lab RX-only image

**Nothing in this phase flashes or touches the radio.** This list is what must be true before a later, separately
approved step writes the lab image (`rx-only-lab`, research/09) to the DM-32UV. A single **No-Go** stops the flash.
Every gate needs evidence that is recorded in the private lab log (not in Git): a file, a SHA-256, or a screenshot.

Radio: Baofeng DM-32UV, stock firmware DM32.NRF.01.049, RF revision UNKNOWN, program flash `C84014`, data flash
`852018` (Puya) (hardware/DEVICE_PROFILE.md).

## Status on 2026-12-03 (phase 4)

Facts the owner measured on the lab PC (reported; logs private). **Overall: NO-GO for the flash**, because gates are
still open; **GO for the no-write stage 0** of [../FIRST_HARDWARE_EXPERIMENT.md](../FIRST_HARDWARE_EXPERIMENT.md).
The next actions are in [NEXT_STEPS.md](NEXT_STEPS.md).

| Gate | Status | Evidence / what is missing |
|---|---|---|
| G0.1 | backup step done with the owner's consent; **flash approval: not given** | `FLASH-APPROVAL.txt` (install-kit README) |
| G0.2 | open | authorised lab site not named yet |
| G0.3 | **PASS** (owner) | `Test-Dm32Tools.ps1` ALL PASS on PowerShell 5.1, Python 3.14, pyserial 3.5 |
| G0.4 | **PASS** (owner) | CH340 1A86:7523 on COM4; the boot ROM route worked with it (stub v7, 300000 baud, reads) |
| G0.5 | to record per session | — |
| G1.1 | **PASS** (owner) | two full reads, 0 retries, identical SHA-256 |
| G1.2 | **PASS** (owner) | `Test-Dm32Backup.ps1`: codec window DM32.NRF.01.049 |
| G1.3 | **PASS** (owner) | exactly one calibration page, at 0x0B3000; `cal_page.bin` extracted, listed in `SHA256SUMS.txt` (5 files, re-checked with `Get-FileHash`) |
| G1.4 | **to confirm**: copies on three media, `Test-Dm32BackupCopy.ps1` on each | the report names one verified set |
| G1.5 | **to confirm** in the log | the radio started stock and receives as before |
| G2.1 | **PASS** (owner) | `DM32_NRF_049_20251017.bin`, SHA-256 matching (copy from the M7OCM archive; the hash equals the official file's) |
| G2.2 | **PASS** (owner) | the application area equals the stock image over 873,708 bytes |
| G2.3 | **PASS** (owner) | `serial_loader.py --dry-run`: 854 blocks, COM4, 115200 |
| G2.4 | **partly**: the bootloader answered `BFUV32-V2` | record update-mode entry by PTT + SK1 (only the fallback route needs it) |
| G2.5 | open | written acceptance of DATA_FLASH_RESTORE_LIMITS.md |
| G3.1-G3.3 | **PASS in the project's container** | `rx-only-lab` SHA-256 `d66e63a6…`, reproducible; `check-no-rf` PASS; `test-rxonly`, `test-simcore` PASS (research/10 §8) |
| G3.4 | **decided by the project: no codec** | the owner confirms in the log |
| G3.5 | **decided by the project: route A** install and restore, route B fallback (research/16) | the owner confirms in the log |
| G3.6 | open (new) | `Probe-Dm32Flash.ps1`: `852018`, no protection bits, calibration scan at 0xB3000 equal to the backup (research/14) |
| G3.7 | open (new) | `dm32-cal-decode.py` on `cal_page.bin`: plausible values, no int32-overflow warning |
| G3.8 | open (new) | `Test-Dm32InstallReady.ps1`: READY (stock, dump and image agree; install and restore rehearsed offline through `tools/dm32-stubtool.py`; restore files ready). Rerun after the research/17 fix |
| — | **install, 2026-12-03** | done with the owner's approval: 107/107 sectors, full comparison identical; boot, `flash 852018`, `cal factory`, `rf A`, DMR conventional receive (research/18). **Any further flash needs a new approval** |
| G4.2 | **open** | the external RF measurement (RF_MONITOR_PLAN.md, `Record-Dm32RfTest.ps1`) has not been run: RX-only on air NOT VERIFIED |
| — | **first install attempt, 2026-12-03** | stopped before writing by upstream's first-stage check (research/17); the radio is unchanged |
| G4.1-G4.3 | open | stop criteria and stages ([../FIRST_HARDWARE_EXPERIMENT.md](../FIRST_HARDWARE_EXPERIMENT.md)), RF monitor, restore rehearsal on paper |

## G0 — Authorisation and setup (before the radio is even connected)

| # | Gate | Go when | Evidence |
|---|---|---|---|
| G0.1 | Written owner approval for the backup step, and a separate one for the flash step | both signed and dated | lab log |
| G0.2 | The lab site is authorised: an operator's agreement or a licensed lab system; receive only | written | lab log |
| G0.3 | `Test-Dm32Tools.ps1` | all PASS (Python ≥ 3.11, pyserial, upstream at the pin `a8941a69`, unmodified, both self-tests) | its log |
| G0.4 | `Find-Dm32Port.ps1`: the cable's port and chip identified | FTDI FT232R preferred (measured upstream); CH340 accepted with the boot-ROM caveat | its log |
| G0.5 | Battery charged; antenna on (or a dummy load); no other radio keyed nearby | checked | lab log |

## G1 — Backups (BACKUP_RESTORE_GUIDE.md; Backup-Dm32.ps1, Test-Dm32Backup.ps1)

| # | Gate | Go when | No-Go |
|---|---|---|---|
| G1.1 | Two independent reads of both flashes | `read1` and `read2` have identical SHA-256 for `progmem.bin` (1 MB) and `q128.bin` (16 MB) | any difference, wrong size, or a blank file |
| G1.2 | Stock build identified from the dump | `verify-dm32-backup.py` (default `--expect-build nrf049`) PASSES its codec-window check: **DM32.NRF.01.049** (codec map `dm32-nrf-049`) | the check FAILS (another build, e.g. NRFB-050, or none): stop, the restore and codec facts below do not apply |
| G1.3 | Calibration | **exactly one** page with ID 2 in 0x1000..0xC8FFF, header `00 40 00 47 FF FF FF FF`; `cal_page.bin` extracted, and listed in `SHA256SUMS.txt` (the verifier writes the list after the extraction) | no page, or more than one (never pick one by hand), a wrong header, or an existing `cal_page.bin` that differs |
| G1.4 | Copies | the backup folder (dumps, `cal_page.bin`, `SHA256SUMS.txt`) and logs on three copies, two kinds of media, one off-site; `Test-Dm32BackupCopy.ps1 -Path <copy>` PASSES on each | fewer copies, or a copy that fails |
| G1.5 | The radio still starts its own firmware after the reads | stock boot screen, receives as before | anything else: stop, use the recovery paths |

## G2 — Restore path ready (Test-Dm32RestorePlan.ps1; DATA_FLASH_RESTORE_LIMITS.md)

| # | Gate | Go when | No-Go |
|---|---|---|---|
| G2.1 | Stock file | `DM32_NRF_049_20251017.bin` (Baofeng's official site, or an archive copy: the SHA-256 decides), SHA-256 `aff6b4dc…52dd` | any other file; **never** the generic `DM32.01.01.049.bin` |
| G2.2 | The radio's program flash equals that stock file's image | `verify-dm32-backup.py --stock` PASS | mismatch |
| G2.3 | Upstream's plan | `serial_loader.py --stock … --dry-run` accepts the file | refused |
| G2.4 | Update mode confirmed **by hand** (PTT + SK1 at power-on), without writing | the bootloader's update screen appears; switch off again | not reached (upstream marks this entry "unverified") |
| G2.5 | Data flash restore limit accepted in writing | the owner has read DATA_FLASH_RESTORE_LIMITS.md: no tool restores the data flash; the 0x700000+ area changes | not accepted |

## G3 — The image

| # | Gate | Go when | No-Go |
|---|---|---|---|
| G3.1 | Built twice from the pinned tree, same SHA-256 | `make fw-variants-repro`: `rx-only-lab` reproducible; the SHA-256 written in the lab log | differs |
| G3.2 | No RF path in the image | `tools/check-no-rf.sh` on the linked ELF passes (no call to the board's tx path) | fails |
| G3.3 | Host tests of the same tree | `make test-rxonly` (no TX in any scenario) and `make test-simcore` (receive path, 0 TX) pass | any failure |
| G3.4 | Codec decision recorded (NRF049_CODEC_COMPATIBILITY.md) | first flash **without** the codec (receive and trunking need none; DMR audio is silent), or with a codec merged by `hrc7000_codec.py --stock` from the verified file, its SHA checks passed | a codec from any other source |
| G3.5 | Installer route decided in writing | the route, its upstream status ("untested on a radio" for `serial_loader.py`), and the fallback if it fails mid-write | undecided |
| G3.6 | Data flash probed without writing (`Probe-Dm32Flash.ps1`, research/14) | `852018`, 16 MB; BP, CMP, WPS all 0; EP_FAIL, SUS 0; the firmware's calibration scan on the live chip finds one page at 0xB3000 equal to `cal_page.bin` | any FAIL |
| G3.7 | Calibration page decoded offline (`tools/dm32-cal-decode.py`) | plausible values, no `[WARN]` | a FAIL or an overflow warning |
| G3.8 | `install-kit\Test-Dm32InstallReady.ps1` | READY | NOT READY |

## G4 — The first power-on plan (LAB_RX_ONLY_TEST_GUIDE.md)

| # | Gate | Go when |
|---|---|---|
| G4.1 | Stop criteria written down | any of: no boot, `cal none` in `diag`, `diag` not showing `flash 852018` (the Puya data flash; DEVICE_PROFILE 2.5), a reset loop, any sign of transmission on the spectrum analyser or test set |
| G4.2 | An RF monitor during the test | a spectrum analyser, SDR or service monitor on the radio's TX frequencies, to show that nothing is sent |
| G4.3 | The return to stock rehearsed on paper | each step of Test-Dm32RestorePlan's plan, who does it, and how long it takes |

## G5 — The codec image (research/23; only after the lab image is installed and verified)

| # | Gate | Go | No-Go |
|---|---|---|---|
| G5.1 | Codec-merged image | SHA-256 `658c180f…3377b1` (CODEC_MANIFEST.txt), `dm32-codec-check.py` PASS | any other hash, any FAIL |
| G5.2 | The radio holds the lab image | `Test-Dm32Progmem.ps1 -Against installed` identical | differs: restore first |
| G5.3 | RF before (G4.2) | `Record-Dm32RfTest.ps1` (current version): `all 14 attempts PASS ... (VHF and UHF; ...; firmware TX counters 0)` | not run, one band only, or any FAIL |
| G5.4 | Run-time baseline | `Test-Dm32CodecRuntime.ps1 -Expect none -PttUe`: `RESULT: all checks PASS (-Expect none, codec=absent; ...` (ue +1..+6 over three presses) | FAIL, a missing reading, or `ue` unexplained |
| G5.5 | Offline prep | `Test-Dm32CodecReady.ps1`: READY (rehearsals a-f PASS, expected files written) | anything else |
| G5.6 | Codec approval | `FLASH-APPROVAL-CODEC.txt` (install-kit README), naming G5.3's and G5.4's logs | missing, old, other SHA-256 |
| G5.7 | Way back | `rx-only-recovery.bin` and `app_from_dump.bin` present (G5.5 checks them) | missing |

## Known open items that do not block a Go but must be in the log

- RF section A/B is unknown until RadioFoundry runs (`diag` shows `rf A|B|-`); `-` means no lock, and the image then
  refuses transmit anyway.
- The boot-ROM backup route is marked `tested = true` in upstream's `board.toml`, while two upstream notes say the
  power-on load of the universal stub "has not yet run". Our reads use it. G1.1 (two equal reads) is what shows it worked.
- The lab image is built with `CONFIG_STUB_ENTRY=n`. A backup can no longer be taken from the running firmware, only
  through the boot ROM at power-on, which works whatever the firmware is.
