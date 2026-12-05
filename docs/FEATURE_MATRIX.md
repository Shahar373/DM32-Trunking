# Feature matrix: DM-32UV running RadioFoundry (lab RX-only image + owner's codec)

Updated 2026-12-05 in phase 10.11 (research/29j; the radio runs Phase 10.3 `31278dd3`). Earlier: phase 10.9 (research/29i), phase 10 (research/29). The radio now runs the integrated Phase 9 image `af98e843` (System
Manager `bbcce04a` + NRF-049 codec); its results below are owner-reported (research/29 §1). Upstream pin `a8941a69`. One row per feature, three kinds of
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
| AMBE+2 voice decode (owner's NRF-049 codec, `dm32-049`) | merge checked (`dm32-codec-check`) | 594 frames, 0 lost, 0 concealed; clear audio. Phase 9 image: 2 calls, 48 bursts, 144 frames, 0 lost | — | **VERIFIED (owner)** | research/18 §8 |
| DMR data receive (SMS, GPS LC) | upstream host tests | NOT RUN | — | IMPLEMENTED_NOT_TESTED | |
| Basic / enhanced privacy | upstream host tests | NOT RUN (no key) | — | IMPLEMENTED_NOT_TESTED | |
| Any transmission (FM, DMR voice, data, emergency, CSBK) | the keying code is absent from the image (`check-no-rf`); 0 sends in every test | firmware TX counters 0 (Phase 9 image) | operator-reported PASS 14/14, measurement documentation limited | **REMOVED** by construction; RX-only on air **PARTIAL** (operator-reported, not independently documented) | research/09, 29 §1, RF_MONITOR_PLAN |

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
| Tier III System Manager on the radio: 8 profiles (create, edit, delete, select), listen only | `rx-only-sysmgr` variant (`CONFIG_T3_MGR`): `make test-sysmgr` (203 UI flows in two geometries, records byte-identical to the PC tools, no TX bit) | Phase 9 image: UI PASS, profile persistence tested by the owner | — | **VERIFIED (owner)** for Phase 9; Phase 10 IMPLEMENTED_NOT_TESTED | research/27 §4, 28 §5, 29 |
| System Manager editor: calculated plan with one control channel | host flows | Phase 9: UI PASS (owner) | — | **VERIFIED (owner)** | research/28 §5, 29 §1 |
| System Manager editor: explicit channel table (≤8 channels, ≤4 control, RX/TX/LCN/role/CC, TX unknown, add/edit/delete, duplicate LCN and band checks, table-only) | overlay 0004, `t3mgrTest`; PC `dm32-t3-profile.py` | **NOT RUN** | — | IMPLEMENTED_NOT_TESTED | research/29 §2 |
| System Manager: unknown fields and drafts (stored, never started) | overlay 0004 (`t3p_check_store` / `t3p_check`, control stored as candidate); PC tool | **NOT RUN** | — | IMPLEMENTED_NOT_TESTED | research/29 §3 |
| System Manager: sites (name, ID, enable, per-site channels; disabled site's channels not loaded) | overlay 0004 (editor and loader); PC tool | **NOT RUN** | — | IMPLEMENTED_NOT_TESTED | research/29 §4 |
| System Manager: Listen reaches HUNT during a scan, dual watch or a codeplug reload; why the engine is Off (monitor, debug link `t3_mgr`) | overlay 0007, `radioCoreTestT3m` (real service, loader and radio core; fails without the fix), `t3mgrTest`, `t3ViewTestMgr` | **NOT RUN** (Phase 10.3 on the radio: Listen stays Off, owner's report) | — | IMPLEMENTED_NOT_TESTED | research/29d |
| System Manager: a profile with no ID (Own ID "Radio's ID", radio has no DMR ID) shows No ID and Listen says so instead of starting; the start requirement is kept | overlay 0008, `radioCoreTestT3m` (builtin codeplug, radio ID 0: the radio's exact signature; lab identity reaches HUNT), `t3mgrTest`, `t3ViewTestMgr` | **NOT RUN** (the owner's Off is this cause: `t3.own_id=0`, `dmr.own_id=0`) | — | IMPLEMENTED_NOT_TESTED | research/29d §12 |
| Tier III receive diagnostics: the modem's CRC flag against the standard check per control burst, failure residual classes, repeats, RSSI while hunting (debug link `t3_rx_diag`) | overlay 0009 and 0010 (no residual value, no burst kept), `radioCoreTestT3m` (A-P matrix), `t3ViewTestMgr`, `tools/dmr-crc-ref.py` | **NOT RUN** (Phase 10.3: every CSBK fails its CRC; 2026-12-05 the modem's own flag fails at the same rate, cause not determined) | — | IMPLEMENTED_NOT_TESTED | research/29e |
| Independent synthetic ETSI TSCC (CRC, BPTC, Golay, CACH, short LC, BS sync, 4FSK IQ loop) and a 27-case differential corpus | `tools/dmr-tscc-synth.py`, `tests/tools/test_tscc_synth.py` (against the firmware's decoders) | **NOT RUN** (no transmission; bench needs approval) | — | IMPLEMENTED_NOT_TESTED | research/29e §18, research/29f |
| Offline 4FSK analyzer (symbol levels, offset, deviation, clock drift, sync by sign and exact, slot type, BPTC, CRC class, BER against known vectors; adaptive and fixed slicers) | `tools/dmr-4fsk-analyze.py`, `tests/tools/test_4fsk_analyze.py` | **NOT RUN** on a capture (synthetic signals only) | — | IMPLEMENTED_NOT_TESTED | research/29h §10 |
| Tier III receive lab toolkit: synthetic signals, offline verification, read-only counter collection, before/after comparison, acceptance criteria, approval-gated bench plan (Python and PowerShell 5.1) | `tools/dm32-lab.py`, `hardware/lab-kit/`, `tests/tools/test_dm32_lab.py`, Windows CI | **NOT RUN** on the radio (bench needs approval) | — | IMPLEMENTED_NOT_TESTED | research/29g |
| DMR modem receive counters (debug link `dmr_rx`: slot ticks, bursts framed, receptions begun and lost, burst kinds, each modem check failed, queue overflow; profile B only, `CONFIG_DMR_RX_STATS`) | overlay 0011, `hrc7000DmrTestRxStats`, `dmrRxViewTest` (on and off, privacy), cross-board builds 0 warnings | **NOT RUN** (profile B not installed) | — | IMPLEMENTED_NOT_TESTED | research/29i §4, docs/diagnostic-protocol.md |
| Versioned diagnostics (`t3m.diag=5`, core `lab_no_rf`); lab collector records section availability, falls back to the full walk, refuses comparisons across a counter reset (AC9), fails an image with `lab_no_rf=0` (AC7) | overlay 0011, `t3ViewTest`, `test_dm32_lab.py` (19), Windows CI | **NOT RUN** | — | IMPLEMENTED_NOT_TESTED | research/29i §5 |
| Signal-generator reference gate (`dm32-lab.py reference`: CRC ≥ 99%, offset, deviation, outer/inner, MER) | `test_dm32_lab.py`, Windows CI | recorded bench reference: **NOT_READY** (93.37% CRC, −3911.1 Hz) | — | IMPLEMENTED_NOT_TESTED | research/29i §2 |
| Phase 10.9 images: profile A (RX-only System Manager, 454,392 B) and B (+ `dmr_rx`, ARS and LRRP off, 449,620 B), patches 0007–0011 | reproducible (two clean builds identical), `check-no-rf.sh` PASS, 0 warnings, stack fits | **NOT RUN** (not installed) | — | IMPLEMENTED_NOT_TESTED | research/29i §6 |
| Phase 10.9 update kit (`hardware/sysmgr-p109-kit`, **PROPOSED**: refuses to write while the manifest says PROPOSED; 111 sectors, rollback to Phase 10.3, recovery to Phase 10) | `test_sysmgr_p109_prep.py` (rehearsals a–n, both profiles), Windows CI negative controls | **NOT RUN** (not approved) | — | IMPLEMENTED_NOT_TESTED | research/29i §9 |
| Frequency diagnostics, read only (debug link `freq_diag`: the modem's AF phase range raw and decoded, the RF chip's status and AFC words raw, a validity verdict, counts only, no Hz; profile C only, `CONFIG_FREQ_DIAG`) | overlay 0012, `freqDiagTest`, `freqDiagViewTest` (on and off), `test_patch_0012_guard.py` (no write, TX or tune call), cross-board builds 0 warnings | **NOT RUN** (profile C not installed) | — | IMPLEMENTED_NOT_TESTED | research/29j §4, docs/diagnostic-protocol.md |
| Phase 10.11 images: A 454,472 B, B 449,700 B, C `rx-only-freqdiag` 451,608 B (B + `freq_diag`), patches 0007–0012 | reproducible (`fw-variants --repro`), `check-no-rf.sh` PASS, 0 warnings, stack fits | **NOT RUN** (not installed; no kit) | — | IMPLEMENTED_NOT_TESTED | research/29j §5 |
| Offline frequency-diagnostic model and calibration fit (SIMULATED datasets; same verdict rules as the firmware; two-carrier ppm/bias split) | `tools/dm32-freqdiag-model.py`, `test_freqdiag_model.py` (15) | — (offline only) | — | **VERIFIED (host)** | research/29j §6 |
| RX-only software AFC (temporary RX correction, separate from the user trim and factory calibration) | design only (`docs/afc-architecture.md`) | — | — | NOT_IMPLEMENTED | docs/afc-architecture.md |
| PC profile tool: JSON/CSV import-export, validation, fields, records, read-back, compare, limits | `tests/tools/test_t3_profile.py`; byte-identical to the radio's encoder (`check_records.py --roundtrip`, 5 profiles) | — (offline only) | — | **VERIFIED (host)** | research/29 §6 |
| Integrated image: RX-only System Manager + NRF-049 codec (owner merge) | `dm32-sysmgr-prep.py`, layout and no overlap by build | merged `af98e843` installed; program flash verification PASS; DMR audio 144 frames, 0 lost | operator-reported PASS (see transmission) | **VERIFIED (owner)** | research/28 §1-4, 29 §1 |
| Upgrade kit Phase 9 (`hardware/sysmgr-kit`, `--keep-from 0xE8000`) | emulated radio rehearsals | upgrade done by the owner, flash verify PASS; rollback NOT RUN on the radio | — | **VERIFIED (upgrade)**; rollback IMPLEMENTED_NOT_TESTED | research/28 §3-4, 29 §1 |
| Phase 10 update plan (`dm32-sysmgr-update-prep.py`, `SYSMGR_UPDATE_MANIFEST.txt`, `--keep-from 0x7A000`, rollback to `af98e843`) | rehearsals a-i on the emulated radio, synthetic codec | **NOT RUN** | — | IMPLEMENTED_NOT_TESTED | docs/sysmgr-update-plan.md, research/29 §8, 29a |
| Phase 10 Windows update kit (`hardware/sysmgr-update-kit`: prep, readiness, install, progmem verify, rollback, runtime with heap and stack, approval helper) | Windows PowerShell 5.1 CI against the emulated radio: success and failure paths, malformed approvals, missing files, wrong hashes, interrupted update and rollback | update done by the owner (`4bbc68e9`): full progmem verify, profile preservation and runtime PASS (owner's report); rollback NOT RUN on the radio; FULL RF after the update pending | — | **VERIFIED (update)**; rollback IMPLEMENTED_NOT_TESTED | research/29a, 29c §1 |
| Phase 10.3 Windows update kit (`hardware/sysmgr-p103-kit`: `--keep-from 0x7B000`, 111 sectors, primary rollback to `4bbc68e9`, secondary recovery to `af98e843`, FULL-RF-only approval) | rehearsals a-n; Windows PowerShell 5.1 CI against the emulated radio (interrupted update, rollback and recovery) | **NOT RUN** (flashing not approved) | — | IMPLEMENTED_NOT_TESTED | research/29c |
| Profiles across the rollback: disabled site's channels parked (class 0x80, overlay 0005), `compat` check, read-only export | `t3mgrTest` "Rollback:" flows, `test_t3_profile.py`, `test_t3_export.py`, Windows CI | **NOT RUN** | — | IMPLEMENTED_NOT_TESTED | docs/sysmgr-profile-migration.md, research/29a |
| Trunking monitor screen (state, channel, signal, counters, TX sent 0) | host renders, `t3mgrTest` | Phase 9 screen shown on the radio (UI PASS); never on a live trunked system | NOT RUN | PARTIAL: screen VERIFIED (owner), live data NOT RUN | research/27 §4, 29 §1 |
| Phase 10 monitor rows (profile, CSBK CRC ok/bad, grants/followed, unmapped, returns, hunts, other systems, RX-only) | `t3mgrTest` flows on simulated counters; talkgroup only, no subscriber IDs | **NOT RUN** (Phase 10 not flashed) | NOT RUN | IMPLEMENTED_NOT_TESTED (simulated) | research/29 §5 |
| Receive path end to end (TSCC → grant → retune → voice → return) | `make test-simcore`: 14 runs, voice LC (header, embedded, terminator) over the simulated air, no ground-truth injection; 90-97 % voice decoded, 0 TX | engine never staged | NOT RUN | IMPLEMENTED_NOT_TESTED | research/27 §2, 28 §6 |
| Offline replay converter (synthetic and authorised lab captures) | `tools/dm32-t3-convert.py`, 12 tests | — | no real capture yet | IMPLEMENTED (offline) | research/27 §3 |
| Tier III monitor (read-only watcher, TX alarm) | tests on recorded views | 45 snapshots, no TX indicator (engine off) | — | IMPLEMENTED; on a live system NOT RUN | research/21 |
