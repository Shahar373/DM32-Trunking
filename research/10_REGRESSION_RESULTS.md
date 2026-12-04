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
| Offline verification (codec window, calibration page, SHA256SUMS) | done later the same day: §8.3 | VERIFIED (owner) |
| Stock file, restore dry run | done later the same day: §8.3; copies on other media still to confirm | VERIFIED (owner) / open |
| Flash | none | — |

In the container, the verifier the kit uses now has its own tests: `make test-tools`, 13 tests on synthetic files
(codec window required, NRFB-050 and unknown builds fail, zero or two calibration pages fail and extract nothing, an
existing `cal_page.bin` is compared and not overwritten, `cal_page.bin` is listed in the sums, outputs inside a Git
tree are refused). **PASS** 13/13.

## 8. Phase 4: first hardware experiment preparation (2026-12-03)

### 8.1 Regression, project container (logs `build/phase5/`, all exit 0)

| Run | Result |
|---|---|
| `make check` | **PASS** (pin clean; repository rules, now also: no write outside the install kit's guard, ASCII-only PowerShell) |
| `make test` | **PASS**: t3AccessTest 8,678, t3SiteTest 11, t3MsTest 34,398 checks, 0 failures |
| `make test-all` | **PASS**: exit 0, 101 `PASSED` lines |
| `make test-tier2` | **PASS** 24/24 |
| `make test-rxonly` | **PASS**: lab and control, 12 scenarios each, `DMR_TRUNK_TX` 1 and 0; the lab build keys in none, the control keys as expected |
| `make test-simcore` | **PASS** 12: the radio core follows 61/61, 0 false, in lab and default builds |
| `make sim` | **PASS**: every scenario of the suite, recall 1.000, 0 false |
| `make sim-soak` | **PASS**: 86,399 s, 9,885/9,885 followed, 0 false, **0 sends** |
| `make fw-variants-repro` | **PASS**: all three `.bin` identical across two builds; `rx-only-lab` `d66e63a6…` |
| `tools/check-no-rf.sh` (lab ELF) | **PASS** (part of fw-variants) |
| `make test-tools` | **PASS** 50 tests (backup verifier 13, flash probe 16, calibration decoder against upstream's C on 300 pages, install prep) |
| `tools/make-install-package.sh` | **PASS**: image equals `hardware/install-kit/MANIFEST.txt`; the zip is identical when built twice |

TX prevention, re-checked: statically (`check-no-rf.sh`: no FM or DMR keying path in the linked lab image), by
simulation (`test-rxonly`: 12 transmit attempts, 0 keyed; `sim-soak`: 0 sends in 24 simulated hours), and by the
manifest's switches (`CONFIG_DMR_TRUNK_TX=n`, no tones, no DTMF, no stub entry). On air: **NOT RUN**.

### 8.2 Upstream bug found offline: int32 overflow in calibration interpolation

`drivers/cal/baofeng/baofeng_cal.c` `interp()` multiplies `(hi - lo) * (int32_t)rem` in 32 bits. With the band steps
of the factory page it overflows when two neighbouring PA points differ by more than 76 counts on UHF (step
1,750,000 Hz) or 141 on VHF (950,000 Hz): undefined behaviour and, in practice, a wrong TX drive value. It touches
only transmit power, which the lab image never uses. `tools/dm32-cal-decode.py` emulates the wrap, prints a `[WARN]`
for every overflow, and is checked bit for bit against upstream's unmodified C (`tests/tools/cal_ref.c`, 150 plausible
and 150 random pages). Not reported upstream from here (the upstream submodule is not modified).

### 8.3 Owner-reported results on the lab PC (after commit 08a6e05)

Reported by the owner; not runs in the project container; logs private. Status VERIFIED (owner).

| Item | Result |
|---|---|
| PowerShell compatibility fixes | verified on Windows PowerShell 5.1 |
| `Test-Dm32Tools.ps1`, `Test-Dm32Backup.ps1`, `Test-Dm32RestorePlan.ps1` | ALL PASS |
| Codec window | DM32.NRF.01.049 |
| Calibration | one page, at data flash 0x0B3000; `cal_page.bin` extracted and verified |
| `SHA256SUMS.txt` | 5 files, re-checked with `Get-FileHash` |
| Stock file | `DM32_NRF_049_20251017.bin`, SHA-256 matching; equal to the application area over 873,708 B |
| `serial_loader.py --dry-run` | PASS, COM4, 115200, 854 blocks |

### 8.4 Not run

Everything on the radio after the backups: the flash probe, the install, the first boot, every stage of
`hardware/FIRST_HARDWARE_EXPERIMENT.md`. The PowerShell scripts of both kits (no PowerShell in the container).

## 9. After the first install refusal (2026-12-03, research/17)

The first physical install attempt stopped before writing (upstream's first-stage check, research/17). After the
board-aware fix (`tools/dm32-stubtool.py`, rehearsal in `dm32-install-prep.py`), full regression in the project
container, logs `build/phase6/`, all exit 0:

| Run | Result |
|---|---|
| `make check` | **PASS** |
| `make test-tools` | **PASS** 69 tests (16 new for the front end, 3 new rehearsal tests) |
| `make test` | **PASS**, t3MsTest 34,398 checks, 0 failures |
| `make test-tier2` | **PASS** 24/24 |
| `make test-rxonly` | **PASS** (lab: no transmit in any scenario) |
| `make test-simcore` | **PASS** |
| `make sim` | **PASS** |
| `make sim-soak` | **PASS**: 9,885/9,885 followed, 0 false, 0 sends |
| `make test-all` | **PASS**, 101 `PASSED` lines |
| `make fw-variants-repro` | **PASS**: `rx-only-lab` `d66e63a6…` identical across two builds (the image is unchanged by this fix) |
| `tools/make-install-package.sh --check` | **PASS**: the image equals `MANIFEST.txt` |

On the radio: the board-aware write is **NOT RUN**.

(The board-aware write later passed on the radio: research/17 §8, research/18.)

## Phase 5 (2026-12-03): after the Tier III lab, watch and codec-check tools

Run in this container at commit `37babf5` plus this note; upstream pin `a8941a69`, clean.

| Check | Command | Result |
|---|---|---|
| Pin and repository hygiene (incl. the new rule: no state-changing debug command in the read-only kit) | `make check` | **PASS** |
| Offline tools, 86 tests (new: `test_t3_lab.py` 12, `test_codec_check.py` 5) | `make test-tools` | **PASS** |
| Upstream Tier III host tests | `make test` | **PASS**: t3MsTest 34,398 checks, 0 failures |
| DMR Tier II set | `make test-tier2` | **PASS**: 24 tests, 0 failed |
| RX-only lab/control builds | `make test-rxonly` | **PASS** |
| Tier III receive path through the radio core | `make test-simcore` | **PASS** |
| ETSI vectors, replay, scenario suite | `make sim` | **PASS** |
| 24 simulated hours, ASan + UBSan | `make sim-soak` | **PASS**: 9,885/9,885 calls followed, 0 false, 0 sends |
| Upstream whole host suite | `make test-all` | **PASS** (101 PASSED lines) |
| Firmware variants rebuilt from a fresh copy | `make fw-variants-repro` | **PASS**: lab `.bin` `d66e63a6…` identical, stripped ELF identical; full ELF and map differ by debug-info paths only, as before. (The first attempt in the batch stopped because the C-SKY compiler was not on PATH, and was rerun with it.) |
| Install package | `tools/make-install-package.sh --check` | **PASS**: the image equals `MANIFEST.txt` |
| Codec merge of the real lab image by upstream's `merge()` (synthetic codec) | `python3 -m unittest tests.tools.test_codec_check` | **PASS**: application bytes intact |

Nothing here ran on the radio.

## Phase 6 (2026-12-03): codec install route, recovery, records

Run in this container at commit `d73409b`; upstream pin `a8941a69`, clean.

| Check | Command | Result |
|---|---|---|
| Pin and repository hygiene | `make check` | **PASS** |
| Offline tools, 106 tests (new: `test_codec_prep.py` 7, `test_t3_records.py` 7, `test_ps_kit.py` 6) | `make test-tools` | **PASS** |
| Upstream Tier III host tests | `make test` | **PASS**: t3MsTest 34,398 checks, t3AccessTest 8,678, t3PduTest 1,253, 0 failures |
| DMR Tier II set | `make test-tier2` | **PASS**: 24 tests, 0 failed |
| RX-only lab/control builds | `make test-rxonly` | **PASS** |
| Tier III receive path through the radio core | `make test-simcore` | **PASS**: recall 1.000, 0 false |
| ETSI vectors, replay, scenario suite | `make sim` | **PASS** |
| 24 simulated hours | `make sim-soak` | **PASS**: 9,885/9,885 followed, 0 false |
| Upstream whole host suite | `make test-all` | **PASS** (101 PASSED lines) |
| Firmware variants rebuilt | `make fw-variants-repro` (C-SKY compiler on PATH) | **PASS**: lab `.bin` `d66e63a6…` and stripped ELF identical |
| Install package | `tools/make-install-package.sh --check` | **PASS** |

The codec install, the RX-only recovery and the PowerShell scripts did NOT run on the radio or under PowerShell
(no PowerShell in this container; the scripts are checked statically by `test_ps_kit.py` only).

CI on `d73409b` failed in `make test-tools` (4 tests), which passed here: (1) `test_ps_kit` read the `.ps1` files with
CRLF line ends (CI checks them out as `.gitattributes` says) and looked for LF; (2) without a built lab image the codec
tests use a stand-in whose board name was not a C string, so upstream's `image_board_check` rightly refused it as
another radio's. Both were test defects, not tool defects; fixed, and `make test-tools` rerun here both with the real
lab image (106 OK) and without it (106 OK, 2 skipped, as on CI).

## Phase 6b (2026-12-03): fail-closed codec run-time and RF verdicts, Windows PowerShell 5.1 in CI

After the owner's Windows offline run (research/18 §7) and the corrections of research/23 §7. Run in this container at
`0681b9b` (tests and fixtures as in `f984a54`); upstream pin `a8941a69`, clean.

| Check | Result |
|---|---|
| `make check` | **PASS** |
| `make test-tools`: 126 tests (new: `test_codec_runtime.py` 12, `test_rf_verdict.py` 8) | **PASS** |
| `make test`, `test-tier2`, `test-rxonly`, `test-simcore`, `sim`, `sim-soak`, `test-all` | **PASS** (t3MsTest 34,398 checks; Tier II 24/0; soak 9,885/9,885, 0 false; 101 PASSED lines) |
| `make fw-variants-repro` | **PASS**: lab `.bin` `d66e63a6…` identical |
| `tools/make-install-package.sh --check` | **PASS** |
| CI `host` on `f984a54` | **PASS** |
| CI `windows-ps` on `f984a54`: Windows PowerShell **5.1.20348** (Desktop) | **PASS**: `Invoke-PsKitTests.ps1` 78/78 (every kit script parsed by PowerShell, guards, both verdict scripts offline end to end, codec approval with their logs); 26 unit tests |

CI on `0681b9b` failed: the fixtures were named `*.log`, which `.gitignore` keeps out of Git (private lab logs), so
they were never committed. Renamed to `*.capture.txt` in `f984a54`; the ignore rule is unchanged.
The live (radio) paths of both scripts are still run only on the owner's PC: CI exercises their offline modes.

## Phase 7 (2026-12-03): Tier III and Capacity Max interoperability (host only)

After the owner's codec install (research/18 §8). Run in this container at `d6e11cd`, upstream pin `a8941a69`, clean.
Nothing ran on the radio or on air.

| Check | Result |
|---|---|
| `make check` | **PASS** |
| `make test-tools`: 139 tests (new: `test_baseline.py`, `test_sysmgr.py` 6, `test_interop_trace.py` 4) | **PASS** |
| `make test`, `test-tier2`, `test-rxonly`, `test-simcore`, `test-all` | **PASS** (101 PASSED lines) |
| `make sim`: ETSI vectors, replay test, **20 scenarios** (7 interop: `bcast-announce`, `altmask-10pct`, `altmask-all`, `late-entry`, `no-pclear`, `cmx-fid-reuse`, `interop-mix`) | **PASS**; `altmask-all` 0 followed and 0 false (fails closed) |
| `make sim-soak` (now with `bcast=50 late=10 noclear=10 altmask=5`) | **PASS**: 10,936 calls, **9,884 of 9,885** followed (threshold 0.98), 0 false. Before the new impairments: 9,885/9,885. One miss, recorded |
| `make fw-variants-repro` | **PASS**: lab `.bin` `d66e63a6…` identical |
| `tools/make-install-package.sh --check` | **PASS** |

## Phase 8 (2026-12-03): System Manager on the radio, end-to-end path, converter (host only)

Run in this container at `c8d793d` plus the Phase 8 docs, upstream pin `a8941a69`, clean. Logs `build/regress/`.
Nothing ran on the radio or on air.

| Check | Result |
|---|---|
| `make check` | **PASS** |
| `make test` (Tier III), `test-tier2`, `test-all` | **PASS** (`test-all` 101 PASSED lines) |
| `make test-tools`: 156 tests (new: `test_t3_convert.py` 12, `test_sysmgr_records.py` 5) | **PASS** |
| `make test-rxonly` | **PASS** |
| `make test-simcore`: end to end, 6 sites × lab / default (TSCC, grant, retune, voice, return) | **PASS**: 12 runs, 92-97 % voice decoded, 0 TX |
| `make test-sysmgr`: t3mgrTest 81 checks, records check, uiFlowTest, 4 RX-only tests, i18n (pending), upstream suite on the overlay | **PASS** |
| `make sim`: ETSI vectors, replay test, **22 scenarios** (new: `cmx-slot2-reg`, `cmx-open-mix`) | **PASS**; 0 false follows, 0 sends in every scenario |
| `make sim-soak` (24 h, ASan/UBSan) | **PASS**: 9,884 / 9,885 followed, 0 false, 0 sends. The one miss had **no intact grant on air**; recall over the calls with one: 1.0000 (research/27 §1) |
| `make fw-variants-repro` (full, minimal, rx-only-lab, **rx-only-sysmgr**) | **PASS**: every `.bin` and stripped ELF identical; lab `d66e63a6…` unchanged; sysmgr `cf172d6c…`; 0 warnings; `check-no-rf` PASS on both lab variants. The unstripped ELF and map differ between runs (build paths), as before |
| `tools/make-install-package.sh --check` | **PASS**: the image matches `hardware/install-kit/MANIFEST.txt` |
| Memory: rx-only-sysmgr vs rx-only-lab | flash +6,400 B (442,168 B, 49.07 %), RAM +672 B (150,584 B), stacks unchanged (`ui` 276 B, `start` 328 B free) |

Not run: anything on the radio, the external RF re-verification (**NOT RUN**, deferred), Tier III or Capacity Max on
air, endurance. The `rx-only-sysmgr` image was not flashed.

## Phase 9 (2026-12-04): integrated System Manager + codec kit, voice LC on air (host and offline only)

Run in this container at `7259e07`, upstream pin `a8941a69`, clean. Nothing ran on the radio or on air.

| Check | Result |
|---|---|
| `make check` | **PASS** |
| `make test` (Tier III), `test-tier2`, `test-all` | **PASS** (`test-all` 101 PASSED lines) |
| `make test-tools`: 164 tests (new: `test_sysmgr_prep.py` 7 with rehearsals a-i, `test_ps_kit` sysmgr builders, converter VLC/TLC/embedded) | **PASS** |
| `make test-rxonly` | **PASS** |
| `make test-simcore`: 7 sites × lab / default, voice LC over the simulated air, **no ground-truth injection** (new site `late-entry`: 19 of 19 calls from the embedded LC alone) | **PASS**: 14 runs, 90-97 % voice decoded, 0 TX |
| `make test-sysmgr`: t3mgrTest 89 flows (3 new: PC profile kept, control moved, table-only refused), uiFlowTest, 4 RX-only tests, upstream suite on the overlay | **PASS** |
| `make sim`: ETSI vectors (539), upstream replay test on the new site format (17 checks), 22 scenarios | **PASS**; 0 false follows, 0 sends |
| `make sim-soak` (24 h, ASan/UBSan) | **PASS**: 9,884 / 9,885, the miss with no intact grant on air; 0 false, 0 sends |
| `make fw-variants-repro` (full, minimal, rx-only-lab, rx-only-sysmgr) | **PASS**: every `.bin` identical; lab `d66e63a6…` unchanged; sysmgr `bbcce04a…`; 0 warnings; `check-no-rf` PASS |
| `tools/make-sysmgr-package.sh` | **PASS**: manifest match, codec-window symbols identical to the lab image, application ends at 0x79000 below the slot 0xE8000; zip `6759fc9f…` reproducible |
| `tools/make-install-package.sh --check` | **PASS**: the lab image matches `MANIFEST.txt` (unchanged) |
| CI (`ci` workflow) on `7259e07` | **success** |
| Memory: rx-only-sysmgr vs rx-only-lab | flash +6,764 B (442,532 B, 49.11 %), RAM +576 B (150,488 B, 71.17 %), stacks unchanged |

Not run: anything on the radio (upgrade, rollback, merge), the PowerShell kit on Windows, the external RF
verification (**NOT RUN**), FM / DMR / AMBE+2 audio on the new image, Tier III or Capacity Max on air.
