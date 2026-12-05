<!-- SPDX-License-Identifier: MIT -->

# Phase 10.12: DMR receive integrity, burst classification and standards compliance

Date: 2026-12-05. Overlay: `rx-only-sysmgr` 0001–0013 on RadioFoundry `a8941a69` (unmodified), overlay HEAD
`9f02e67b`. Installed on the radio: Phase 10.3 (`31278dd3`). Nothing in this phase was flashed, transmitted, tuned,
configured or run against a live network. The Pluto and the AFC work are frozen. No hardware experiment was run.

This report covers both Phase 10.12 briefs: the receive-failure investigation (§2–§8) and the revised brief's
findings F01–F05 (§A–§H). Related: [29e](29e_PHASE10_5_CONTROL_CHANNEL_INVESTIGATION.md) §13–§16 (the field
counters), [29f](29f_PHASE10_6_SDRTRUNK_DIFFERENTIAL_ANALYSIS.md), [29h](29h_PHASE10_8_HRC7000_DEEP_INVESTIGATION.md)
(chip configuration), [29i](29i_PHASE10_9_INTEGRATED_DIAGNOSTICS.md), [29j](29j_PHASE10_11_FREQUENCY_DIAGNOSTICS.md)
(the lab result), [corpus](data/p1012-rx-corpus/README.md), [diagnostic protocol](../docs/diagnostic-protocol.md).

## 1. Summary

| Item | Result |
|---|---|
| Finding register F01–F05 | F01 **confirmed**, fixed. F02 **confirmed** (the key mixes categories), resolved by new keys, not by redefining `t3.csbk`. F03 **confirmed** in source, diagnostic classification added. F04 **confirmed** as a limitation (two-block MBCs only), safe, plus one counter defect fixed. F05 **partly confirmed**: two classes were missing, added. §A |
| Receive path audited end to end (FD6818 → HR_C7000 → driver → glue → call layer → tap → engine) | done, §3 |
| Independent synthetic corpus, 32 scenarios, 7 layers | `tools/dmr-rx-corpus.py`, VERIFIED (host); replayed through the radio core (`make test-rxpath`): 32/32 |
| BPTC(196,96) / Golay(20,8) conformance against an independent encoder | every single error, two errors in a row, 2×2 squares, 1,089 heavy patterns, every Golay pattern ≤ 4 errors: VERIFIED (host), §E |
| Patch 0013 | counter corrections (F01, F04 site 9) and diagnostic classes (F02, F03, F05) only; nothing accepted that was not before. Host VERIFIED, IMPLEMENTED_NOT_TESTED on hardware, §F |
| Root cause of the field CRC failures | **not established**. No host defect explains them. Ranked hypotheses, §8 |
| Corrections to earlier inferences | 29e §15.2 "the chip fails ≥ 98%" (counter scope too narrow, §4.3); the 62% slot ratio is occupancy, not success (§G) |

The negative result is the main result: with standard ETSI input, every software layer from the driver boundary to
the state machine does what the standard and the spec say, in both Tier III builds. What failed in the field failed
before the octets reached software, or the field signal was not what the standard describes. Patch 0013 makes the
counters say what they are documented to say; it fixes no reception.

## A. Finding register

| ID | Claim (as received) | Verdict | Evidence | Action |
|---|---|---|---|---|
| F01 | `t3_udt_parse()` returns false for a CRC failure, an unsupported format and an unsupported opcode, and `udt_rx()` counts every false as `crc_bad` | **CONFIRMED** | `t3_pdu.c:480` returns false for a CRC failure (mask 0xCCCC), DPF ≠ 0, SAP ≠ 0 and an opcode other than UDTHD/UDTHU/DGNAHD; pre-0013 `udt_rx` did `crc_bad++` on any false. Reproduced: corpus `data_header_mask` (20 good DPF 2 headers → `t3.crc_bad` 18); `t3MsTest` `test_udt_header_cases`: 4 FAIL on the pre-0013 engine (`build/p1012-evidence/t3MsTest-engine-2278f977.txt`) | fixed, §F.1 |
| F02 | `t3.crc_bad`/`t3.csbk` do not say which category they count | **CONFIRMED** for `t3.csbk`: it counts CRC-valid CSBKs **and** CRC-valid MBC headers after the engine's filters, before parsing | `t3_ms.c:2496` `csbk += good` runs for both data types and before `t3_csbk_parse`; `test_csbk_categories` | `t3.csbk` **kept as is** (not redefined); five new `t3rx.pdu_*` keys and `t3m.diag` 7 give the four categories, §C |
| F03 | USBD (data type 11) becomes `HRC7000_KIND_NONE` | **CONFIRMED** in source | `hrc7000_dmr.c:107` maps every data type > 0xA to KIND_NONE; `:808` counts it as `unusable` and drops it. The core would pass a USBD burst to the data hook (`dmr_call.c:1278`, `docs/spec/dmr-data.md`), so on this modem the generic spec's USBD path is never reached | `dmrrx.usbd`, `dt_reserved`, `rc` count the classes; **no** acceptance change; reception of USBD NOT_SUPPORTED on this driver, §D |
| F04 | MBC handling is not general | **CONFIRMED** as a limitation: two-block MBCs (header + last block) and the FID 0x08 three-block grant only | `t3_ms.c:2436–2492`; `test_csbk_categories` incl. a standard three-block MBC (not taken) | no new MBC support (out of scope, unsafe without real captures); site 9 counter defect fixed, §B |
| F05 | `dmrrx`/`t3rx` do not distinguish the failure classes | **PARTLY CONFIRMED**: per-check hardware failures, queue overflow and software CRC were already distinct (patch 0011, 0009); semantic rejection, complete PDU and unsupported burst type were not | §C table | added `t3rx.pdu_rejected`, `pdu_mbc_done`, `dmrrx.usbd/dt_reserved/rc` |

