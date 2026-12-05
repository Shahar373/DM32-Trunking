<!-- SPDX-License-Identifier: MIT -->

# Phase 10.11: DM32 frequency diagnostics and AFC research

Date: 2026-12-05. Overlay: `rx-only-sysmgr` 0001–0012 on RadioFoundry `a8941a69` (unmodified). Installed on the
radio: Phase 10.3 (`31278dd3`). Phase 10.9 profiles A and B: built, not installed. Nothing in this phase was
flashed, transmitted or written to a hardware register.

Related: [AFC architecture](../docs/afc-architecture.md) (design only, not implemented),
[hardware validation plan](../docs/hardware-validation-freqdiag.md) (PROPOSED),
[synthetic datasets](data/p1011-freqdiag-synthetic/README.md).

## 1. Summary

| Item | Status |
|---|---|
| Source investigation (PHASE_OUT, FD6818 0x0C / 0x73, reference trim) | done, §3 |
| Patch 0012: read-only `freq_diag` debug-link section (`CONFIG_FREQ_DIAG`, off by default) | IMPLEMENTED_NOT_TESTED (host tests pass; never run on the radio) |
| Profile C `rx-only-freqdiag` (profile B + `CONFIG_FREQ_DIAG`) | built, reproducible, `check-no-rf` PASS; not installed |
| Offline model and calibration tool `tools/dm32-freqdiag-model.py` | VERIFIED on host (15 tests; numpy optional, the rules run without it) |
| Synthetic datasets and plots | generated, every row and plot labeled SIMULATED |
| Software RX AFC | NOT_IMPLEMENTED (design document only) |
| Hz per phase count on the DM32 | **unknown**: no key is in Hz |
| Root cause of the 0-tick result at the uncorrected generator frequency | **not established**: hypotheses only, §2.3 |

The key observation of this phase is not in firmware. The SDR in Phase 10.9 and the DM32 now both see the same
generator about 3.9 kHz low. Two receivers that agree point more to the generator than to the radio. This is a
hypothesis, §2.3, and the first step of the validation plan tests it with a calibrated counter.

## 2. Lab findings (as reported; relative and empirical)

These are the user's measurements, recorded as given. They are not a calibrated oscillator error.

### 2.1 DM32 on Phase 10.3, nominal RX 469,155,000 Hz, user trim 0.0 ppm

| Generator correction | RSSI | New ticks | CSBK | CRC errors | State |
|---|---|---|---|---|---|
| 0 Hz | about −42 dBm | 0 | 0 | — | HUNT |
| +3911 Hz, run 1 | about −41 dBm | 516 | 503 | 0 | HUNT → CAMPED → HUNT after signal loss |
| +3911 Hz, run 2 | about −41 dBm | 516 | 502 | 1 | as above |

Opcode 0x19 (C_ALOHA) throughout. TX activity reported by the firmware: 0.

### 2.2 FD6818 registers (read through the debug link)

| Register | Read | Note |
|---|---|---|
| 0x38 / 0x39 | 0xDFAC / 0x02CB | 0x02CBDFAC × 10 Hz = 469,155,000 Hz: programmed exactly nominal, trim 0 confirmed |
| 0x3A | 0x049A | not interpreted |
| 0x43 | 0x4048 | not interpreted |
| 0x73 | 0x4682 | setup writes 0x6681; read differs by 0x2003, §3.3 |
| 0x7E | 0xB7FF | DMR setup writes 0xB03F; read differs by 0x07C0, §3.3 |
| 0x0C | 0x0280 no signal; typically 0x0202 decoding; 0x0200 signal without decoding | b9 (lock) set throughout; candidate "AFC rail" bit 0 throughout |

The AFC register's meaning is not verified. It is not established that a hardware AFC acts in DMR mode on this
radio.

### 2.3 Hypotheses (none confirmed)

