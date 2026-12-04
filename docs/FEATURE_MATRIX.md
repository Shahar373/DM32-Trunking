# Feature matrix: DM-32UV running RadioFoundry (lab RX-only image + owner's codec)

Updated 2026-12-03 in phase 8 (research/27). Upstream pin `a8941a69`. One row per feature, three kinds of
evidence kept apart: the **host** (builds, unit and simulation tests in this repository), the **radio** (the owner's
DM-32UV: tool, firmware-reported or observation, research/18 §1), and **on air** (an external instrument or an
authorised system). A blank or NOT RUN is never a pass.

Labels: VERIFIED / IMPLEMENTED_NOT_TESTED / PARTIAL / NOT_IMPLEMENTED / NOT_SUPPORTED (proprietary, out of scope) /
REMOVED (by the RX-only build) / NOT RUN / UNKNOWN.

## Platform

| Feature | Host | Radio | On air | Overall | Evidence |
|---|---|---|---|---|---|
| Install / restore kits (route A, `--keep-below`, recovery) | rehearsed on upstream's FakeRadio (tests, CI) | lab install 107/107, codec install 131/131, whole-flash PASS | — | **VERIFIED** (install); return to stock NOT RUN on the radio | research/16-18, 23 |
| Boot, debug link, data flash `852018`, factory calibration | builds | PASS | — | **VERIFIED** | research/18 §2 |
| Run-time memory (stacks, heap, watchdog) | static check fits | short baseline PASS, with and without codec | — | **VERIFIED (short)**; 1 h / 8 h NOT RUN | research/19 |
| Stable baseline locked (hashes) | `test_baseline.py` | the installed state | — | done | hardware/install-kit/BASELINE.md |

## Conventional

| Feature | Host | Radio | On air | Overall | Evidence |
|---|---|---|---|---|---|
| FM receive | upstream tests | PASS (observation) | — | **VERIFIED (owner)** | research/18 §2 |
| DMR Tier II receive (voice bursts, LC, CRC) | Tier II set 24/24 | 7 calls, 0 lost, 0 CRC errors | — | **VERIFIED (owner, firmware-reported)** | research/18 §3, §8 |
| AMBE+2 voice decode (owner's NRF-049 codec, `dm32-049`) | merge checked (`dm32-codec-check`) | 594 frames, 0 lost, 0 concealed; clear audio | — | **VERIFIED (owner)** | research/18 §8 |
| DMR data receive (SMS, GPS LC) | upstream host tests | NOT RUN | — | IMPLEMENTED_NOT_TESTED | |
| Basic / enhanced privacy | upstream host tests | NOT RUN (no key) | — | IMPLEMENTED_NOT_TESTED | |
| Any transmission (FM, DMR voice, data, emergency, CSBK) | the keying code is absent from the image (`check-no-rf`); 0 sends in every test | firmware TX counters 0 | **NOT RUN** (external RF, both bands) | **REMOVED** by construction; RX-only on air **NOT VERIFIED** | research/09, RF_MONITOR_PLAN |

## Trunking

| Feature | Host | Radio | On air | Overall | Evidence |
|---|---|---|---|---|---|
| ETSI Tier III listen-only: hunt, confirm TSCC, C_SYS_Parms, follow grants, return | ETSI vectors 539/0; 22 scenarios (research/26, `simulation/requirements.tsv`); 24 h soak; radio-core path | engine built (`t3.built 1`), TX not built; never staged | NOT RUN | IMPLEMENTED_NOT_TESTED | research/04, 12, 24 |
| ETSI Tier III registration, call set-up, short data, authentication (MS TX) | upstream host tests | not in the image | — | **REMOVED** (lab image); IMPLEMENTED_NOT_TESTED upstream | research/04 |
| Capacity Max, Open System Mode, listen-only | the ETSI path above; interop scenarios (research/26) | NOT RUN | NOT RUN | **NOT VERIFIED**: no claim until an authorised system test | research/13, 26 |
| Capacity Max, Open System Mode, registration and calls | — | — | — | **NOT VERIFIED**; needs TX, a licence and the operator | research/13 §2.2 |
| Capacity Max, Advantage Mode | — | — | — | **NOT_SUPPORTED** (Motorola proprietary signalling) | research/05, 13 |
| Capacity Plus, Linked Capacity Plus, Connect Plus | — | — | — | **NOT_SUPPORTED** (proprietary) | research/05 |
| Tier III System Manager: lab profile, records, validation | `dm32-t3-lab`, `dm32-t3-records`, `dm32-sysmgr` tests | NOT RUN (no write to the codeplug by this project) | — | PARTIAL (PC side, offline) | research/22 |
| Tier III System Manager on the radio: 8 profiles (create, edit, delete, select), listen only | `rx-only-sysmgr` variant (`CONFIG_T3_MGR`): `make test-sysmgr` (89 UI flows, records byte-identical to the PC tools, no TX bit) | **NOT RUN** (variant not flashed) | — | IMPLEMENTED_NOT_TESTED | research/27 §4, 28 §5 |
| System Manager editor: calculated plan with one control channel | host flows | **NOT RUN** | — | IMPLEMENTED_NOT_TESTED | research/28 §5 |
| System Manager editor: explicit channel tables, control candidates, sites, hidden fields | kept on save (overlay 0003); edited with the PC tools only; table-only plans refused on the radio | — | — | **NOT_IMPLEMENTED** on the radio (PC: PARTIAL) | research/28 §5 |
| Integrated image: RX-only System Manager + NRF-049 codec (owner merge) | `make sysmgr-package`, `dm32-sysmgr-prep.py` (slot identity, layout, rehearsals a-i offline) | **NOT RUN** (not flashed) | NOT RUN | IMPLEMENTED_NOT_TESTED; layout and no overlap VERIFIED by build | research/28 §1-4 |
| Upgrade / rollback kit (`hardware/sysmgr-kit`, `--keep-from 0xE8000`) | emulated radio: upgrade, interrupted, rollback, refusals, stock; static PS checks | **NOT RUN** | — | IMPLEMENTED_NOT_TESTED | research/28 §3-4 |
| Trunking monitor screen (state, channel, signal, counters, TX sent 0) | host renders, `t3mgrTest` | **NOT RUN** | — | IMPLEMENTED_NOT_TESTED | research/27 §4 |
| Receive path end to end (TSCC → grant → retune → voice → return) | `make test-simcore`: 14 runs, voice LC (header, embedded, terminator) over the simulated air, no ground-truth injection; 90-97 % voice decoded, 0 TX | engine never staged | NOT RUN | IMPLEMENTED_NOT_TESTED | research/27 §2, 28 §6 |
| Offline replay converter (synthetic and authorised lab captures) | `tools/dm32-t3-convert.py`, 12 tests | — | no real capture yet | IMPLEMENTED (offline) | research/27 §3 |
| Tier III monitor (read-only watcher, TX alarm) | tests on recorded views | 45 snapshots, no TX indicator (engine off) | — | IMPLEMENTED; on a live system NOT RUN | research/21 |