A related defect of the same class as F01 was found while testing F04 (**site 9**): an MBC whose last block passed
its CRC but whose channel definition does not parse (LB/opcode mismatch, CdefType ≠ 0) counted as `crc_bad`.
Confirmed by `test_csbk_categories` (FAIL on both earlier engines, `…-engine-c831a500.txt`), fixed in 0013.

## B. F04: MBC conformance

ETSI TS 102 361-1 §7.4 / §7.4.1 (as cited in the brief): an MBC is a header, zero or more intermediate blocks and a
last block (LB = 1); the header carries its own CRC (mask 0xAAAA); the last block's CRC covers the continuation
blocks, unmasked. The project spec (`docs/spec/dmr-trunking.md` §3) states the same rule.

| Rule | Engine (0013) | Test | Verdict |
|---|---|---|---|
| Header CRC, mask 0xAAAA | `t3_crc_ok(d, T3_CRC_MASK_MBC_HDR)` | `a whole MBC`, `a failed header` | conforms |
| Header opens a per-slot reassembly | `ms->mbc[si]` per slot | `slots interleaved` (TS1 header, TS2 CSBK, TS1 last block) | conforms |
| Last block CRC unmasked over the continuation | checked alone, mask 0: equals the rule **only** when there is one continuation | `a whole MBC` | conforms for two blocks |
| Intermediate blocks | not supported (except FID 0x08 grant: `t3_fid08_pd_cdef_parse` checks both continuations as a whole) | `a three-block standard MBC is not taken`: `crc_bad +1`, `orphan +1`, nothing taken | **NOT_SUPPORTED**, rejected safely |
| Missing continuation / timeout (`MBC_GAP_MS` 130 ms) | header closed; a late block is an orphan | `a header, its continuation late` | conforms |
| Continuation with no header | dropped, `pdu_mbc_orphan` | `a continuation alone` | conforms |
| Duplicate block | the first closes the reassembly; the repeat is an orphan | `a duplicate continuation` | conforms (no double delivery) |
| Header failed | continuation is an orphan, never taken | `a failed header` | conforms |
| Unsupported PDU (CdefType ≠ 0) | not taken; **was** `crc_bad`, now `pdu_rejected` | `an unsupported CdefType` | fixed (site 9) |
| Incomplete message accepted | never: `crc_taken` 0 in every case, `done`/`learned` unchanged | all cases | conforms |

An n-block MBC is not taken, and its intermediate block counts as a CRC failure (it is checked as if it were a last
block). This is documented in the spec §6.2 and not changed: changing it means implementing general reassembly,
which needs real captures of the standard multi-block layouts and is outside this phase. Independent sources agree
on the two-block equivalence (§H). No CRC requirement was weakened.

## C. F02/F05: counter semantics

The four categories the brief names, on a profile B/C image (`t3m.diag` 7):

| Category | Derivation |
|---|---|
| valid single CSBK bursts | `t3.csbk − t3rx.pdu_mbc_hdr` |
| CRC-valid control headers (CSBK + MBC header) | `t3.csbk` (unchanged meaning) |
| successfully parsed messages | `t3.csbk − t3rx.pdu_unknown` (a parsed CSBK for another system is still parsed) |
| complete accepted PDUs | parsed single CSBKs + `t3rx.pdu_mbc_done` |

The classes the brief asks for, and where each is counted:

| Class | Counter | Layer | Since |
|---|---|---|---|
| CRC-16 failure (modem) | `dmrrx.err_crc16` | driver, per burst | 0011 |
| Golay failure (modem) | `dmrrx.err_golay` | driver | 0011 |
| other modem integrity failures | `dmrrx.err_crc8 err_qr err_cs err_rs err_block` | driver | 0011 |
| unsupported burst type | `dmrrx.unusable`, split by `usbd dt_reserved rc` | driver | 0011 / **0013** |
| software CRC failure | `t3rx.crc_bad` (before filters), `t3.crc_bad` (after) | radio core / engine | 0009 / upstream |
| software validation failure (residual class) | `t3rx.res_*` | radio core | 0009 |
| semantic rejection | `t3rx.pdu_rejected`, `pdu_unknown`, `pdu_mbc_orphan` | engine | **0013** |
| queue overflow | `dmrrx.overflow` (driver ring), `call evq=` (call queue) | driver / call layer | 0011 / upstream |
| complete valid PDU | `t3rx.pdu_mbc_done` + parsed single CSBKs | engine | **0013** |