| # | Hypothesis | For | Against / unknown | Test (validation plan) |
|---|---|---|---|---|
| H1 | The generator (PLUTO) runs about 8.3 ppm low; the DM32 is near nominal | The SDR in 10.9 measured the same generator −3911.1 Hz from its own center (29i §2.2); the DM32 needs +3911 Hz; two independent receivers agree within 1 Hz; 0x38/0x39 show exact nominal programming | neither SDR nor the DM32 was compared with a calibrated reference; the SDR and the DM32 could share an error by coincidence | V1: counter on the generator |
| H2 | The DM32 reference is high by about 8.3 ppm | 8.3 ppm is inside the ±10 ppm trim range | does not explain the SDR seeing the same offset unless the SDR has the same error | V1, V2 |
| H3 | At 3.9 kHz the AF path decides symbols wrongly: the HR_C7000 has no offset compensation in AF mode, 3.9 kHz ≈ 6 of the 648 Hz level steps | modem-hrc7000.md; 29i synthetic: fixed slicer loses every burst at −3911 Hz | not observed on the radio | V3 with profile C |
| H4 | The AF ADC saturates at that offset (PHASE_OUT pinned at the limit) | model: +3911 Hz reads max 1216 / min ≈ 223, `clipped` | the limit rule is inferred from other boards | V3: `freqdiag.phase_clip` |
| H5 | The FD6818 IF filter attenuates a signal 3.9 kHz off | RSSI barely changed (−42 vs −41 dBm), so most energy still arrives | the RSSI point may be before the filter | V3, V4 |

The 0x0C value changes with signal and decoding (0x0280 / 0x0202 / 0x0200), but only b9 is documented. The
changing low bits are not interpreted here.

## 3. Source investigation

Clean room: RadioFoundry's own specs, drivers and board notes, and the vendor datasheets in the tree. No other
firmware, GPL code or disassembly was opened.

### 3.1 HR_C7000 PHASE_OUT (0x128)

| Question | Finding | Confidence |
|---|---|---|
| Layout | b29:16 largest, b13:0 smallest AF phase, 14 bits each (datasheet) | documented |
| Signedness | two's complement in each field: every board's diagnostics read consistent ± pairs (e.g. +1216 / −1149) | inferred, not in the datasheet text |
| Reserved bits | b31:30, b15:14 not documented | documented as absent |
| Saturation | 32 × RF_MODE b23:16 (AF gain): one board read exactly 32× its gain, another ±2432 = 32 × 0x4C. Default 0x26 → 1216, so the often-seen +1216 is at the limit | inferred from two boards |
| Other boards' use | RT10 and DB25D read it on the debug link as a live check that AF reaches the ADC, with local shifts. A DM1801Pro note has per-burst readings: the center moved +185..+315 counts for "about 400 Hz" and settled in 60–90 ms after a DAC step; a DAC C step moved the center about 9 counts on RT10 | board notes |
| Window | not known: a running window, a peak hold since a reset, or cleared on read. Burst-to-burst changes on DM1801Pro exclude a peak hold that never resets | open |
| Read side effects | none documented. A read-clears register would show a narrower second read: the firmware reads twice in a row (`phase_reread_raw`) so the radio can answer this | open, testable |
| Before sync | AF mode feeds the ADC whether or not sync was found, so the range exists before sync. Whether it means anything without a DMR signal (noise only) is not known | open |
| Hz per count | **not known for the DM32**. The DM1801Pro note implies about 0.46–0.79 counts/Hz; it is another board with another RF chip and gain | open |

Patch 0012 moves the decoding into `drivers/modem/hrc7000/hrc7000.h` (`hrc7000_phase_s14`, `_max`, `_min`,
`hrc7000_af_gain`, `hrc7000_phase_limit`) and the RT10 and DB25D diagnostics now use the same helpers (one stack).

### 3.2 FD6818 0x0C

Only b9 (synthesizer lock) and b10, b14, b15 (CSS) are documented. The hardware page says it is polled and
reading clears nothing. The "AFC rail" bit some notes suggest is undocumented. It read 0 throughout, so even if
the guess is right, the AFC never reached a limit.

### 3.3 FD6818 0x73 and 0x7E

| Register | Written by setup | Read on the radio | XOR |
|---|---|---|---|
| 0x73 | 0x6681 | 0x4682 | 0x2003 |
| 0x7E | 0xB03F (DMR) | 0xB7FF | 0x07C0 |

