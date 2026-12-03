# Simulation

Host-side models for trunking work, so that no radio and no RF are needed.

| Now (phase 0) | Upstream's simulated site and replay tests, run from the pinned tree: `make test` (see research/notes/0001) |
|---|---|
| Phase 2.1 | A harness here that builds upstream `core/dmr/trunk` against our own test drivers, without editing upstream |
| Phase 2.2 | Replay of recorded control channels: upstream's `t3ReplayTest` reads `RFOUNDRY_T3_RECORDINGS`, a directory outside the repository |
| Phase 2.3 | A passive classifier for vendor CSBKs in recordings |

Upstream's recording format is `tests/host/data/t3_site_tscc.jsonl` (one burst per line), and its
`tools/dmr_rx_sweep.py` and `tools/bench/` scripts are the reference.