Patch 0011 audit (before adding counters): its `dmrrx.err_*` count the raw RX_TYPE_INFO bits b24–b30 per burst, any
kind; `crc_bad` is `!crc_ok` (b26 or b29) of any kind; `unusable` is counted before every other filter. Nothing in
0011 was double counted or mis-scoped; it lacked only the split of `unusable`. The new driver counters are tested
with **simulated** RX_TYPE_INFO values (`hrc7000DmrTest` `test_rx_stats`): they test how the driver reads the
register, not what the modem reports on air.

Before and after 0013, per counter:

| Counter | Before | After |
|---|---|---|
| `t3.crc_bad` | CRC failures + good non-UDT data headers (F01) + good MBCs that don't parse (site 9) | failed integrity checks only, plus the n-block intermediate block (documented) |
| `t3.csbk` | CRC-valid CSBK + MBC header | the same (not redefined) |
| `t3rx.pdu_*` | — | new (profiles B/C) |
| `dmrrx.usbd dt_reserved rc` | — | new (profiles B/C); each also in `unusable` |
| `t3m.diag` | 6 | 7 |

## D. F03: USBD through the stack

| Layer | Behavior | File |
|---|---|---|
| HAL | `DMR_BURST_USBD = 0xB` defined | `hal/hal_dmr_modem.h:40` |
| HR_C7000 driver decode | data type 0xB → `HRC7000_KIND_NONE` (as are 0xC–0xF and the RC sync) | `hrc7000_dmr.c:107` |
| driver delivery | KIND_NONE → `rx_unusable++`, no event | `hrc7000_dmr.c:808` |
| event queue, glue, call layer, data hook | never reached on this modem | `dmr_call.c:1278` would take it |
| diagnostics (0013) | `dmrrx.usbd` (data sync, type 11), `dt_reserved` (12–15), `rc` | driver, profiles B/C |

Classification: USBD is a **standard type the driver does not support** (not malformed, not a hardware limitation
shown by evidence). Whether the HR_C7000 decodes the USBD FEC at all is unknown: its programming guide calls data
types 11–15 custom types on the transmit side. A non-zero `dmrrx.usbd` on air would say only that the modem
framed such a burst. Reception of USBD stays NOT_SUPPORTED; nothing claims otherwise.

## E. BPTC(196,96) and Golay(20,8) conformance

The firmware's software decoders (`core/dmr/fec/dmrFec.c`, used by the tap's soft path and the reference harness)
against bursts built by `tools/dmr-tscc-synth.py` (shares no code with the firmware), in
`tests/tools/test_tscc_synth.py` (`AgainstFirmware`, `tscc_ref.c`). The live path does not change: the chip decodes
the FEC on air; these tests check the software decoder and the standard's guarantees.

| Class | Patterns | Required | Result |
|---|---|---|---|
| clean | 1 | payload, 0 corrected, CRC ok | pass |
| every single error | 196 positions | corrected (R(3), outside the matrix: 0 corrected) | pass |
| two errors in one row | 39 | corrected by the columns | pass |
| 2×2 squares (beyond a product of d=3 codes) | 9 | never silently "corrected" to a wrong payload that passes the CRC | pass |
| heavy random damage, 4–39 errors | 1,080 | a wrong payload never passes the CSBK CRC | pass (637 of 1,089 reported uncorrectable, 300 decoded back to the original) |
| Golay(20,8): ≤ 3 errors | all 1,351 patterns (CC 1, CSBK) + 600 on three other CC/DT pairs | corrected | pass |
| Golay: 4 errors | all 4,845 patterns | detected (d = 8) | pass, none miscorrected |
| Golay: 5–20 errors | 640 | never read as the type sent | pass (423 detected, 217 read as another type) |
| malformed: USBD / reserved data types | dt 11, 12, 15 | FEC-clean at this layer; refused by driver/engine | pass (refusal tested in `hrc7000DmrTest`) |
| malformed: wrong mask, all-ones | 2 | CSBK CRC fails | pass |

ETSI Annex B published example vectors were not available in the repository; the independent encoder is built from
the standard's text (B.1.1, B.3.1) and its own self-checks (Golay minimum distance 8, CRC-16/GSM check value).

## F. Patch 0013

`firmware/patches/rx-only-sysmgr/0013-Tier-III-and-DMR-receive-count-integrity-failures-ap.patch`, 17 files. Guard:
`tests/tools/test_patch_0013_guard.py` (allowed files; exactly two `crc_bad++` removed; every engine line added is
a counter under `CONFIG_DMR_RX_STATS` or the standard check; no control flow added; nothing names the
accept-invalid-CRC option, a TX call or a tune).

### F.1 Corrections

