<!-- SPDX-License-Identifier: MIT -->

# Phase 10.12 receive corpus (SYNTHETIC)

Written by `tools/dmr-rx-corpus.py build` (seed 12, deterministic; `tests/tools/test_rx_corpus.py` checks this copy
is what the tool writes). Nothing here was received on air: the bursts are built from ETSI TS 102 361-1 and -4 with
`tools/dmr-tscc-synth.py`, which shares no code with the firmware. The system (small model, net 5, site 1, PAR 1,
CC 2), IDs and frequencies are invented. Report: [research/29k](../../29k_PHASE10_12_RX_FAILURE_INVESTIGATION.md).

| File | Content |
|---|---|
| `corpus.txt` | the driver-boundary events (L5) and the engine expectations (L7), read by `tests/rxpath/rxPathTest.c` |
| `corpus.json` | every scenario's bursts with the reference receiver's result at L1–L6, plus the known answers |

`corpus.txt` lines:

| Line | Meaning |
|---|---|
| `C model net site par cc` | the system staged in the radio |
| `S name` | a new scenario: the engine is stopped, staged listen-only and started |
| `B ts cc dt chip_crc len hex` | one `dmr_burst_t` handed to the radio core (data type per 361-1 Table 6.12) |
| `T ms` | time passes |
| `X key value` | expectation at the end of the scenario: the change of an engine or `t3_rx_diag` counter (`_min`, `_max` bounds), or `state` |

Run: `make test-rxpath` (builds the overlay, writes a fresh corpus under `build/rxpath/`, runs both Tier III builds).
