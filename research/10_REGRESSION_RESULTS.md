# 10 — Regression results: DMR minimal, resources, true RX only

Run on 2026-12-03 in this project's Linux container (x86_64, host GCC for the tests, csky-elf GCC 14.2.0 for the
firmware), at upstream RadioFoundry `a8941a69` (pin checked clean before and after each tool). Nothing was flashed,
and no radio was attached. A row says PASS only if it was run in this phase and its exit status was 0. Raw logs are
under `build/` (ignored by Git).

## 1. Summary

| # | Run | Command | Result |
|---|---|---|---|
| 1 | Upstream's whole host suite | `make test-all` | **PASS**: exit 0, 141 s, 233 test binary runs (`build/phase4/test-all.log`) |
| 2 | DMR Tier III host tests | `make test` | **PASS** (table 3). `t3ReplayTest` skips itself without recordings; it runs in row 6 |
| 3 | DMR Tier II regression, one test at a time | `make test-tier2` | **PASS** 24/24 (table 2) |
| 4 | Lab RX-only transmit attempts | `make test-rxonly` | **PASS**: 4 builds × 12 attempts. Lab: 24/24 no TX. Control: 23/24 keyed, 1 refused by `TX=0` itself, as expected (doc 09 §5) |
| 5 | Upstream's whole host suite on the patched overlay (switch at 0) | part of `make test-rxonly` | **PASS** (`build/rxonly/upstream-suite.log`) |
| 6 | Synthetic Tier III site through upstream's replay test | `make sim` (seeds 1-5) | **PASS** 17/17 checks each (doc 11 §3) |
| 7 | Firmware: full, minimal, lab | `make fw-variants-repro` | **PASS**: all build, 0 warnings (table 4) |
| 8 | Reproducibility: each variant rebuilt from a fresh copy at another path | same | **`.bin` and stripped ELF identical** in all three. Full ELF and map differ (absolute paths in debug info, as in doc 02) |
| 9 | Static stack analysis | `make stack-check` per variant | **PASS**: every task and the IRQ/start-up stacks "ok" in all three (doc 08 §4) |
| 10 | No keying code in the lab image | `tools/check-no-rf.sh` | **PASS** on the lab ELF; **FAIL** on the minimal ELF (the negative control) |
| 11 | Tier III matrix against the ETSI text | manual, doc 04 §6 | done: TS 102 361-4 V1.12.1; one clause number wrong (de-registration 6.4.6), the rest partial or better-fitting references; opcodes match |
| 12 | Pin and repository hygiene | `make check` | **PASS** (run before the commit) |

## 2. DMR Tier II regression set (`tools/tier2-regression.sh`)

Built from the unmodified submodule and run one by one. Exit status and the test's own last line:

| Test | Covers | Result |
|---|---|---|
| dmrFecTest | BPTC, Golay, Hamming, QR, RS, CRCs | PASS (0 failures) |
| dmrSoftBptcTest | soft-decision BPTC | PASS |
| dmrSoftCombTest | soft combining of repeats | PASS |
| fecTest | the shared FEC library | PASS (2,094,295 checks) |
| dmrDataTest | data headers, blocks, CSBK framing | PASS (0 failures) |
| dmrDataServiceTest | SMS, radio check, call alert, ARS, retries | PASS (0 failures) |
| dmrPrivacyTest | basic/enhanced privacy | PASS |
| dmrAesTest | AES privacy | PASS |
| dmrCallTest | voice call LC, embedded LC, superframes | PASS (8,134 checks) |
| dmrRxChainTest | receive chain, sync to bursts | PASS |
| dmrDataChainTest | data through the receive chain | PASS |
| lrrpTest | LRRP | PASS (44 checks) |
| ambeFecTest | AMBE frame FEC (no codec) | PASS (9,432 checks) |
| ambeVoiceTest | the voice path around the codec | PASS (146 checks) |
| radioCoreTest | the radio state machine, DMR and Tier III paths | PASS (7,142 checks) |
| roamTest | roaming | PASS (216 checks) |
| debuglinkDmrDataTest | DMR data over the debug link | PASS (35 checks) |
| hrc7000DmrTest | HR_C7000 DMR driver | PASS |
| hrc7000AirTest | HR_C7000 air interface | PASS (13,415 checks) |
| hrc7000RxChainTest | HR_C7000 receive chain | PASS |
| hrc7000RfburstTest | per-burst RF keying driver | PASS |
| hrc7000CodecSlotTest | codec slot interface | PASS |
| hrc7000PcmTest | PCM path | PASS (61 checks) |
| fd6818Test | FD6818 RF chip driver | PASS |