Only the superheterodyne FD6818 variant's driver names 0x73 (`REG_AFC`, analog 0x4E42 / digital 0x4E52). For the
DM32's variant, nothing says what 0x73 controls.

Possible explanations: some bits are status or read-only; another code path writes the register later; or the
read-back mapping differs. None was tested. `freqdiag.afc_reg` reports the raw word and claims nothing.

### 3.4 Reference trim

`synth_hz()` → `ref_trim_tune_hz()` is applied on every RX tune and on every TX burst (`burst_switch`,
`rx_tune`, `set_mode`). It moves receive and transmit together. It must not be reused as an RX AFC: a correction
learned on receive would shift the transmit carrier. Debug-link SETTING 35 (trim) is already on the lab tool's
"never" list. See [AFC architecture](../docs/afc-architecture.md) §2.

Sign convention: programming f × (1 + t) on a reference running (1 + e) puts the carrier at f × (1 + t + e). To
receive a signal 3911 Hz below nominal, the trim would be −8.3 ppm, whichever device is off. That is why a trim
sweep cannot by itself tell H1 from H2, and why the plan starts with a counter.

## 4. Implementation (patch 0012, read-only)

### 4.1 Layers

| Layer | File | Does |
|---|---|---|
| Driver | `drivers/modem/hrc7000/hrc7000.h` | `C7_PHASE_OUT`, field masks, signed decoding, AF gain, inferred limit |
| HAL | `hal/hal_radio.h` | `freq_diag_raw_t`, optional `hal_radio_t.freq_sample` (NULL on every other board) |
| Board | `boards/dm32/radio_dm32.c` | `freq_sample`: state check, then reads only in digital RX; marks a race if the receiver changed |
| Core | `core/radio/freq_diag.c/.h` | derived values, validity verdict, rate limit, stale rule, saturating counters |
| Debug link | `core/debuglink/debuglink_view_freqdiag.c` | section 43 `freq_diag` |

### 4.2 Read path and timing

- Sampling happens only when a host views section 43. There is no timer, no task and no interrupt hook, so
  nothing runs while nobody asks.
- Rate limit: at most one sample every 250 ms. A sooner request gets the last sample, and `rate_limited` counts
  it.
- Reads, only in state `rx` (digital mode, tuned, not transmitting, not asleep, RF chip present):
  - two loads of PHASE_OUT and one of RF_MODE (memory-mapped, no bus);
  - two FD6818 frames, 0x0C and 0x73. Each is one atomic frame with interrupts off, about 50 µs, the same path as
    the existing CHIP_REG read.
- Worst case: about 100 µs with interrupts off, every 250 ms. A DMR slot is 30 ms.
- Writes: none. The guard test (`test_patch_0012_guard`) fails the patch on any write, TX or tuning call in an
  added line, any hunk inside a TX function, or any call from `freq_sample` outside the read set.

### 4.3 Keys (raw, derived, verdict)

| Group | Keys |
|---|---|
| Build | `freqdiag.built` (the off build prints only this, `=0`), `ver` (1), `have` |
| Raw (as read) | `state`, `raw_flags`, `phase_raw`, `phase_reread_raw`, `phase_reserved`, `afc_reg`, `afc_status_raw` |
| Derived (counts) | `phase_max`, `phase_min`, `phase_center`, `phase_amplitude`, `phase_limit`, `phase_clip`, `pll_locked` |
| Verdict | `valid`, `reason` |
| Bookkeeping | `sample_age_ms`, `ms_since_tune`, `samples`, `invalid_samples`, `rate_limited`, `user_trim_ppb` |

No key is in Hz. `phase_center` and `phase_amplitude` are counts; converting them needs the calibration of
[the validation plan](../docs/hardware-validation-freqdiag.md).

### 4.4 Validity, in check order

The first rule that fails sets `reason`:

1. `no_sample`: nothing sampled yet.
2. `no_hook`: the board has no `freq_sample`.
3. `state`: not in digital RX. This covers analog mode, untuned, TX, asleep and no RF chip.
4. `race`: the receiver changed during the sample (retune, mode change, sleep, TX).
5. `settling`: under 100 ms since a tune or mode change.
6. `no_phase`: PHASE_OUT not read.
7. `reserved`: undocumented bits set.
8. `order`: min > max.
9. `pll`: synthesizer lock bit clear.
10. `clipped`: an extreme at the inferred limit. `phase_clip` says which: `max` alone makes the center a lower
    bound, `min` alone an upper bound.
