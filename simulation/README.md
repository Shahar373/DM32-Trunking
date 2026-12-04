# Simulation

Host-side models for trunking work, so that no radio and no RF are needed. Architecture and results:
[research/11_SIMULATION_ARCHITECTURE.md](../research/11_SIMULATION_ARCHITECTURE.md),
[research/12_TIER3_VALIDATION.md](../research/12_TIER3_VALIDATION.md).

| Piece | Status |
|---|---|
| `t3gen.c`: a synthetic Tier III site (TSCC, payload channel, a conventional negative case, ground truth), built with upstream's own PDU encoders; made-up IDs and frequencies; deterministic per seed | done |
| `Makefile`: builds `t3gen`, writes a site to `build/sim/`, runs upstream's unmodified `t3ReplayTest` on it | done: `make sim` (17/17 checks, seeds 1-5) |
| Replay of authorised recordings (phase 2.2): `RFOUNDRY_T3_RECORDINGS=<manifest> make -C simulation replay`; recordings stay outside the repository | ready, no recording yet |
| `tools/dm32-t3-convert.py`: a decoder's CSV or text log (synthetic, or an authorised lab capture with its authorisation in the header) into such a site; a site back to CSV | done: fixtures and round trip tested; no real capture yet |
| `t3gen` options: `loss=` `crc=` (‰), `gap=S:D`, `reg=1`, `private=` `emerg=` `absolute=` (%), `foreign=` `cmxfid=` (‰), `bcast=` `altmask=` (‰), `late=` `noclear=` (%), `slot2=` (‰, TSCC slot-2 registration traffic), `nohdr=` (%, payload calls without a voice LC header); impairments on their own random stream | done |
| `t3sim.c`: the engine on a site, with an event trace (`--trace`), compared with `calls.tsv` (recall, false follows, hunts, sends) | done |
| `scenarios.txt` + `suite.sh`: 20 scenarios (7 for interoperability, research/26; traced to requirements in `requirements.tsv`) | done: all pass |
| `make soak`: 24 simulated hours, every impairment, ASan + UBSan | done: passes |
| [`vectors/`](vectors/README.md): independent ETSI vectors (no RadioFoundry code) checked against the engine | done: 539 vectors, 0 disagreements |
| `t3rec.h`: the site reader shared with `tests/simcore` (the radio core in the loop) | done |
| The call's voice LC over the air on the payload channel: two headers (`VLC`), the embedded LC on voice B-E (`"e"`, `"lcss"`), a terminator (`TLC`); `tests/simcore` reassembles it as a modem does, no ground truth injected (research/28 §6) | done |
| C_BCAST announcements the engine does not act on (`bcast=`) | done |
| C_BCAST adjacent sites, Vote Now, C_MOVE, a second TSCC in `t3gen` | next |
| A passive classifier for vendor CSBKs in recordings (phase 2.3) | open |

```sh
make sim                                   # vectors, upstream replay (seed 1, 180 s), scenario suite
make -C simulation SEED=7 SECONDS=600
make sim-soak                              # 24 h under sanitizers
build/sim/t3gen /tmp/site 3 600 loss=20 crc=50 && build/sim/t3sim /tmp/site/manifest.txt --trace /tmp/site/trace.jsonl
```

Upstream's recording format is described in `upstream/RadioFoundry/tests/host/t3ReplayTest.c` (lines 7-24).