## 3. DMR Tier III (`tools/upstream-host-tests.sh t3`)

| Test | Result |
|---|---|
| t3PduTest | 1,253 checks, 0 failures |
| t3AccessTest | 8,678 checks, 0 failures |
| t3SiteTest | 11 checks, 0 failures |
| t3MsTest | 34,398 checks, 0 failures |
| t3CodeplugTest | all passed |
| t3ViewTest | 0 failures |
| t3ReplayTest | skipped in `make test` (no recordings); 17/17 on synthetic sites in `make sim` |

## 4. Firmware builds (`build/fw-variants/`)

| | full | minimal | rx-only-lab |
|---|---|---|---|
| tree | upstream `a8941a69` | upstream `a8941a69` | overlay `4aee72f3` (pin + `firmware/patches/rx-only`) |
| version stamp | `a8941a69 1796238474 fork Shahar373/DM32-Trunking` | same | `4aee72f3 1796316834 fork Shahar373/DM32-Trunking` |
| `.bin` bytes | 779,960 | 459,036 | 435,768 |
| `.bin` SHA-256 | `8e43ead2aff35a1dca0350b5c0971704079c3c9d28c8b7c084f4aeba77d85d85` | `d684363caca7251db6cd601eb285700353d4fbbe8c51ccea2baf073610af0700` | `d66e63a6e986a276be690c563fe36a6a960fb95d634a0bc7d090fa87fb3c868f` |
| stripped ELF SHA-256 | `ace94f5377da5f1c9eb7acf7c5eb2a13afe4cf5e9bcad50e10212bd242b32ca5` | `d8f53a5cb739675ea62e54bb30a39bbee7b67a508f6ab6f8224a28ab5d9b4b38` | `2d00fd2e66625abf7c786a65c2120c8daad614c9c4b2d74011bd6fd7348e15fe` |
| FLASH / RAM | 86.55 % / 92.87 % | 50.94 % / 71.27 % | 48.36 % / 70.90 % |
| warnings | 0 | 0 | 0 |
| rebuild elsewhere | `.bin`, stripped ELF identical | identical | identical |

Toolchain: `csky-elf-gcc` 14.2.0, binary SHA-256 `bc2d15a1…5892`. The rx-only patch queue's SHA-256 is
`ec767f0d…a56f`. The full image's hash is the same as in doc 02, so this phase changed nothing in the upstream build.

## 5. What was not run, and why