11. `no_af`: the range is under 32 counts away from the limits.
12. `stale`: applied at view time, only to an otherwise valid sample older than 2 s.

Counters saturate at UINT32_MAX. The rate-limit comparison is a wrap-safe difference.

### 4.5 Cases the requirements name

| Case | Handling |
|---|---|
| No signal | `no_af` if the range is flat; a noise range is reported raw, and the plan tests what it means (V3) |
| Stale sample | `stale` after 2 s |
| Signal loss | the next sample shows the new range; a flat range is `no_af` |
| Invalid ranges | `order`, `reserved` |
| Clipping | `clipped`, `phase_clip` |
| Mode transitions, retune, sleep | `state`, `race`, `settling` |
| Modem reset | a reset goes through `set_mode`, which marks the change, so `settling` and `race` cover it |
| DC bias, AF gain, symbol distribution | not distinguishable in one reading (§6); reported raw, and `phase_limit` follows the gain |

## 5. Build, size and memory

Toolchain: csky-elf-gcc 14.2.0 (gcc SHA-256 `bc2d15a1…5892`). Built with `tools/fw-variants.sh --repro`: every
`.bin` and stripped ELF was identical between two clean builds. The full ELF and the map differ (debug paths), as
in 29i.

| Image | Flash | RAM | Sectors | Least free stack | Warnings | no-RF |
|---|---|---|---|---|---|---|
| Phase 10.9 A (`b8e4341c`) | 454,392 B | 153,080 B | 111 | idle 120 B | 0 | PASS |
| Phase 10.9 B (`b8e4341c`) | 449,620 B | 152,904 B | 110 | idle 120 B | 0 | PASS |
| **A** `rx-only-sysmgr` (`2278f977`) | 454,472 B (+80) | 153,080 B (+0) | 111 | idle 120 B | 0 | PASS |
| **B** `rx-only-diag` (`2278f977`) | 449,700 B (+80) | 152,904 B (+0) | 110 | idle 120 B | 0 | PASS |
| **C** `rx-only-freqdiag` (`2278f977`) | 451,608 B (+1,908 vs B) | 152,960 B (+56 vs B) | 111 | idle 120 B | 0 | PASS |

- With the switch off, 0012 costs 80 B: the section name and the `freqdiag.built=0` stub, kept so the section
  numbers do not depend on the build.
- Profile A now leaves 184 B of the 111-sector window (454,656 B). The window is not widened.
- Profile C fits in 111 sectors. Its host task's deepest stack equals B's (1,472 B), because the diagnostic state
  is static.
- Cross-board builds with 0 warnings: RT10 and DB25D with `CONFIG_DMR=y` (they now use the shared helpers), and
  RT10 with `CONFIG_FREQ_DIAG=y` (no hook, so `have=0`). ARM boards were not built: there is no ARM toolchain
  here.

| File | SHA-256 |
|---|---|
| A `rfoundry_dm32.bin` | `d86bf86a5f20fef23bb8abd750ec796b18618c32ded17d0f86b1096054c1c3d5` |
| A stripped ELF | `d7889d1619821ac903f1337bb2e6842d4c4130d11dca14c611f12d370eec2f09` |
| B `rfoundry_dm32.bin` | `c8da566d8be25d938e672058eefa476ca25a535439d6c3e78554d7c30eaa64c4` |
| B stripped ELF | `604a1ce35739f50037f71cf3890b41e8d7776df138ddc350b1c36ce2f42dd3c9` |
| C `rfoundry_dm32.bin` | `f95b798c65783cd170a9ff23e4e9a892c538991d201b24b2312f6d63637fabca` |
| C stripped ELF | `37ff3f189c0bbc4b23d0b610ed47326f477ddbaa94e8ee15ea01efeb74f2cda8` |
| Patch 0012 | `b4d54b69fcdef0cfa44e4365980bfa67d9ea22b4bdec22cf18b6155363df0816` |

