# 04 — ETSI TS 102 361-4 (DMR Tier III) traceability: RadioFoundry MS engine

Upstream: RadioFoundry `a8941a69`, `core/dmr/trunk/` (paths relative to `upstream/RadioFoundry`). Clause numbers are
the ones upstream's code and `docs/spec/dmr-trunking.md` cite. That spec does not name the TS 102 361-4 version it
follows. The matrix maps upstream's clause references to code and tests. Section 6 records a check of those references
against the standard's text (2026-12-03): the latest TS 102 361-4 is **V1.12.1 (2023-07)**, and the rows below carry
that check's corrections (marked "V1.12.1:"). Upstream follows a version **newer than V1.8.1** (it cites 6.6.2.6
Ambient Listening, which V1.8.1 lacks); which one exactly is **UNKNOWN** (V1.9.1 to V1.11.1 were not read).

## 1. Status labels used here

| Label | Meaning in this matrix |
|---|---|
| VERIFIED | the host test that exercises the item ran and passed **on a real over-the-air recording** (2026-12-03, this project's container) |
| IMPLEMENTED_NOT_TESTED | code exists, upstream's host unit tests (simulated bursts) ran and passed here, but it was **never checked on air** or against real infrastructure |
| PARTIAL | part of the clause is implemented; the missing part is named |
| NOT_IMPLEMENTED | not in the code |
| UNKNOWN | not determinable from the repository |

**Tests run here** (`tools/upstream-host-tests.sh t3`, 2026-12-03, exit 0):

| Test | Result |
|---|---|
| t3PduTest | 1253 checks, 0 failures |
| t3MsTest | 34,398 checks, 0 failures |
| t3AccessTest | 8678 checks, 0 failures |
| t3SiteTest | 11 checks, 0 failures. Recording: 1001 records, CACH 1001 ok / 0 bad, short LC 249 ok / 1 bad |
| t3CodeplugTest | all passed |
| t3ViewTest | 0 failures |
| t3ReplayTest | **skipped**: needs `RFOUNDRY_T3_RECORDINGS`, recordings kept outside upstream's repository |
| radioCoreTest (`test_t3_*`) | not run in this pass (part of `tools/upstream-host-tests.sh all`) |

**On-air evidence in the repository:**
- `docs/feature-matrix.md:67-70`: `dmr_trunk`, `dmr_trunk_tx`, `dmr_trunk_supl`, `dmr_trunk_gw` are "not recorded" on
  every board, the DM-32UV included. No HIL result exists for Tier III.
- The one recording, `tests/host/data/t3_site_tscc.jsonl`: about 30 s of a TSCC, no voice, from upstream's SDR bench.
  "The site is the rig's" (`test_t3_site.py:8`). What generated it is not documented, so whether it is independent of
  this code is UNKNOWN. VERIFIED below means "passes on this recording", nothing more.
- Claims outside the test records, not counted as VERIFIED: power save measured on a DM-1701
  (`hardware-dm1701.md:700-702`); reverse-channel cease heard on a DM-1701 (`:806`); the FID 0x08 grant "observed on
  air" (`dmr-trunking.md:504`).

## 2. Matrix (mobile station side)

| TS 102 361-4 | Item | Code | Host tests | Status |
|---|---|---|---|---|
| 6.1 (V1.12.1: "Basic Structure", only in part), 6.3.2, Annex D | TSCC hunt: candidate list, 700 ms dwell, only an Aloha confirms | `t3_ms.c` hunt_next 207, enter_hunt 264, confirm 1715, on_tscc 1969-1985 | t3MsTest hunt/settle/nosig; t3SiteTest camps ≤ 1 s | **VERIFIED** (recording) |
| 6.3.2.2.2 | TSCC authorisation: model, NET, site list, PAR | `t3_sys.c` t3_authorize 54; `t3_ms.c` authorized 1675 | t3PduTest; t3SiteTest system code | **VERIFIED** (recording) |
| 6.3.2.2.2 (V1.12.1: 6.3.2.2.1 fits better) | Another system or another FID heard | `t3_ms.c` heard_other 1688, heard_fid 1698, slc 2529-2540 | t3MsTest; radioCoreTest | IMPLEMENTED_NOT_TESTED |
| Annex A | T_Nosig, retention | `t3_ms.c` poll 2629ff | t3MsTest | IMPLEMENTED_NOT_TESTED. V1.12.1 Annex A: T_Nosig 1-15 s, no default; upstream's 5 s (`t3_ms.h:71`) is in range |
| 7.1.2 | C_SYS_Parms / P_SYS_Parms short LC, CSC | `t3_pdu.c` 440/454; `t3_ms.c` 2500 | t3PduTest; t3MsTest; t3SiteTest (249 decoded) | **VERIFIED** (recording) |
| 5.3.2 | Composite TSCC lent to a call | `t3_ms.c` 2507-2522, 2616 | t3AccessTest composite | IMPLEMENTED_NOT_TESTED |
| 6.2 | Random access: AT, mask, service function, NRand_Wait, backoff, NRand, TRand_TC | `t3_ms.c` permitted 773, ra_slot 931, 2581, 2590; `t3_sys.c` 79/91/103 | t3AccessTest | **PARTIAL**: no late veto when the slot turns busy (`dmr-trunking.md:846`); the C7000 sends CSBKs untested on air (`modem-hrc7000.md:1188`) |
| 6.3.2.3 (V1.12.1: only in part), 6.7.1.3, 6.7.1.7 | Adjacent sites, Vote Now, signal level, leaving a weak TSCC | `t3_ms.c` 1812-1950 | t3MsTest | IMPLEMENTED_NOT_TESTED |
| 6.4.3 (V1.12.1: "Action on Confirmation of a TSCC", only in part), 6.4.4 | Registration (system, talkgroups, TATTSI list); accepted/refused/denied; SYS_AREA | `t3_ms.c` 597-626, 807, 989, 999, 1438; `t3_sys.c` 37 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| ~~6.4.4~~ **6.4.6** (V1.12.1) | De-registration | `t3_ms.c` 3054 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.5 | Mass registration | `t3_ms.c` 241, 2701-2706 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.7 | Power save | `t3_ms.c` 539-572 | t3AccessTest; radioCoreTest | **PARTIAL**: on the DM-32UV the receiver is not switched off (no `rx_sleep_dmr`, `dmr-trunking.md:848`) |
| 6.4.8 | Authentication (RC4 response; MS challenges TSCC) | `t3_sys.c` 109; `t3_ms.c` 1472-1616 | t3PduTest (standard's table 6.15/6.16 vectors); t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.9, 6.4.10 | Stun, revive, kill | `t3_ms.c` 1582-1605, 2750, 2755 | t3AccessTest; radioCoreTest | IMPLEMENTED_NOT_TESTED |
| 6.4.11 | IP connection advice | `t3_ms.c` 1394, 807 | t3AccessTest | **PARTIAL**: deleting an address is not sent (`dmr-trunking.md:565-566`) |
| 6.4.12 (V1.12.1: its title does not cover the talkgroup check) | Radio check, talkgroup check | `t3_ms.c` 1563-1565, 1617-1621 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.13 | Supplementary user data (SUPLI) | `t3_ms.c` 1316, 2284, 423 (`CONFIG_DMR_TRUNK_SUPL`) | t3AccessTest; t3CodeplugTest | IMPLEMENTED_NOT_TESTED |
| 6.4.14.3 (V1.12.1: "Procedures for MS De-key") | Payload interrupt; ending an ALS call | `t3_ms.c` 2917 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.15.2 (V1.12.1: restructured since V1.8.1) | Interrupted talker ceases | `dmr-modem.md:337-344` | none found | **PARTIAL**: not on split-channel radios that can't listen between bursts (`dmr-trunking.md:849`) |
| 6.5, 6.6.4 | UDT short data send/receive | `t3_pdu.c` 463-530; `t3_ms.c` 2817, 1294, 2379, 2323 | t3PduTest; t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.5 | UDT polling | `t3_ms.c` 2878, 1337 | t3AccessTest; t3CodeplugTest | IMPLEMENTED_NOT_TESTED |
| 6.6.2.2.3, 6.6.4.2 (V1.12.1: 6.6.2.2.3 is "Initiating a Multi-part Voice Call Service", only in part for gateways; 6.6.4.2 does not match CLI, which is in 4.6) | Gateways (PSTNI…), CLI | `t3_ms.c` 1209-1255 (`CONFIG_DMR_TRUNK_GW`) | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.1, 6.6.2.2 | Group and individual voice: request, grant, cancel, P_MAINT | `t3_ms.c` 2760, 365, 485, 435, 2977, 3011 | t3AccessTest; t3MsTest | IMPLEMENTED_NOT_TESTED |
| 6.6.1.7 | Broadcast / all-call | `t3_ms.c` 313, 319 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.2.4.1 | Late entry, re-grant hold | `t3_ms.c` 379-382, 411 | t3MsTest | IMPLEMENTED_NOT_TESTED |
| 6.6.1.2.2, 6.6.2.3 (V1.12.1: both only in part; 6.6.1.4 "Called Party (MS) Answering Mechanism" fits better) | Answers to C_AHOY/P_AHOY (OACSU, FOACSU, selective clear) | `t3_ms.c` 1535-1673, 1091, 2787, 2792 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.2.3.2 | Payload channel: P_CLEAR, P_MAINT, P_PROTECT, TV_Inactive | `t3_ms.c` 2047-2154, 577 | t3MsTest; synthetic replay (doc 11) | **PARTIAL**: a P_CLEAR during own TX is missed (`dmr-trunking.md:850`). V1.12.1 Annex A: TV_Inactive 0-20 s, no default; upstream's 2.5 s is in range |
| 6.6.2.6 (not in V1.8.1; in V1.12.1) | Ambient listening | `t3_ms.c` 1632-1641, 460-469, 2894 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.3 | Packet data: PD/TD grants, IPI | `t3_ms.c` 2852, 2866, 388-397 | t3AccessTest | **PARTIAL**: single slot, single item only; end-to-end IP SMS unverified (`dmr-trunking.md:504-508`) |
| 6.6.3 (non-standard) | FID 0x08 PD_GRANT with two continuations | `t3_pdu.c` 101-104, 397; `t3_ms.c` 2436-2455 | t3AccessTest | IMPLEMENTED_NOT_TESTED (proprietary FID, see doc 05) |
| 6.6.6 | Status, status poll, emergency 126/124 | `t3_ms.c` 2797, 1119; `radio_sm.c` 4424 | t3AccessTest; t3MsTest | IMPLEMENTED_NOT_TESTED |
| 6.6.7 | Call diversion | `t3_ms.c` 2940-2956, 1364, 2263 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.8 | DGNA | `t3_ms.c` 2200, 352 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.9, 6.6.10 | Duplex voice and packet data | decoded only (`t3_pdu.c` 135-138); never followed; duplex check answered 0x16 | t3PduTest | **NOT_IMPLEMENTED** ("not planned: the radios are simplex") |
| 7.1.1.1.3, D.1.2 | C_MOVE | `t3_ms.c` 1768 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| Annex C | Channel plans: learned, table, fixed formula | `t3_plan.c` 13-58; `t3_ms.c` 141, 163 | t3PduTest; t3MsTest; t3AccessTest | IMPLEMENTED_NOT_TESTED |
| C.1.1.4, 7.1.1.1.2 | CdefParms block; learning from Chan_Freq | `t3_pdu.c` 360, 412; `t3_ms.c` 2004-2012 | t3PduTest; t3SiteTest (≥ 1 channel learned) | **VERIFIED** (recording, BC_AP only); CG_AP IMPLEMENTED_NOT_TESTED |
| 7.1 (V1.12.1: C_SYScode is an information element, 7.2), A.4 | C_SYScode, Response_Check, gateway IDs | `t3_sys.c` 20, 48 | t3PduTest | IMPLEMENTED_NOT_TESTED |
| 7.1 (V1.12.1: 7.1.1.1.5) | C_BCAST types 0, 1, 3, 7 | decoded `t3_pdu.c` 147-156; engine acts only on 2, 4, 5, 6 | t3PduTest | **PARTIAL** (decode only) |
| TS 102 361-1 B.3.12 (V2.7.1: "Data Type CRC Mask"; it has **no** accept-invalid-CRC rule, so upstream's rule has no source there) | CRC/framing; accept-invalid-CRC rule | `t3_ms.c` 2458-2471; `t3_pdu.c` 57, 364-409, 482-530 | t3PduTest; t3MsTest; t3SiteTest (0 bad CRC) | **VERIFIED** (recording, good-CRC path) |
| — | Short LC on modems without `slc_rx_addr` | — | — | PARTIAL (`dmr-trunking.md:845`). The HR_C7000 delivers short LCs (the recording decodes 249) |
| — | Codeplug systems, fallback channel | `radio_trunk_cp.c` 70-248 | t3CodeplugTest; radioCoreTest | IMPLEMENTED_NOT_TESTED |

### Base-station side

| Item | Status |
|---|---|
| TSCC, trunk controller, site, network (BS / TSC functions) | **NOT_IMPLEMENTED**. RadioFoundry is a mobile station. Encoders for grants, Aloha, C_BCAST etc. exist (`t3_csbk_build`) for tests and simulators only |

## 3. PDUs

**Decoded** (`t3_csbk_parse`, `t3_pdu.c:92-232`): 25 C_ALOHA; 48-56 the grants (PV, TV, BTV, PD, TD, PV_DX, PD_DX,
PD_MI, TD_MI); 40 C_BCAST; 28 C_AHOY/P_AHOY; 30 C_ACKVIT; 31 C_RAND; 46 P_CLEAR; 57 C_MOVE; 47 P_PROTECT; 42 P_MAINT;
32-35 C_ACKD, C_ACKU, P_ACKD, P_ACKU. NACK/QACK/WACK come from the reason code (`t3_ack_class`, 63-77). Separately:
26 C_UDTHD, 27 C_UDTHU, 36 C_DGNAHD; CdefParms; the FID 0x08 pair; SLCO 2 and 3.

**Sent by the engine:** C_RAND (`t3_ms.c:812`), C_ACKU/P_ACKU (1097), C_UDTHU (1155), C_ACKVIT (1482), P_MAINT
(3021). The encoder always writes FID 0 (`t3_pdu.c:244`).

**Other FIDs:** dropped after counting (doc 03, section 4). Upstream's spec says "counted and ignored"
(`dmr-trunking.md:31-32`); the FID 0x08 exception contradicts that sentence.

## 4. Listen-only behaviour

Covered in detail in [03_DMR_CORE_ARCHITECTURE.md](03_DMR_CORE_ARCHITECTURE.md) section 6. For this matrix:

| Item | Status |
|---|---|
| Engine never transmits with `CONFIG_DMR_TRUNK_TX=n` (`may_send()` constant false, `t3_ms.c:54-57`) | **VERIFIED (host)**: `tests/rxonly` builds the radio core with TX=0; a Tier III PTT is refused by the engine itself (doc 09) |
| Engine never transmits on a listen-only system in a TX build | IMPLEMENTED_NOT_TESTED: `test_t3_never_keys` (radioCoreTest) covers PTT and air bursts; not run in this pass |
| Data service cannot key on a T3 channel in a TX=n build | **NOT_IMPLEMENTED upstream; the gap is now shown by a test**: in the TX=0 control build an SMS on the TSCC keys the transmitter (1 `tx()`, 21 air bursts). The lab image (`RFOUNDRY_LAB_NO_RF`) blocks it (doc 09) |

## 5. What would move items to VERIFIED

Since 2026-12-03 the PDU rows also pass **independent** ETSI vectors (built from the standard's field tables, no
RadioFoundry code; research/12 §2), and the receive-side procedures pass scenario, soak and radio-core tests on
synthetic sites with ground truth (research/12 §3-4). Those are host results on synthetic data, so no row moves to
VERIFIED on them; Capacity Max is mapped separately in research/13 (all NOT VERIFIED).

1. A legally received, recorded Tier III TSCC and payload channel from real infrastructure (licensed lab or an
   authorised system), replayed through `t3ReplayTest`/`t3SiteTest`: covers hunt, broadcasts, grants and late entry,
   with nothing transmitted.
2. A listen-only run on hardware in an authorised lab (needs flashing, a later phase with its own approval).
3. ~~A host test target built with `CONFIG_DMR_TRUNK_TX=0`~~ done: `tests/rxonly` (doc 09, doc 10).
4. Access procedures (registration, calls, data) need a transmitting MS and a Tier III test system. Out of scope until
   the project's RX-only rule is lifted.

## 6. Check against the ETSI text (2026-12-03)

Read: TS 102 361-4 **V1.12.1** (2023-07-12; the latest of 13 versions, V1.1.1 2006-01 to V1.12.1) and V1.8.1
(2016-02), and TS 102 361-1 **V2.7.1** (2026-05). The PDFs are ETSI's free downloads. They are **not** in the
repository; their SHA-256 sums are recorded here so a reader can check that the same files were read:

| Document | SHA-256 |
|---|---|
| TS 102 361-4 V1.12.1 (`ts_10236104v011201p.pdf`) | `6f52b51d60ece876d0baab05d44e9d2db88be132010542c0a5cab555ecd25e4d` |
| TS 102 361-4 V1.8.1 | `ae5a41b06cbe4ee12dac7ed773aa969d81f400d6f9f2e05362775415e83e8b59` |
| TS 102 361-1 V2.7.1 | `5bcc929a3bcca7d4afd4e35a77e23f4e4609c636087aaa9dd35843a4a3384ec2` |

Results:

- **Clause numbers.** The corrections are in the matrix rows ("V1.12.1:"). One is a wrong number, de-registration
  (6.4.6, not 6.4.4). The others are references that cover only part of the item, or that a closer clause fits better.
- **Opcodes.** Every CSBKO in `t3_pdu.h` matches Annex B.1. 37 (C_DGNAHU) exists in the standard and is not decoded
  upstream. 56 is also BS_Dwn_Act.
- **Timers and constants (Annex A).** T_Nosig 1-15 s, TV_Inactive 0-20 s and Trand_TC 2-60 s all have **no default**
  in the standard: upstream's values are choices within those ranges. N_Maint = 4. NRand_Wait is an information
  element (7.2.3), not a timer. NDefault_NW = 5, NRand_NR = 6, NRand_NE = 10.
- **Version.** Upstream implements 6.6.2.6 (Ambient Listening), which is absent from V1.8.1, so it follows a later
  version. Whether that is V1.12.1 is UNKNOWN.

What this check is not: a conformance test. It compares upstream's references with clause titles and the timer
tables, not behaviour with the procedures. The status column is unchanged by it.
