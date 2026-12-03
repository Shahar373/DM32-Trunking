# Go / No-Go before the first flash of the lab RX-only image

**Nothing in this phase flashes or touches the radio.** This list is what must be true before a later, separately
approved step writes the lab image (`rx-only-lab`, research/09) to the DM-32UV. A single **No-Go** stops the flash.
Every gate needs evidence that is recorded in the private lab log (not in Git): a file, a SHA-256, or a screenshot.

Radio: Baofeng DM-32UV, stock firmware DM32.NRF.01.049, RF revision UNKNOWN (hardware/DEVICE_PROFILE.md).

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
| G1.2 | Stock build identified from the dump | `verify-dm32-backup.py` names **DM32.NRF.01.049** | any other build: stop, the restore and codec facts below do not apply |
| G1.3 | Calibration | a page with ID 2 and header `00 40 00 47 FF FF FF FF` in 0x1000..0xC8FFF; `cal_page.bin` saved; its SHA-256 logged | no page, or two |
| G1.4 | Copies | the backup folder, `SHA256SUMS.txt` and logs on three copies, two kinds of media, one off-site; each copy's SHA-256 re-checked | fewer copies |
| G1.5 | The radio still starts its own firmware after the reads | stock boot screen, receives as before | anything else: stop, use the recovery paths |

## G2 — Restore path ready (Test-Dm32RestorePlan.ps1; DATA_FLASH_RESTORE_LIMITS.md)

| # | Gate | Go when | No-Go |
|---|---|---|---|
| G2.1 | Stock file | `DM32_NRF_049_20251017.bin` from Baofeng's official site, SHA-256 `aff6b4dc…52dd` | any other file; **never** the generic `DM32.01.01.049.bin` |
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

## G4 — The first power-on plan (LAB_RX_ONLY_TEST_GUIDE.md)

| # | Gate | Go when |
|---|---|---|
| G4.1 | Stop criteria written down | any of: no boot, `cal none` in `diag`, a reset loop, any sign of transmission on the spectrum analyser or test set |
| G4.2 | An RF monitor during the test | a spectrum analyser, SDR or service monitor on the radio's TX frequencies, to show that nothing is sent |
| G4.3 | The return to stock rehearsed on paper | each step of Test-Dm32RestorePlan's plan, who does it, and how long it takes |

## Known open items that do not block a Go but must be in the log

- RF section A/B is unknown until RadioFoundry runs (`diag` shows `rf A|B|-`); `-` means no lock, and the image then
  refuses transmit anyway.
- The boot-ROM backup route is marked `tested = true` in upstream's `board.toml`, while two upstream notes say the
  power-on load of the universal stub "has not yet run". Our reads use it. G1.1 (two equal reads) is what shows it worked.
- The lab image is built with `CONFIG_STUB_ENTRY=n`. A backup can no longer be taken from the running firmware, only
  through the boot ROM at power-on, which works whatever the firmware is.