| # | Location | Original | Expected (contract) | Test failing before / passing after | Compatibility | Flash / RAM |
|---|---|---|---|---|---|---|
| 1 | `t3_ms.c:2385` `udt_rx` (F01) | any header `t3_udt_parse` refused → `crc_bad++` | `t3_ms.h`: "with a bad CRC"; 361-1 B.3.12 (mask 0xCCCC) | `test_data_header_crc`, `test_udt_header_cases` (4 FAIL on `2278f977`), `rxPathTest data_header_mask` | `t3.crc_bad` lower on channels with packet data; nothing accepted differently | +28 B / 0 (all profiles) |
| 2 | `t3_ms.c:2482` cdef parse failure (site 9, F04) | `crc_bad++` | the same; the CRC passed | `test_csbk_categories` "an unsupported CdefType" (FAIL on `2278f977` and `c831a500`) | `t3.crc_bad` lower; not taken, as before | 0 B in A (one increment dropped, stats only in B/C) |

### F.2 Diagnostic additions (profiles B/C only, `CONFIG_DMR_RX_STATS`)

| Addition | Contract | Test | Compatibility |
|---|---|---|---|
| `t3rx.pdu_mbc_hdr unknown rejected mbc_done mbc_orphan` | §C | `t3MsTestRxStats` `test_csbk_categories`; `t3ViewTestMgrRx` | new keys; `t3m.diag` 7; old keys unchanged |
| `dmrrx.usbd dt_reserved rc` | §D, 361-1 data types | `hrc7000DmrTestRxStats` (simulated register values); `dmrRxViewTest` (widest values fit one reply) | new keys after `overflow`; old order unchanged |

Readers: `tools/dm32-lab.py` keeps the new keys and treats them as monotonic within an epoch
(`test_burst_and_pdu_classes_are_kept`). No new key carries an address, payload, frequency or residual value.

## G. Historical conclusions reevaluated

The field numbers (29e §15.1, owner-reported, Phase 10.3 image): `crc` +1235 over 61.091 s, `t3.crc_bad` +1203 over
63.932 s, `C` +1180, `D` +76, `t3.csbk` 0, `ov` 0.

| Statement | Kind | Status after this phase |
|---|---|---|
| Not one CSBK or MBC header passed the software CRC in ~64 s (`t3.csbk` 0) | fact (counter) | holds; F02 does not change it: `t3.csbk` counts CRC-valid bursts, so 0 means 0 passed |
| No burst was lost in the driver queue (`ov` 0) | fact | holds |
| The chip's flag failed at ~20/s, the software check at ~19/s | fact (rates) | holds; windows differ, compare rates only |
| ≥ 98% of control bursts failed in the chip | inference | **withdrawn**: `crc` also counts idle, LC and voice failures (§4.3) |
| ≥ 89% of control bursts failed in the software check | inference | holds as a lower bound; F01/site 9 can at most move ≤ 76 data-header events, and the field showed 0 good CSBKs anyway |
| `C + D` is 62% of the theoretical 33.3 bursts/s | arithmetic | **not a success rate**: slots go to sync loss, retunes (the hunt retunes every 700 ms) and other types. Not used for any conclusion |
| BER | — | not inferred: aggregate burst counters give no bit error rate |
| The failure is before software (chip or signal) | inference | holds (R2, R8, corpus 32/32, FEC conformance) |
| Software CRC, masks, parser or queue cause it | hypothesis | closed for standard input |

## H. External references (clean room)

Read 2026-12-05, prose only: issue pages, PR description pages, project documentation and README files. No source
file, diff or commit was opened; no code was copied. GPL projects are cited for their published claims only.

| Source | License | Claim | Used for |
|---|---|---|---|
| sdrtrunk issue 1787, PR 1796 | GPL (project) | a Capacity Max system in Advantage mode looked like it used RAS or non-standard CRC initial values; sdrtrunk added auto-detection of alternate CSBK CRC masks (in another PR, not read). PR 1796 itself is call-state handling (opcode 33), not CRC | hypothesis 2 (§8) gains weight; **not** a reason to change acceptance: the brief and this project forbid it |
| GopherTrunk DMR MBC reference | Apache-2.0 | MBC = header + continuations, LB on the last; per-block BPTC; no off-air capture validates the last-block CRC convention; orphans discarded; 8-block and 1 s limits | agrees with §B; confirms the n-block rule is unverified in public tools too |
| dmrgo `layer2` (pkg.go.dev) | MIT | documents MMDVMHost's behavior: continuation checked as an unmasked CRC over its own 80 bits; ETSI §7.4.0 puts one CRC in the last block; the two agree only for one continuation. USBD accepted by its builder; MMDVMHost discards it | independent agreement with §B and §D |
| DSD-FME README | ISC notice | no claim on MBC, USBD or CRC | — |
| dsd-neo README | GPL-3.0+ | decodes DMR Tier III and Capacity Max; no claim on MBC, USBD or CRC handling | — |

## 2. Recovered research, Phases 10.3–10.11

The repository holds **no raw field logs**: `research/captures/` has only its README. Every field number below is an
owner-reported table transcribed into a report (29e §15, 29j §2), not a log.

