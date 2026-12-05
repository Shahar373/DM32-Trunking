<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10.11 synthetic frequency-diagnostic datasets

**SIMULATED. Not a hardware measurement.** Every row carries `source=synthetic`, and every plot carries the same
label. The scale `k` (phase counts per Hz) is illustrative and comes from other boards' notes, not from a DM32
calibration. Do not quote a number from this folder as a property of the radio.

Regenerate:

```bash
python3 tools/dm32-freqdiag-model.py sweep --out research/data/p1011-freqdiag-synthetic
```

| File | What it varies | What it shows |
|---|---|---|
| `cfo_gain.csv/.svg` | carrier offset, AF gain 0x26 and 0x4C | the gain scales the signal and the limit together; 4FSK clips beyond a few hundred Hz |
| `cfo_dc.csv/.svg` | offset and DC bias | an offset and a bias move the center identically |
| `snr.csv`, `snr_center_std.svg`, `snr_amplitude.svg` | SNR | the center scatters about 50 counts even without noise (symbol content) |
| `deviation.csv/.svg` | deviation scale | a deviation error moves the amplitude, not the center |
| `ac_coupling.csv/.svg` | time since tune, DC block | a DC block removes an offset from the center within 100 to 300 ms |
| `cw_vs_4fsk.csv/.svg` | offset, CW vs 4FSK | an unmodulated carrier stays linear over a far wider range |
| `scale_k.csv/.svg` | `k` 0.36 vs 0.62 | the unknown scale changes every Hz figure |
| `summary.json` | — | headline numbers and the identifiability analysis (rank 2 of 5) |

Analysis: [research/29j](../../29j_PHASE10_11_FREQUENCY_DIAGNOSTICS.md) §6.
