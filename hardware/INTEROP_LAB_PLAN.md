# Interoperability lab plan: ETSI Tier III and Capacity Max (Open System Mode), listen only, authorised systems only

**Status: PLAN. Nothing here has been run.** It extends hardware/TIER3_LAB_PLAN.md (one synthetic or lab Tier III
source) to the requirement IDs of research/13 and research/26, and to a Capacity Max system. 2026-12-03, upstream pin
`a8941a69`.

What this plan can show at most: the radio **follows** an authorised system's calls without transmitting. It can never
show registration, call set-up or anything else that needs a transmitter (CMX-T01..T08). The lab image has no Tier III
transmit path (`t3.tx_built=0`) and this plan adds none. **No claim of Capacity Max compatibility is made before stage
4 below passes on an authorised Capacity Max system, and then only for the rows that passed, in listen-only mode.**

## 0. Before anything: the codec image's own RF verification

The radio now runs the codec image (`658c180f…`, research/18 §8). Its external RF verification is **pending**. It
comes first, before any interoperability stage:

| Step | Command (owner's PC) | Pass |
|---|---|---|
| 0.1 | `Record-Dm32RfTest.ps1` (both bands, every attempt; hardware/RF_MONITOR_PLAN.md) | "RESULT: all 14 attempts PASS against an instrument (VHF and UHF; …; firmware TX counters 0)" |
| 0.2 | `Test-Dm32CodecRuntime.ps1 -Expect codec -PttUe` | "RESULT: all checks PASS (-Expect codec, codec=dm32-049; …)" |
| 0.3 | `Measure-Dm32Runtime.ps1 -Repeat 6 -IntervalSeconds 600` (1 h) | research/25 §4 |

Any FAIL: radio off; `Restore-Dm32RxOnly.ps1`; stop.

## 1. Prerequisites (all, or do not start)

| ID | Prerequisite | From | Status |
|---|---|---|---|
| CMX-A01 | A system the owner is allowed to monitor for tests: a licensed ETSI Tier III lab system, or a Capacity Max system in **Open System Mode** | system owner | UNKNOWN |
| CMX-A02 | Talkgroups to follow, provisioned; whether unregistered listeners see grants (research/26 §8 q7) | administrator | UNKNOWN |
| CMX-A03 | Authentication key: **not needed** (no transmission) | — | n/a |
| CMX-A04 | Licence to transmit: **not needed**; the radio does not transmit | — | n/a |
| CMX-A05 | DMRA IOP test list: only if a formal IOP run is the goal; this plan is not one | DMRA | not public |
| L1 | Written authorisation (who operates the system, licence or exemption, frequencies, place) in the lab profile's `"authorisation"` | owner | — |
| L2 | The system's parameters (research/26 §8 questions 1-4, 6): mode, FIDs, CRC masks or RAS, channel plan, system code, colour code, talkgroups | operator | — |
| L3 | Stage 0 passed in the same week | owner | — |
| L4 | The RF monitor of RF_MONITOR_PLAN.md runs on the radio's frequencies through every stage | owner | — |

## 2. Configuration, offline

1. Write the system as a lab profile, and the plan with `tools/dm32-sysmgr.py` (one or more systems):
   `py tools\dm32-sysmgr.py check lab-plan.json` must end with "RESULT: plan OK: … listen-only yes".
2. `py tools\dm32-t3-lab.py --profile system.json --stage` prints the staging command (RAM only, `--no-start`, options
   with listen only 0x01). `--codeplug` prints the Codeplug Editor values, with the transmit flags clear.
3. If the system was entered in the codeplug: read the records back and run
   `py tools\dm32-sysmgr.py diff lab-plan.json --readback readback.json`. It must report identical and listen-only yes.

## 3. Stages

Each stage gives evidence for named requirement IDs. A row passes only with its evidence recorded; a stage not run is
NOT RUN, never PASS.

| Stage | What | Requirements | Pass | Evidence |
|---|---|---|---|---|
| 1. Recording | An authorised off-air recording of the TSCC and one payload channel, in upstream's replay format (`tests/host/t3ReplayTest.c` lines 7-24), stored outside Git (research/captures/README.md). How upstream made its own recordings is UNKNOWN here; a converter from an external SDR decoder is **NOT_IMPLEMENTED** | answers L2 | the manifest and SHA-256 noted in research/notes | the note |
| 2. Replay on the host | `RFOUNDRY_T3_RECORDINGS=<manifest> make -C simulation replay`, `t3sim` against the operator's call list where one exists | R01, R02, R03, R04, R07, R08, R11, R12, R15 | camped on the TSCC; CRC failures by PDU type explained (R08); every granted followed talkgroup followed; 0 false follows; FID 0x10 counted in `foreign` | replay output, saved |
| 3. Staged on the radio, listen only | TIER3_LAB_PLAN.md §3 steps 1-9 with `Watch-Dm32Tier3.ps1` running the whole time | R01-R06, R10, R14 | as TIER3_LAB_PLAN §4: hunt → camped → follow → return; `sent 0`, `ra_tries 0`, `tx_built 0` throughout; audio heard on followed calls; nothing on the RF monitor | watcher CSV and snapshots, RF monitor log |
| 4. Capacity Max Open System Mode | stages 1-3 on an authorised Capacity Max system in Open System Mode | as 2 and 3, plus R13 recorded as NOT_SUPPORTED if the site is in Advantage Mode | as 2 and 3 | as 2 and 3 |
| 5. Multisite (if the system has adjacent sites) | stage 3 while moving between sites, or with the operator switching the TSCC | R09 | hunt and camp on the new site; no follow lost beyond the hunt time | as 3 |

## 4. Stop rules (any one, at once: radio off)

- Any line on the RF monitor while the radio should be silent, or any of `t3.sent`, `t3.ra_tries`, diag `tx`, `rf`,
  `ok`, `call.tx_calls` above 0, or `t3.tx_built` 1.
- A crash record, a reset, `uo` above 0, an audio task free stack under 512 B, a heap least free under 2,048 B.
- The operator asks to stop, or the authorisation's frequencies, place or time no longer match.
- The profile or plan fails `dm32-sysmgr.py check`, or a read-back is not listen-only.

## 5. What a pass means

- Stage 2: the engine decodes and follows **this** system's recording on the host. Not on-air evidence.
- Stage 3: the DM-32UV follows **this** system listen-only. Rows R01-R06, R10 and R14 may move to VERIFIED (owner,
  listen-only, that system) in research/13 and research/26. Nothing else may.
- Stage 4: the same for a Capacity Max system in Open System Mode, in listen-only mode. Even then the feature matrix
  says "Capacity Max Open System Mode: listen-only following VERIFIED on <system>, <date>". Registration and calls stay
  NOT VERIFIED; Advantage Mode stays NOT_SUPPORTED.