| # | Conclusion | Phase | Kind | Still holds? |
|---|---|---|---|---|
| R1 | Listen on Phase 10.3 hunts; `t3.csbk` 0, `t3.crc_bad` rising, `ov` 0, TX 0 | 10.5 (29e §15) | field reading, owner-reported | yes |
| R2 | Software CRC (H1) and event queue (H6) not the cause | 10.5 (29e §16) | inference from counters | yes; strengthened by the 10.11 lab and this phase's corpus |
| R3 | The chip fails ≥ 98% of control bursts | 10.5 (29e §15.2) | inference | **corrected** (§G) |
| R4 | The firmware CSBK encoder/decoder agrees with an independent ETSI generator | 10.5e | host test | yes, extended by §E |
| R5 | SDRTrunk's 98.32% "PASSED" is not a strict CRC measure | 10.6 (29f §4) | clean-room summary | yes |
| R6 | HR_C7000 RX configuration reviewed; RX RAM octet order assumed air order | 10.8 (29h) | source review | yes; octet order indirectly supported by R8 |
| R7 | Center offset, deviation, DC filtering open; non-standard CRC open, demoted | 10.8 (29h §14) | hypotheses | open; re-ranked §8 |
| R8 | Generator corrected by +3911 Hz: 502–503 CSBK, 0–1 CRC errors, HUNT → CAMPED | 10.11 (29j §2) | lab reading, synthetic ETSI TSCC | yes. The strongest evidence of the program |
| R9 | At the generator's nominal frequency: 0 ticks, no sync | 10.11 | lab reading | yes |
| R10 | The generator, 3911 Hz low, is the prime suspect of the lab offset | 10.11 | hypothesis | yes |

## 3. Receive pipeline

```
 antenna ─▶ FD6818 (RF, synthesizer, IF) ─▶ HR_C7000 (4FSK demod, sync, slot type Golay, BPTC, CRC-16 flag)
                                                    │ RX_TYPE_INFO 0x390 (dt, cc, sync, error bits b24-b30)
                                                    │ RX RAM 0x4B0 (12 octets, copied as is)
   ── system interrupt (PIC 29) ───────────────────┼─────────────────────────────────────────────────────────
 hrc7000_dmr.c rx_burst  decode:84  [crc_ok = !(b26|b29)]  rx_crc_err++
        │ filters: TX without listen, unusable (dt > 0xA, RC: 0013 splits it), lock_ts (off under Tier III)
        ▼ ev_alloc (ring 24, 23 usable; full → ev_overflow++, burst lost)  rx_csbk++ / rx_data++
        ▼ soft_stage (196 soft values if a combiner is held and the flag failed)
   ── dmr task ─────────────────────────────────────────────────────────────────────────────────────────────
 hrc7000_dmr_pop → dmrSoftCombTake (may replace octets, never crc_ok)
        ▼ dmr_call.c on_event → call queue 8 (full → evq_drops++)
   ── radio task ───────────────────────────────────────────────────────────────────────────────────────────
 dmr_call.c rx_burst: transmitting → rx_in_tx; other CC → rx_cc_dropped; then the Tier III tap
        ▼ radio_sm.c t3_tap → t3_rx_diag (counts before the engine's filters; recomputes the CRC)
        ▼ t3_ms_rx: settle 60 ms, data type, CC, C_AHOY slot → UDT (data header)
        │        → MBC continuation (header within 130 ms) → software CRC (crc_ok is NOT passed in)
        ▼ t3_csbk_parse → vendor FID / unknown opcode (ignored; pdu_unknown) / deliver → on_tscc
        ▼ C_ALOHA, authorized syscode → confirm() → CAMPED; T_Nosig 5 s → enter_hunt → HUNT
```

| Function | Where |
|---|---|
| Sync, data type, slot type Golay, BPTC, CRC-16 / Golay error bits | HR_C7000 (hardware) |
| Color-code filter | the chip (`LOCAL_CC`) and again the call layer and the engine |
| CRC acceptance | software only, the engine (`t3_crc_ok`); the chip flag is diagnostic for Tier III |
| Soft combining | dmr task; changes octets, never the verdict |
| Message filtering (FID, opcode, syscode) | engine |
| State | engine (`confirm`, `enter_hunt`, `t3_ms_poll`) |

## 4. Counter semantics and rejection paths

### 4.1 Counters

| Shown as | Scope / condition | Same failed CSBK? |
|---|---|---|
| `dmrrx.bursts` | every deframe, before every filter (profiles B/C) | yes |
| `dmrrx.err_*` | raw error bits, any kind | yes (b26 and/or b29) |
| `diag` `u` / `dmrrx.unusable` (+ `usbd dt_reserved rc`) | sync type ≠ 2 or dt > 0xA | no |
| **`diag` `crc`** / `dmrrx.crc_bad` | `!crc_ok` for **any** kind, counted before the queue | yes |
| **`diag` `C`** / `dmrrx.csbk` | CSBK, MBC header **and continuation**, good or bad, after the queue | yes, unless the queue overflowed |
| `diag` `D` / `dmrrx.data` | PI header, data header, rate 1/2, 3/4, 1 data | no |
| `diag` `ov` / `dmrrx.overflow` | driver ring full | the burst is lost after `crc` counted |
| `call evq=` | call queue full | lost after the chip counters |
| `t3.ticks`, `t3rx.ticks` (same value) | cumulative slot ticks since `dmr_call_init`, not reset by an engine start | n/a |
| `t3rx.bursts/csbk/…`, `chip_*`, `crc_*`, `res_*` | at the tap, before the settle filter, reset at engine start | yes |
| `t3rx.pdu_*` (0013) | engine, after its filters | no (good CRC only) |
| **`t3.crc_bad`** | engine, after settle, CC and slot filters | yes, site 8 |
| `t3.csbk` | good CSBK **or good MBC header** | no |
| `t3.crc_taken` | failed but taken (Accept invalid CRC); off in every lab image | only with the option |

