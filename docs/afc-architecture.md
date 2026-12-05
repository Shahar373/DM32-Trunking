<!-- SPDX-License-Identifier: MIT -->

# Future RX-only software AFC: architecture (design only)

Status: **NOT_IMPLEMENTED**. This is a design for review. No controller exists in any patch. Nothing here may be
enabled before the [hardware validation plan](hardware-validation-freqdiag.md) has produced a calibrated
phase-to-Hz scale on the radio, and before a separate review and approval. Background:
[research/29j](../research/29j_PHASE10_11_FREQUENCY_DIAGNOSTICS.md).

## 1. Goal and non-goals

| Goal | Non-goal |
|---|---|
| Let the DM32 receive a DMR control channel that is a few hundred Hz to a few kHz off its nominal frequency | Correcting the radio's transmit frequency |
| Make the correction temporary, bounded, per receive session, and visible on the debug link | Changing factory calibration or the stored user trim |
| Keep the protocol layer (Tier III engine, System Manager) unaware of it | A closed loop against live networks before bench validation |
| Leave TX exactly as it is | Any new transmit capability |

The validation plan must first settle whether a correction is needed at all. If hypothesis H1 of 29j holds (the
lab generator was off), a correctly working radio needs no AFC for an accurate base station.

## 2. Three separate layers

| Layer | Owner | Stored | Moves | Changed by |
|---|---|---|---|---|
| **Factory calibration** (reference DAC, DC bias, per-band tables) | calibration area | flash, factory | RX and TX | nobody in this project: never written |
| **User reference trim** (`settings.ref_trim`, ±10 ppm, 0.1 ppm steps) | settings store / UI | settings | **RX and TX together** (`synth_hz` on every tune and burst) | the user only |
| **Temporary RX AFC correction** (new) | AFC module | RAM only, never stored | **RX only** | the AFC controller, within bounds |

The receive frequency programmed into the FD6818 would become:

```
rx_synth_hz = ref_trim_tune_hz(rx_hz, user_trim_ppb) + afc_rx_offset_hz
tx_synth_hz = ref_trim_tune_hz(tx_hz, user_trim_ppb)            (unchanged; no AFC term)
```

The user trim must not be reused for AFC. It shifts the transmit carrier, so a correction learned from an
off-frequency source would make the radio transmit off frequency. It is also a stored user setting: an automatic
writer would corrupt it on a crash or a power cut. Debug-link SETTING 35 stays on the lab tool's "never" list.

## 3. RX/TX tuning separation

On the DM32 one FD6818 synthesizer serves both directions. `burst_switch` retunes it to `tx_hz` for a burst, and
`rx_tune` / `set_mode` tune it back.

- The AFC term goes only into the RX tune functions (`rx_tune`, the RX branch of `set_mode`), as a separate
  argument, not through `trim_ppb`.
- `burst_switch` and every TX path read no AFC state. A guard test like `test_patch_0012_guard` fails any patch that
  references the AFC offset in a TX function or in `synth_hz`.
- On this overlay `burst_on()` calls only `pa_off` (`check-no-rf`). The separation also protects an image where TX
  exists.
- After any TX burst the RX retune re-applies the current AFC offset. There is no "last frequency" cache that
  could carry the TX frequency back into RX.

## 4. State ownership and concurrency

| State | Written by | Read by |
|---|---|---|
| `afc_rx_offset_hz` (int32) | radio task only | radio task (tune), debug link (copy) |
| controller estimate, filter, counters | AFC module, called from the radio task | debug link (copy) |
| `freq_diag` sample | radio task (requested), as in patch 0012 | AFC module, debug link |

- One writer: the radio task. The FD6818 bus is already the radio task's. The AFC never touches the bus from an
  interrupt or another task.
- No interrupt context: the controller runs at a low rate (≤ 4 Hz) as a radio-task step, never in the DMR
  interrupt.