Phase 10.9 A and B hashes change because 0012 adds the always-present section name. The Phase 10.9 kit
(`hardware/sysmgr-p109-kit`) is PROPOSED and was not changed. It still names the 0011 images.

## 6. Offline calibration research (SIMULATED)

`tools/dm32-freqdiag-model.py` models the AF phase range from carrier offset, DC bias, AF gain, deviation scale,
noise, a DC block and the inferred saturation, using the same verdict rules as the firmware.

- The scale `k` is illustrative: 0.36 counts/Hz, with 0.62 as a sensitivity case. Both come from other boards.
- Data: [research/data/p1011-freqdiag-synthetic](data/p1011-freqdiag-synthetic/README.md).

| Finding (synthetic) | Consequence |
|---|---|
| The AF gain scales both the signal and the limit | raising the gain buys no headroom |
| 4FSK at k = 0.36 stays `ok` only to about ±300 Hz, then clips | PHASE_OUT on a live DMR signal cannot measure a 3.9 kHz offset; it can only say "clipped, high" |
| An unmodulated carrier stays linear to about ±3150 Hz | calibrate with a CW carrier, not with DMR |
| +3911 Hz reads max 1216, min ≈ 223, center ≈ 720, `clipped` (max) | H4 is consistent with the model; the center is only a lower bound |
| An offset of 242 Hz and a DC bias of 88 counts give the same center (88 = 88) | one reading cannot separate CFO from DC bias |
| A deviation error moves only the amplitude | the amplitude does not carry the offset |
| The center scatters with symbol content: std ≈ 50 counts without noise (≈ 140 Hz at k = 0.36), 79 at 10 dB SNR | a single sample is ±140 Hz at best; average many |
| A DC block (8 Hz high-pass) pulls the center back to about 0 within 100–300 ms | if the AF path has one, the center does not hold an offset; V3 tests this with `ms_since_tune` |
| One (center, amplitude) reading against (CFO, DC bias, AF gain, deviation, k): Jacobian rank 2 of 5 | not identifiable from one reading |
| Two carriers (150 and 470 MHz): intercept = k × ppm × MHz + bias | a reference error and a DC bias can be separated, because ppm scales with the carrier and bias does not |

`fit` turns bench sweeps (offset, max, min, gain, carrier) into a line. It drops `clipped` and `no_af` rows,
reports `calibrated: false`, and labels synthetic input SIMULATED and bench input "relative to the generator".

## 7. Tests

| Area | Test | Covers | Result |
|---|---|---|---|
| Decoding | `freqDiagTest` `test_decode` | signed 14-bit, extrema (+8191, −8192), zeros, reserved bits, field masks, limit at gain 0 / 0x26 / 0x4C / 0xFF | PASS |
| Derived | `test_derived` | midpoint (half away from zero), amplitude, max < min | PASS |
| Verdict | `test_classify` | every reason in order, clipped before no_af, pinned at the limit, missing hardware, PLL, race, settling | PASS |
| Sampling | `test_poll` | rate limit, wrap of the millisecond clock, stale, counter saturation at UINT32_MAX, state changes | PASS |
| Names | `test_names` | reason, state and clip tables | PASS |
| View | `freqDiagViewTest` | key order, serialization, widest reply 617 of 1002 B, no Hz key, missing hook (`have=0`) | PASS |
| View off | `freqDiagViewTestOff` | the off build prints only `freqdiag.built=0` | PASS |
| Diagnostics version | `t3ViewTest` | `t3m.diag=6` | PASS |
| Patch guard | `tests/tools/test_patch_0012_guard.py` (7) | no write / TX / tune call, no TX-function hunk, read-only call set, file scope, off by default, queue 0001–0012, negative control | PASS |
| Model | `tests/tools/test_freqdiag_model.py` (15) | same vectors as the firmware, synthetic labels, CFO/bias equivalence, deviation, saturation, DC block, gain, rank, fit, two-carrier split | PASS |
| Trim behavior | guard test + source review | ref trim untouched; `synth_hz` unchanged; no TX path changed; TX frequency unchanged | PASS |
| RX-only | `check-no-rf` on A, B, C | `burst_on()` calls only `pa_off` | PASS |

## 8. Regression