### 4.2 The `t3.crc_bad` sites (0013 line numbers)

| Site | Line | Unit | Meaning |
|---|---|---|---|
| 1–5 | 1267, 2272, 2296, 2333, 2348 | one per UDT message | the UDT's block CRC failed |
| 6 | 2388 | per data header | only a failed CRC (mask 0xCCCC); before 0013 any refused header (F01) |
| 7 | 2459 | per FID 0x08 PD grant | the combined check over two continuations failed, or one is missing (a parse failure there is not separated; left as is) |
| 8 | 2473 | per burst | a failed CSBK, MBC header or single continuation (an n-block intermediate block lands here) |
| — | 2482 | per MBC | before 0013 a parse failure after a good CRC (site 9); now `pdu_rejected` |

### 4.3 Questions the first brief names

- **One failed CSBK increments several counters.** Yes: `crc`, `C`, `soft t`, and on profiles B/C `dmrrx.bursts`,
  `dmrrx.err_crc16`, `t3rx.csbk/chip_bad/crc_bad` and one `res_*`, then `t3.crc_bad`.
- **Double counting within one counter.** None found. Not confirmed: whether the chip can raise `SYS_DEFRAME` twice
  for one burst.
- **Hardware or software CRC.** Both, independently. The engine never reads the chip's flag.
- **Denominators differ.** `crc` counts every kind; `C` counts continuations; `t3.csbk` counts MBC headers.
- **Correction to 29e §15.2.** `crc` − `D` is not a lower bound on control failures. The engine's own count gives
  ≥ 1127 control failures in the software check over 63.9 s (at most 76 data-header events), ≥ 89% of `C` after
  rate normalization.

## 5. Standards traceability

Sources: ETSI TS 102 361-1, -3, -4 (public), the CRC catalogue's CRC-16/GSM, and this project's own encoders.

| Item | Standard | Firmware | Verified by |
|---|---|---|---|
| Burst 264 bits: 98 info, 10 slot type, 48 sync, 10 slot type, 98 info | 361-1 §4.2, §9.1 | the chip | corpus reference receiver; lab R8 |
| BS data sync 0xDFF57D75DF5D | 361-1 Table 9.2 | the chip | corpus known answers |
| Slot type: CC(4) + DT(4), Golay(20,8), dmin 8 | 361-1 §9.3.3, B.3.1 | the chip | §E (≤ 3 corrected, 4 detected) |
| BPTC(196,96), interleave, row/column Hamming | 361-1 B.1.1 | the chip; software decoder `dmrFec.c` | §E; corpus |
| Data types incl. USBD (11) and reserved (12–15) | 361-1 Table 6.12, §8.2.3, §9.3.6 | driver: KIND_NONE, counted by class (0013) | `hrc7000DmrTest` (simulated) |
| Bit and octet order of the 12 octets | 361-1 §9.1, MSB first | copied as is from RX RAM | lab R8; corpus `iface_*` |
| CRC-CCITT, inverted, XOR mask: CSBK 0xA5A5, MBC header 0xAAAA, data header 0xCCCC | 361-1 B.3.12 | `t3_crc_ok` | CRC-16/GSM 0xCE3C; corpus `crc_*`; `tscc_ref.c` |
| MBC: header, intermediate blocks, last block CRC over the continuation | 361-1 §7.4, §7.4.1 | two blocks; FID 0x08 three-block grant | §B |
| UDT header: DPF 0, SAP 0, UDTHD/UDTHU/DGNAHD | 361-4 (UDT) | `t3_udt_parse` | `test_udt_header_cases` |
| Timeslots, color code | 361-1 §5, §9.3.3 | both slots; chip + core + engine | corpus |
| C_ALOHA, syscode, versions; unknown opcodes; manufacturer FIDs | 361-4 §7.1.1; 361-1 §9.3.13 | `t3_csbk_parse`, `on_tscc` | corpus; `test_csbk_categories` |
| Vendor-proprietary CRC or access-controlled (RAS-like) messages | outside the standard | **NOT_SUPPORTED by design**: rejected as CRC failures | corpus `crc_keyed_xor` |
| Accept invalid CRC | per channel, default off | off; `crc_taken == 0` in every scenario | `rxPathTest`, `t3MsTest` |

