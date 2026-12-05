<!-- SPDX-License-Identifier: MIT -->

# Frequency diagnostics: hardware validation plan (PROPOSED)

Status: **PROPOSED**. Nothing here has been run. The plan is for a calibrated, isolated lab. Background:
[research/29j](../research/29j_PHASE10_11_FREQUENCY_DIAGNOSTICS.md). Design that depends on it:
[AFC architecture](afc-architecture.md).

## 0. Preconditions (all required)

| # | Condition |
|---|---|
| P1 | A frequency counter or a GPS-disciplined reference (10 MHz) with a valid calibration, better than 0.1 ppm |
| P2 | The signal generator locked to that reference, or its output measured on the counter before every run |
| P3 | A cabled or shielded RF path with attenuators. No antenna on the generator. |
| P4 | An external continuous TX monitor (SDR or spectrum analyzer) on the radio's TX frequencies, recording for the whole session |
| P5 | Installation of profile C (`rx-only-freqdiag`) approved separately, through a reviewed kit. Until then only V1 and V2 can run. |
| P6 | The radio's own trim set to 0.0 ppm, with its stored value recorded before and after |

Stop at once if the TX monitor shows any emission from the radio, if `lab_no_rf` is 0, or if `can_tx` is 1.

## 1. Steps

### V1: Is the generator on frequency? (no radio change)

1. Set the PLUTO to 469,155,000 Hz with its correction at 0. Measure it on the counter (CW, no modulation).
2. Repeat with the +3911 Hz correction.
3. Expected if 29j H1 holds: the uncorrected output is about 469,151,089 Hz (−8.3 ppm). Record the measured value
   and the counter's uncertainty.
4. Measure the SDR used in Phase 10.9 against the same reference.

Outcome: decides between H1 and H2. If the generator is off, every later step uses the counter-measured frequency,
not the generator's dial.

### V2: Where does the DM32 listen? (installed Phase 10.3, no firmware change)

1. Set the generator, locked or measured, to an exactly nominal DMR control-channel signal at 469,155,000 Hz.
2. Run `dm32-lab.py` collection on the installed image (debug-link reads only).
3. Step the generator in 200 Hz steps from −3 kHz to +3 kHz. Record CSBK, CRC and ticks per step.
4. The center of the decoding window, measured on the counter, is the DM32's receive offset at this carrier.

Do not use the radio's trim for this: it moves TX too.

### V3: PHASE_OUT behavior (profile C, after P5)

| Test | Method | Answers |
|---|---|---|
| Latch / clear-on-read | read `freq_diag` at 250 ms; compare `phase_raw` with `phase_reread_raw` | a narrower second read means the register clears when read |
| Window | toggle the carrier on and off; watch how fast max and min follow | running window or peak hold |
| No signal | generator off; record the range | meaning before sync (`no_af` or a noise range) |
| CW offset sweep | unmodulated carrier, −3 to +3 kHz in 250 Hz steps, 20 samples each | `k` (counts/Hz) via `dm32-freqdiag-model.py fit --source bench`; where the linear range ends |
| Saturation | the same at AF gain 0x26 (default; the gain is not changed by this plan) | whether the limit is 1216 |
| DMR offset sweep | the same with the DMR signal | the clip point (29j H4) |
| DC block | read `phase_center` against `ms_since_tune` after a retune, at a fixed offset | whether the center decays |
| Second carrier | repeat the CW sweep near 150 MHz | separates a reference ppm error from a DC bias (`fit` two-carrier) |

### V4: FD6818 registers (profile C or CHIP_REG reads)

Record 0x0C and 0x73 (`afc_status_raw`, `afc_reg`) in each V3 condition. Note which bits change with signal, offset
and decoding. Do not write either register.

### V5: Trim sweep (hypothesis test only; optional)

Only if V1 shows the generator is accurate and V2 shows the DM32 is off:

- With the TX monitor running, the radio receive-only, and P6 recorded, set the trim in 0.5 ppm steps toward the
  V2 offset and repeat V2 at each step.
- Restore the trim to the recorded value at the end and verify it.
- This confirms the sign convention of 29j §3.4. It does not make the trim an AFC.

## 2. Records

For every run:

- the counter reading and its uncertainty;
- the generator setting;
- the attenuation;
- the RSSI;
- the raw `freq_diag` lines (`dm32-lab.py` output);
- the TX monitor log;
- the firmware SHA-256.

Label results as bench measurements relative to the counter. Do not mix them with the synthetic datasets.

## 3. Acceptance for moving to an AFC implementation

| Criterion | Needed |
|---|---|
| V1 done | generator error known |
| `k` measured on at least two carriers, with uncertainty | yes |
| PHASE_OUT window and latch understood | yes |
| A real need shown: the DM32's own offset ≥ 1 kHz against a calibrated source, or a documented off-frequency base station | yes |
| TX monitor clean for the whole session | yes |

Without all five, the AFC stays NOT_IMPLEMENTED.