Run in this container on 2026-12-05 against overlay `2278f977` (0001–0012).

| Suite | Result |
|---|---|
| `make check` (pin, repository rules), re-run after the docs | PASS |
| `make test` | PASS (t3MsTest 34,398 checks, t3AccessTest 8,678, t3PduTest 1,253; 0 failures) |
| `make test-tier2` | PASS (24 tests, 0 failed) |
| `make test-rxonly` (guard on, control with the guard off, upstream suite on the overlay) | PASS |
| `make test-simcore` | PASS (recall 1.000, 0 false) |
| `make test-tools` | PASS (303 tests, 1 skipped: the Phase 10.3 prep's real-image check, because `build/` holds other images) |
| `make sim` | PASS (all scenarios) |
| Overlay host suite (`tests/host`, full `make run` on the overlay) | PASS (includes `freqDiagTest`, `freqDiagViewTest`, `freqDiagViewTestOff`, `t3ViewTest` with `t3m.diag=6`) |
| `test_dm32_lab.py` (20, one new: `freq_diag` keys kept, none in Hz) | PASS |
| `fw-variants --repro` (A, B, C, twice) | PASS: `.bin` and stripped ELF identical |
| Cross-board builds (RT10, DB25D; RT10 with `CONFIG_FREQ_DIAG=y`) | PASS, 0 warnings |
| GitHub CI | the first run on `c375168` failed: the host runner has no numpy, so the model's test module did not import. Fixed: numpy is optional, the verdict rules always run, the numeric tests skip without it (as the 4FSK analyzer's do). Re-run on `a087584` (run 47562198295): host PASS, windows-ps PASS |

Not run: ARM boards (no ARM toolchain), PowerShell locally (Windows CI only), anything on the radio, anything on
air.

## 9. HOST_VERIFIED and HARDWARE_NOT_VERIFIED

| HOST_VERIFIED | HARDWARE_NOT_VERIFIED |
|---|---|
| decoding, verdict, rate limit and stale rules (host tests) | that PHASE_OUT on the DM32 is two's complement |
| the view's keys, order and size | the saturation rule 32 × gain on the DM32 |
| that 0012 adds no write, TX or tune call (guard test, source) | whether PHASE_OUT is a window, a peak hold or cleared on read |
| builds A, B, C reproducible, 0 warnings, `check-no-rf` PASS | any Hz-per-count figure |
| model behavior and the fit tool (synthetic) | what 0x73 and the low bits of 0x0C mean |
| | whether a hardware AFC acts in DMR mode |
| | that sampling does not disturb DMR reception (timing argued in §4.2, not measured) |
| | H1–H5 |

## 10. Assumptions, blockers, open questions

Assumptions:

- An FD6818 read through the existing atomic frame has no side effect on reception. CHIP_REG already reads this
  way, but that has not been measured during DMR.
- The radio task is the only writer of the FD6818. A read between two frames of a tune sequence returns a
  partial state, and the `race` flag marks that case.

Blockers:

- No calibrated frequency reference.
- No external continuous TX monitor.
- Profile C is not installed and needs its own approval.

Open questions:

- PHASE_OUT window semantics and read latch.
- What 0x73 does on this variant, and why the read-back differs from what was written.
- Whether the AF path has a DC block.
- `k` on the DM32 and its temperature dependence.

## 11. GO / NO-GO

| Decision | Verdict | Why |
|---|---|---|
| Patch 0012 and profile C for review | **GO** | read-only, off by default, host tests and guard pass, reproducible |
| Install profile C on the radio | **NO-GO now** | not reviewed or approved; no installation kit; the validation plan's preconditions (calibrated reference, TX monitor) are not met |
| Validation step V1 (counter on the generator, no radio change) | **GO, conditional** | needs a calibrated counter; touches neither the radio nor its firmware |
| Software RX AFC implementation | **NO-GO** | `k`, the window semantics and H1 are unknown; design only |
| Reuse the reference trim as AFC | **NO-GO** | it moves TX too (§3.4) |
| Claim the 3.9 kHz is the DM32's oscillator error | **NO-GO** | H1 is at least as likely; nothing calibrated |
| Claim the 0-tick failure's root cause | **NO-GO** | hypotheses only |