| Item | Why |
|---|---|
| Anything on a radio: boot, receive, heap and stack high-water marks, CPU load | no device access in this phase (owner's rule) |
| RF measurement of the lab image | needs a lab and written go-ahead (doc 09 §7) |
| CI firmware job | workflow dispatch was refused (HTTP 403) in phase 2. The job now also builds the variants and runs the RX-only tests, but it has not run |
| ~~CI host job with `test-tier2` and `sim`~~ | ran on GitHub after the push (commit `252089c`): `make env check test`, `test-tier2` and `sim` all pass ([run](https://github.com/Shahar373/DM32-Trunking/actions/runs/47160937598)) |
| Windows / WSL2 / Docker image | not available in this container |
| Replay of real Tier III recordings | none authorised yet |

## 6. Tier III Validation & Hardware Readiness phase (second run, 2026-12-03)

The whole set run again after the phase's changes (`simulation/`, `tests/simcore`, the Windows kit; upstream and the
overlay patch unchanged), same container, same pin `a8941a69`, pin clean before and after. Nothing flashed, no radio.

| # | Run | Command | Result |
|---|---|---|---|
| 1 | Pin and repository hygiene (with the new lab-kit read-only check) | `make check` | **PASS** |
| 2 | DMR Tier III host tests | `make test` | **PASS** (t3MsTest 34,398 checks, t3SiteTest 11, …; 0 failures) |
| 3 | DMR Tier II regression | `make test-tier2` | **PASS** 24/24 |
| 4 | Lab RX-only transmit attempts, 4 builds | `make test-rxonly` | **PASS** (lab: no TX in any of 12 scenarios; control keys as before); upstream suite on the overlay PASS |
| 5 | Receive path through the radio core, lab + default builds, 6 sites | `make test-simcore` | **PASS** 12/12 runs, 0 false follows, 0 TX (doc 12 §4) |
| 6 | ETSI vectors, upstream replay, scenario suite | `make sim` | **PASS**: 539 vectors 0 disagreements; replay 17/17; 13/13 scenarios (doc 12 §2-3) |
| 7 | 24 h soak, ASan + UBSan | `make sim-soak` | **PASS**: 9,885/9,885, 0 false, 0 sends, no sanitizer finding |
| 8 | Firmware full / minimal / lab, rebuilt from a fresh copy | `make fw-variants-repro` | **PASS**: `.bin` identical to the previous phase and between the two builds (full `8e43ead2…`, minimal `d684363c…`, lab `d66e63a6…`); stripped ELF identical; full ELF and map differ by debug-info paths only, as before |
| 9 | No keying code in the lab image (both builds) | `tools/check-no-rf.sh` via row 8 | **PASS** |
| 10 | Upstream's whole host suite | `make test-all` | **PASS**: exit 0, 233 test binary runs |
| 11 | Windows lab kit (PowerShell) | — | **NOT RUN**: no PowerShell in the container. Static check only (row 1: no write in any script); first run on the lab PC |

## 7. Hardware, reported by the owner (lab PC, 2026-12-03)

These are the owner's results, not runs in the project container. The logs and every file stay on the lab PC.

| Item | Result | Status |
|---|---|---|
| Python, pyserial | 3.14 x64, 3.5 | VERIFIED (owner) |
| Upstream on the lab PC | at `a8941a69`; both self-tests passed | VERIFIED (owner) |
| Cable | CH340, 1A86:7523, COM4 | VERIFIED (owner) |
| Bootloader | `BFUV32-V2` | VERIFIED (owner) |
| Boot ROM route, stub | stub v7 loaded and answered; stable at 300000 baud | VERIFIED (owner) |
| Program flash JEDEC | `C84014` (GD, 8 Mbit) | VERIFIED (owner) |
| Data flash JEDEC | `852018` (Puya, 128 Mbit). Upstream's notes say Puya radios fail flash init, its driver accepts the ID: first-boot criterion (DEVICE_PROFILE 2.5) | VERIFIED (ID); conflict UNKNOWN |
| Backups | two full reads of both flashes, 0 retries, identical SHA-256 | VERIFIED (owner) |
| Offline verification (codec window, calibration page, SHA256SUMS) | not yet run on the real files | NOT RUN |
| Copies, stock file, restore dry run | not yet | NOT RUN |
| Flash | none | — |

In the container, the verifier the kit uses now has its own tests: `make test-tools`, 13 tests on synthetic files
(codec window required, NRFB-050 and unknown builds fail, zero or two calibration pages fail and extract nothing, an
existing `cal_page.bin` is compared and not overwritten, `cal_page.bin` is listed in the sums, outputs inside a Git
tree are refused). **PASS** 13/13.
