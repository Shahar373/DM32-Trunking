# 11 — Host simulation of the DMR engine: architecture and first infrastructure

Goal (ROADMAP 2.1): run upstream's DMR Tier III mobile-station engine (`core/dmr/trunk`, unmodified) on a PC, fed
by **synthetic** sites now and by **authorised lab recordings** later. Nothing in this setup touches a radio, transmits,
or holds data from a real system.

## 1. What already exists upstream, and what we add

| Piece | Where | Role here |
|---|---|---|
| The engine: `t3_ms` (hunt, camp, grants, follow, return), `t3_pdu` (encode/decode), `t3_sys`, `t3_plan` | `upstream/RadioFoundry/core/dmr/trunk` | the device under simulation, used unchanged |
| `t3ReplayTest`: feeds time-ordered recordings to `t3_ms` and checks camping, system code, Aloha, CSC, follows, late entry, other-network refusal, not-Tier-III channels | `upstream/RadioFoundry/tests/host/t3ReplayTest.c` | the acceptance check, used unchanged. Upstream skips it when `RFOUNDRY_T3_RECORDINGS` is unset |
| The recording format: one JSON object per line (`{"k":"b","dt":"CSBK","slot":1,"cc":1,"d":"<12 octets>","t":"<ISO 8601>"}`, and `{"k":"slc",…}` for short LCs), plus a manifest | described in `t3ReplayTest.c:7-24` | our interchange format |
| **`simulation/t3gen.c`** (new) | this repository | builds a synthetic Tier III site in that format |
| **`simulation/Makefile`** (new) | this repository | builds `t3gen`, writes a site, runs upstream's replay on it |

Using upstream's format and test, rather than a harness of our own, means a synthetic site and a real recording go
through **the same** loader and checks, so the two results can be compared directly.

```
             ┌──────────────── synthetic ────────────────┐      ┌──── authorised lab recording (later) ────┐
             │ simulation/t3gen  (seed, duration)         │      │ SDR + decoder, off-air, never committed  │
             │   uses core/dmr/trunk/t3_pdu encoders      │      │                                          │
             └──────────────┬─────────────────────────────┘      └──────────────┬───────────────────────────┘
                            ▼                                                   ▼
             manifest.txt + tscc.jsonl + payload.jsonl (+ conventional.jsonl, calls.tsv ground truth)
                            │  RFOUNDRY_T3_RECORDINGS=<manifest>
                            ▼
             upstream tests/host/t3ReplayTest  →  core/dmr/trunk/t3_ms (unmodified)  →  checks + counters
```

## 2. The synthetic site (`t3gen`)

Everything is built here, with the engine's own encoders (`t3_csbk_build`, `t3_sysparms_build`, `t3_crc_append`,
`t3_syscode_join`, `t3_fixed_lookup`). The identities and frequencies are made up: talkgroups 9001001-9001003,
sources 9100000-9100999, a model-small system code (NET 21, site 3), and MS receive 450.000 MHz + (LCN−1) × 12.5 kHz with
a 5 MHz split. The output is deterministic: the same seed gives the same bytes. Two runs of seed 5 gave the same SHA-256
(`8ba17240…`).

| Stream | Content |
|---|---|
| `tscc.jsonl` (LCN 1) | slot 1 every 60 ms: C_ALOHA (version 2, NRand_Wait 6, backoff 6, registration not required), or a TV_GRANT for a running call, repeated every ~1 s with the late-entry flag. C_SYS_Parms short LC every 240 ms, with the common slot counter |
| `payload.jsonl` (LCN 2) | the voice bursts of each call granted there, every 60 ms on the granted slot, then a P_CLEAR |
| `conventional.jsonl` | a 60 s conventional channel: voice and FID 0x10 CSBKs with good CRCs, nothing of Tier III (the negative case) |
| `manifest.txt` | `tscc`, `payload`, `plan`, `system`, `aloha`, `tg`, `lcn`, `payload_tg`, `negative`, in upstream's syntax |
| `calls.tsv` | the ground truth: every call's start, end, LCN, slot, talkgroup and source |