No CRC, RAS or authentication bypass was added or tested as a path to acceptance.

## 6. Synthetic corpus and failure isolation

### 6.1 Corpus

| Set | Tool / file | Content |
|---|---|---|
| receive corpus, 32 scenarios, 7 layers | `tools/dmr-rx-corpus.py` → `research/data/p1012-rx-corpus/` | valid, FEC, sync, CRC conventions, distortion, interface faults, messages, CC, timing |
| FEC conformance | `tests/tools/test_tscc_synth.py` (generated at run time, seeds fixed) | §E |
| UDT header cases | `t3MsTest` `test_udt_header_cases` | supported; DPF 2; opcode 0x3E; SAP 1; bad CRC |
| PDU categories and MBC | `t3MsTest` `test_csbk_categories` | 12 cases, §B |
| burst classes | `hrc7000DmrTest` `test_rx_stats` | USBD, dt 12, dt 15, RC sync, no sync type (simulated register values) |

Everything is SYNTHETIC, deterministic, with invented identities. Nothing was received on air.

| Group | Scenarios | First failing layer (reference) | Engine expected and observed |
|---|---|---|---|
| valid | `valid_aloha_ts1/ts2/both_slots/versions` | none | camps, `crc_bad` 0 |
| fec | `fec_correctable`, `slot_type_3_errors` / `fec_uncorrectable` / `slot_type_overload` | none / L3 / L2 | camps / hunts / nothing counted |
| sync | `sync_4_errors` / `sync_lost` | none / L1 | camps / nothing reaches software |
| CRC convention | `crc_no_mask/not_inverted/swapped/mbc_mask/keyed_xor` | L4 | hunts; residual class as named |
| distortion | `payload_scattered/systematic`, `field_signature_mix` | L3 | hunts / camps on one good Aloha |
| interface | `iface_bit_reversed/byte_swapped_pairs/shift_one_octet` / `iface_truncated` | L6 / L5 | hunts, `chip_ok_crc_bad` > 0 / `t3rx.short` > 0 |
| messages | `unknown_opcode`, `vendor_fid`, `vendor_between_alohas`, `foreign_system`, `data_header_mask` | none | as §5 |
| color code, timing | `other_cc`, `duplicates`, `intermittent`, `signal_loss`, `loss_and_return` | none | rules hold |

### 6.2 Reproducible failures

| ID | Input | Expected | Actual before 0013 | Layer | Fixed by |
|---|---|---|---|---|---|
| F01 | `data_header_mask`: 20 good DPF 2 headers | `t3.crc_bad` 0 | 18 (`t3rx.crc_ok` 20) | L7 counter | 0013 #1 |
| F01 | good header: DPF 2 / opcode 0x3E / SAP 1 | `crc_bad` +0 | +1 each | L7 counter | 0013 #1 |
| site 9 | good MBC, CdefType ≠ 0 | `crc_bad` +0, not taken | +1, not taken | L7 counter | 0013 #2 |

All are counter defects: nothing was accepted wrongly before or after. The field failure is not reproduced on the
host. What the host cannot model: the FD6818 and HR_C7000 analog path, the chip's sync threshold, the field
transmitter.

## 7. Size and memory

`tools/fw-variants.sh --repro` (csky-elf GCC 14.2.0, `build/fw-variants-p1012b`), against Phase 10.11
(`build/fw-variants-p1011`):

| Profile | Flash 10.11 | Flash 10.12 (0013) | Δ | RAM 10.11 | RAM 10.12 | Δ | Warnings | `check-no-rf` | Stack | `.bin` repro |
|---|---|---|---|---|---|---|---|---|---|---|
| A `rx-only-sysmgr` | 454,472 | 454,500 | +28 B | 153,080 | 153,080 | 0 | 0 | PASS | every task fits (least free: idle, 120 B) | identical `5c4b4367…` |
| B `rx-only-diag` | 449,700 | 450,092 | +392 B | 152,904 | 153,048 | +144 B | 0 | PASS | every task fits | identical `cc80a580…` |
| C `rx-only-freqdiag` | 451,608 | 452,000 | +392 B | 152,960 | 153,104 | +144 B | 0 | PASS | every task fits | identical `a32273f6…` |