- The debug link reads a snapshot copied under the same short critical section the radio task uses for its state.
- Applying a new offset is a retune: it goes through the same `rx_changed()` path, so `freq_diag` marks `race` and
  `settling` for the next 100 ms.

## 5. Lifecycle

```
OFF ──(build switch + runtime enable, DMR RX, tuned)──▶ ACQUIRE ──▶ TRACK
 ▲                                                      │           │
 └────────────── reset on retune / mode / TX / sleep / fault ◀──────┘
```

| Event | Action |
|---|---|
| Boot | OFF, offset 0. Nothing is restored from flash |
| Channel change, mode change, sleep, TX start | offset → 0, state → OFF. A new channel learns afresh |
| ACQUIRE | collect N valid `freq_diag` samples (not `clipped`, `no_af`, `race`, `settling`, `stale`), median, one step |
| TRACK | low-gain update only while the Tier III engine is CAMPED and CSBK CRCs pass |
| Lost sync for T s | hold the offset, then return to 0 (OFF) |
| Fault (§7) | offset → 0, state → OFF, fault counter +1, latched until the next channel change |

## 6. Bounds

| Bound | Proposed | Why |
|---|---|---|
| Total offset | ±2.5 kHz (about ±5 ppm at 470 MHz), adjustable only at build time | bounded below the channel spacing; never toward an adjacent 12.5 kHz channel's center |
| Step per update | ≤ 100 Hz | one step can never move further than the sample scatter (§6 of 29j: ±140 Hz) |
| Update rate | ≤ 4 Hz | matches the diagnostic rate limit |
| Samples per step | ≥ 8 valid | averages symbol-content scatter |
| Clipped input | moves only in the direction the clip side proves, by one step | a clipped center is a bound, not a value |
| No calibration | controller refuses to start | `k` must come from the validation plan, per band, with its uncertainty |

## 7. Failure handling and rollback

| Failure | Detection | Response |
|---|---|---|
| Correction makes things worse | CSBK CRC failure rate rises, or sync lost, after a step | undo the last step; after 2 undos → OFF |
| Divergence | offset at a bound for more than T s | OFF, offset 0 |
| Sample invalid for long | no valid sample in T s | hold, then OFF |
| PLL unlock after a retune | `pll_locked=0` | OFF, offset 0, retune nominal |
| Unexpected state | TX requested, mode change, sleep | offset 0 before anything else |
| Software fault | watchdog or crash | the offset is RAM only, so a restart returns to nominal |

Rollback for the user: the build switch is off by default. A runtime disable sets the offset to 0 at once. No
stored state exists, so nothing needs cleaning.

## 8. Observability

New debug-link keys go in a separate section, without changing `freq_diag`:

- `afc.state`, `afc.offset_hz` (the applied correction, which is in Hz because the radio programs it);
- `afc.estimate_counts`, `afc.k_source` (`none`, `bench`), `afc.steps`, `afc.undos`, `afc.faults`, `afc.reason`.

`afc.offset_hz` is what was programmed, not a claim about the oscillator.

## 9. Testing before any hardware use

- Host: the controller fed with synthetic `freq_diag` streams from `tools/dm32-freqdiag-model.py`. Cover
  convergence, bounds, the clip-side rule, every reset event, undo, and divergence.
- Guard: no AFC symbol in TX functions or `synth_hz`; no write to the settings store or calibration.
- Bench: only with the validation plan's calibrated setup, a shielded or cabled path, and an external TX monitor.
  Never against a live network first.

## 10. Open questions

| Question | Blocks |
|---|---|
| `k` (counts/Hz) on the DM32, per band, and its spread between units | any Hz estimate |
| PHASE_OUT window and read latch | sample design |
| Whether the AF path has a DC block (center decays after a tune) | whether the center holds an offset at all |
| Whether the FD6818 has an AFC that acts in DMR mode (0x73) | whether software AFC is needed |
| Whether the 3.9 kHz is the generator's (29j H1) | whether AFC is needed for real base stations |