Calls start every 5-8 s, last 3-6 s (longer than TV_Inactive, 2.5 s, so the engine must hold them by their voice),
and alternate between LCN 2 (recorded) and LCN 3 (not recorded: the engine follows and then returns on inactivity).

## 3. Results (2026-12-03)

```sh
make sim                                 # seed 1, 180 s
make -C simulation SEED=7 SECONDS=600
```

| Seed / length | Calls generated | Followed (on LCN 2, with voice) | Grants seen | Hunts | Checks |
|---|---:|---|---:|---:|---|
| 1 / 180 s | 23 | 27 (12, 12) | 44 | 1 | **17/17 pass** |
| 2 / 600 s | — | 85 (38, 38) | 144 | 1 | 17/17 pass |
| 3 / 600 s | — | 82 (37, 37) | 137 | 1 | 17/17 pass |
| 4 / 600 s | — | 88 (39, 39) | 149 | 1 | 17/17 pass |
| 5 / 600 s | — | 84 (37, 37) | 144 | 1 | 17/17 pass |

The checks are upstream's: camped within 1.5 s; TSCC colour code confirmed; system code, Aloha parameters and
registration state as in the manifest; CSC valid; no foreign or unmapped PDUs; camped or following > 95 % of the time;
≥ 20 follows, all on the plan and to known talkgroups; calls on the recorded payload with voice; a single-talkgroup run
follows only that talkgroup and holds a call past TV_Inactive by its voice; a radio set for another network never
camps; and the conventional channel never camps.

There are more follows than calls because a call on LCN 3 (no recording) ends on inactivity while its grant is still
being repeated, so the engine follows it again on the next late-entry grant. A real MS on a real site would hear the
voice and stay. This shows the engine's late-entry handling, and is not an error.

The first version of the generator failed 3 of the 17 checks: the calls did not start on a 60 ms frame, so only one
grant was ever sent. Aligning call times to frames fixed it. That is a fault in the generator, not the engine.

## 4. Rules for data

- Synthetic sites are generated on demand into `build/sim/` (ignored by Git). They are never committed, because they
  are reproducible from the seed.
- Real recordings are used only from systems the owner is authorised to receive (a licensed lab, or a system whose
  operator agrees), and stay **outside the repository** (`research/captures/README.md`). They run with
  `RFOUNDRY_T3_RECORDINGS=<manifest> make -C simulation replay`.
- No vendor firmware, codec or device backup is part of the simulation. Voice content is not modelled: voice bursts
  carry only their type, slot and colour code.

## 5. Next steps (not done in this phase)

| Step | Purpose |
|---|---|
| Scenario options in `t3gen`: registration required, C_BCAST (channel frequencies, adjacent sites, Vote Now), C_MOVE, MBC grants with CG_AP, CRC errors, gaps longer than T_Nosig, a second TSCC | cover the engine's other receive paths with ground truth |
| An event trace (JSON lines of engine state and actions per record), compared with `calls.tsv` | per-call accuracy, not only counts |
| The same sites through the radio core (`radio_sm` + simulated modem, as `tests/rxonly` does) | the whole receive path, including the UI's view, with `RFOUNDRY_LAB_NO_RF=1` |
| Replay of an authorised lab recording | ROADMAP 2.2. The step that can move doc 04 rows to VERIFIED |

## 6. Status

| Item | Status |
|---|---|
| Synthetic generator, deterministic | VERIFIED (host) |
| Unmodified engine passes upstream's replay checks on synthetic sites | VERIFIED (host, 5 seeds) |
| In CI | VERIFIED: the host job ran `make sim` successfully on GitHub ([run](https://github.com/Shahar373/DM32-Trunking/actions/runs/47160937598)) |
| Real recordings | NOT DONE (none authorised yet) |
