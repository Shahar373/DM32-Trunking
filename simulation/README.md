# Simulation

Host-side models for trunking work, so that no radio and no RF are needed. Architecture and results:
[research/11_SIMULATION_ARCHITECTURE.md](../research/11_SIMULATION_ARCHITECTURE.md).

| Piece | Status |
|---|---|
| `t3gen.c`: a synthetic Tier III site (TSCC, payload channel, a conventional negative case, ground truth), built with upstream's own PDU encoders; made-up IDs and frequencies; deterministic per seed | done |
| `Makefile`: builds `t3gen`, writes a site to `build/sim/`, runs upstream's unmodified `t3ReplayTest` on it | done: `make sim` (17/17 checks, seeds 1-5) |
| Replay of authorised recordings (phase 2.2): `RFOUNDRY_T3_RECORDINGS=<manifest> make -C simulation replay`; recordings stay outside the repository | ready, no recording yet |
| More scenarios (registration, C_BCAST, C_MOVE, MBC grants, CRC errors, T_Nosig gaps), an event trace against the ground truth, the radio core in the loop | next |
| A passive classifier for vendor CSBKs in recordings (phase 2.3) | open |

```sh
make sim                                   # seed 1, 180 s
make -C simulation SEED=7 SECONDS=600
```

Upstream's recording format is described in `upstream/RadioFoundry/tests/host/t3ReplayTest.c` (lines 7-24).
