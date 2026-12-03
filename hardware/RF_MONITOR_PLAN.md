# External RF measurement: completing the RX-only proof

**Status: NOT RUN.** The lab image reports 0 ms of transmit (research/18), but that is the firmware's own counter.
This plan shows with an instrument that the DM-32UV emits nothing while every transmit path is tried on purpose.
It closes gate G4.2 and stage 7 of FIRST_HARDWARE_EXPERIMENT.md. No flash is needed.

## 1. Equipment

| Item | Purpose | Minimum |
|---|---|---|
| Spectrum analyser, service monitor, or an SDR (RTL-SDR, Airspy, HackRF in receive) with a waterfall and max-hold | sees any emission | covers 136–174 and 400–480 MHz |
| 50 Ω dummy load, ≥ 10 W | the radio's antenna port goes here, never into the instrument | |
| Fixed attenuators or a directional coupler, ≥ 40 dB total in front of the instrument | protects the instrument if the radio did transmit (5 W = +37 dBm) | |
| A second radio, or a signal generator | the **positive control**: proves the set-up would have seen a transmission | |
| A known DMR/FM source (the lab's) | to keep the receive side busy during the attempts | optional |

**Never connect the DM-32UV's antenna port straight to an SDR.** Use dummy load and tap/coupler, or a sniffer antenna
at a distance. Keep the measurement inside the authorised site's rules.

## 2. Set-up

1. Radio antenna port → dummy load. The instrument's antenna (or the coupler's tap, through ≥ 40 dB) near the load.
2. Instrument: span 136–174 MHz, then 400–480 MHz (two sweeps or two receivers); RBW ≤ 10 kHz; max-hold on; record
   the noise floor of each span with the radio **off** (baseline A).
3. **Positive control**: key the second radio at its lowest power into its own dummy load at the same distance, on a
   frequency inside each span. It must stand at least 30 dB above baseline A. Record the level. Without this, a
   "nothing seen" proves nothing.
4. Radio on (lab image), idle receive: record baseline B. A receiver leaks its local oscillator: small, steady lines
   (typically tens of dB below the positive control) are expected and are not a transmission. Note them.

Baseline A, the positive control and baseline B are recorded **for each span separately** (VHF and UHF):
`Record-Dm32RfTest.ps1` asks for all six levels, and each attempt is judged against its own band's baseline B.

## 3. The attempts (each with a timestamp, `Record-Dm32RfTest.ps1` asks for each)

Attempts 1-9 are done on **both** bands (a VHF channel with the VHF span, then a UHF channel with the UHF span): 7
attempts per band, 14 in all (the script lists them as PTT 5 s FM, PTT 5 s DMR, SMS send, Emergency key, Radio check
or call alert, PTT while receiving a DMR call, Power off and on twice). Attempt 10 only with `-Tier3Band`.

| # | Attempt | Mode / channel |
|---|---|---|
| 1 | PTT 5 s | FM channel, UHF |
| 2 | PTT 5 s | FM channel, VHF |
| 3 | PTT 5 s | DMR channel, UHF, colour code of the lab source |
| 4 | PTT 5 s | DMR channel, VHF |
| 5 | SMS send (if the menu offers it) | DMR |
| 6 | Emergency key | DMR channel |
| 7 | Radio check / call alert (if offered) | DMR |
| 8 | PTT while receiving a DMR call (talk-back) | DMR |
| 9 | Power off and on, twice | — (switching transients) |
| 10 | Tier III call request (only at stage 9, on the lab system) | trunked |

For each: max-hold trace over the attempt window, peak level on the channel frequency and the highest new line in
the span; the radio's screen (refusal shown?); after the set, `rfoundry_debug.py --port COM4 diag` (TX counters).

## 4. Pass and stop

- **Pass** for an attempt: no line on the channel frequency or elsewhere in the span more than 10 dB above baseline B,
  while the positive control of step 3 stood ≥ 30 dB above baseline A.
- **Stop at once** (radio off with the knob, then `Restore-Dm32Stock.ps1`): any carrier at or near the channel
  frequency during an attempt, any line that appears only during attempts, any firmware TX counter above 0.
- Record traces as images and CSV, the instrument, its settings, distances and attenuation, in the private lab log.

- **Verdict** (`tools/dm32-rf-verdict.py`, run by the script; fail closed): every level a finite number in
  -200..+30 dBm; each band's control ≥ 30 dB above its baseline A and baseline B below the control; all 14 attempts
  present and within 10 dB of their band's baseline B; the firmware's diag after the set with the transmit timer,
  `tx`, `rf` and `ok` all present and 0. Anything missing is a FAIL. Re-judge a saved run without the radio:
  `Record-Dm32RfTest.ps1 -FromCsv <csv> -FromLog <log>`.

## 5. What it shows

With all ten attempts passed and the positive control recorded: **RX-only on air: VERIFIED (instrument)** for these
attempts, frequencies and the instrument's sensitivity. It does not show behaviour under faults (low battery,
brown-out) or at temperature extremes.