Limits: flash 880 KB (A 50.44%, B 49.95%, C 50.16%), RAM 211,456 B (72.4% at most). The flashed `.bin` and the
stripped ELF are identical between the two repro builds; the ELF and map differ by build path, as in 10.11. Profile A
carries only the two counter corrections (+28 B: the `t3_crc_ok` call in `udt_rx`; site 9 is one dropped increment).
Profiles B/C add the classes, behind the existing `CONFIG_DMR_RX_STATS`: +364 B code, +144 B RAM (five engine counters,
the view's five, three driver and three HAL fields, alignment). No TX path, calibration, tuning or acceptance rule
changed (`check-no-rf`, guard test). No image was installed; the installation kits are unchanged.

## 8. Ranked hypotheses for the field failure (none confirmed)

Evidence that rules things out: R8 (the same radio and software path decode an independent ETSI TSCC with 1 CRC error
in 503) and this phase's corpus and FEC conformance (no software layer fails standard input).

| Rank | Hypothesis | For | Against | Test that decides |
|---|---|---|---|---|
| 1 | **Field signal off-center by about one symbol step** (offset ~0.6–1.3 kHz, or deviation) | sync survives while ~all CRCs fail; R8 works when centered; R9 shows 3.9 kHz kills sync | no frequency measurement of the field transmitter | measure the TSCC carrier and deviation with a calibrated receiver (receive only) |
| 2 | **Non-standard or access-controlled CRC on the field system** (RAS, alternate CRC initial value) | sdrtrunk 1787 reports exactly this on a Capacity Max system in Advantage mode (§H); a constant residual passes SDRTrunk's repeat heuristic (R5) | soft combining changed 202 payloads in 61 s, which a pure CRC convention would not need; the chip's BPTC/Golay bits are not separated on the 10.3 image | profile B `t3rx.res_same` / `res_*` and `dmrrx.err_golay` against `err_crc16` on the field signal. Even if confirmed: **NOT_SUPPORTED**, no bypass |
| 3 | Multipath, simulcast or adjacent-channel interference | field only | −41 dBm is strong | a second receiver at the same spot |
| 4 | DC content of real payloads with an AF high-pass | real traffic differs from the generator's | R8 decoded | profile C `freq_diag` on the field signal |
| 5 | Chip-to-software interface fault | — | R8; the field shows the chip failing too | `t3rx.chip_ok_crc_bad` |
| 6 | Software CRC, masks, parser, queue, state machine, FEC decoders | — | R2, R4, R8, corpus 32/32, §E; F01/site 9 too small and counter-only | closed for standard input |

## 9. Regression

Run on overlay 9f02e67b (Patch 0013), logs `build/p1012b-reg-*.log`. Every target exited 0.

| Target | Result |
|---|---|
| fw-variants A/B/C (`--repro`) | exit 0; `.bin` and stripped ELF identical across the two builds of each profile |
| make check | repo: ok |
| test (upstream host suite) | passed |
| test-tier2 | 24 tests, 0 failed |
| test-rxonly | upstream suite on the overlay: PASSED |
| test-rxpath | 32 scenarios, 0 failed; 34 checks, 0 failures |
| test-simcore | every scenario PASS (late entry: recall 1.000, 0 false) |
| test-sysmgr | all passed |
| test-tools | OK (1 skipped: needs a Windows host) |
| sim | all scenarios passed |
| overlay host suite | passed |

## 10. Diagnostic schema

The overlay's keys are versioned by `t3m.diag` (5: 0011, 6: 0012, 7: 0013); `view` stays upstream's. A reader keys
its parsing on `t3m.diag`, treats a missing section as "not built", never as zero, and records availability
(`dm32-lab.py collect`). Version 7 adds keys only; no key changed meaning (F02 was handled by new keys, not by
redefining `t3.csbk`). Privacy: counts, states, flags and dBm only. No raw frame, address, identity, syscode, residual
value or authentication material is exposed; the lab collector also filters such keys if a debug tool serves them.

## 11. HOST_VERIFIED and HARDWARE_NOT_VERIFIED

| HOST_VERIFIED | HARDWARE_NOT_VERIFIED |
|---|---|
| receive path and counter audit (source) | any claim about the field signal |
| F01, site 9 reproduced, fixed, negative controls on two earlier engines | patch 0013 on the radio; profiles A/B/C with 0013 |
| four counter categories and MBC rules (`t3MsTestRxStats`) | the chip's sync threshold and its b24–b30 semantics per kind |
| driver class counters with **simulated** RX_TYPE_INFO | whether the HR_C7000 frames or FEC-decodes USBD on air |
| BPTC/Golay conformance of the software decoder | the chip's own BPTC behavior on uncorrectable bursts |
| 32/32 corpus scenarios, TX on and off; no TX in any test | whether the chip can deframe one burst twice |
| builds A/B/C reproducible, `check-no-rf` | standard n-block MBC layouts on a real system |

## 12. GO / NO-GO

| Decision | Verdict |
|---|---|
| Merge patch 0013 into the overlay queue | **GO** (host verified; counters and diagnostics only) |
| Install any new image (A/B/C with 0013) | **NO-GO** in this phase: no reviewed kit; the 10.9 kit stays PROPOSED and untouched |
| Future isolated lab validation, receive only, calibrated (validation plan V1/V2, profile B or C with 0013) | **GO to plan**, with the preconditions of `docs/hardware-validation-freqdiag.md` §0 and a separate approval |
| Field measurement of the TSCC carrier and deviation (receive only, no radio change) | **GO to plan** as the first test of hypothesis 1 |
| General n-block MBC support | **NO-GO** until real captures of standard layouts exist |
| USBD reception on the HR_C7000 | **NO-GO** (unsupported; no evidence) |
| Claiming the field CRC failure is resolved | **NO-GO**: not reproduced, not fixed |
| CRC/RAS/authentication bypass, AFC, Pluto changes, TX, live-network testing | **NO-GO** |
