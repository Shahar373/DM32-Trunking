# 04 — ETSI TS 102 361-4 (DMR Tier III) traceability: RadioFoundry MS engine

Upstream: RadioFoundry `a8941a69`, `core/dmr/trunk/` (paths relative to `upstream/RadioFoundry`). Clause numbers are
the ones upstream's code and `docs/spec/dmr-trunking.md` cite. That spec does not name the TS 102 361-4 version it
follows. Versions are listed at https://etsi.org/deliver/etsi_TS/102300_102399/10236104/ (V1.8.1, 2016-02, and later
ones). Which version is current, and which one upstream used, is **UNKNOWN**. This project has not checked the clauses
against the standard's text. The matrix maps upstream's own clause references to code and tests.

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
| 6.1, 6.3.2, Annex D | TSCC hunt: candidate list, 700 ms dwell, only an Aloha confirms | `t3_ms.c` hunt_next 207, enter_hunt 264, confirm 1715, on_tscc 1969-1985 | t3MsTest hunt/settle/nosig; t3SiteTest camps ≤ 1 s | **VERIFIED** (recording) |
| 6.3.2.2.2 | TSCC authorisation: model, NET, site list, PAR | `t3_sys.c` t3_authorize 54; `t3_ms.c` authorized 1675 | t3PduTest; t3SiteTest system code | **VERIFIED** (recording) |
| 6.3.2.2.2 | Another system or another FID heard | `t3_ms.c` heard_other 1688, heard_fid 1698, slc 2529-2540 | t3MsTest; radioCoreTest | IMPLEMENTED_NOT_TESTED |
| Annex A | T_Nosig, retention | `t3_ms.c` poll 2629ff | t3MsTest | IMPLEMENTED_NOT_TESTED |
| 7.1.2 | C_SYS_Parms / P_SYS_Parms short LC, CSC | `t3_pdu.c` 440/454; `t3_ms.c` 2500 | t3PduTest; t3MsTest; t3SiteTest (249 decoded) | **VERIFIED** (recording) |
| 5.3.2 | Composite TSCC lent to a call | `t3_ms.c` 2507-2522, 2616 | t3AccessTest composite | IMPLEMENTED_NOT_TESTED |
| 6.2 | Random access: AT, mask, service function, NRand_Wait, backoff, NRand, TRand_TC | `t3_ms.c` permitted 773, ra_slot 931, 2581, 2590; `t3_sys.c` 79/91/103 | t3AccessTest | **PARTIAL**: no late veto when the slot turns busy (`dmr-trunking.md:846`); the C7000 sends CSBKs untested on air (`modem-hrc7000.md:1188`) |
| 6.3.2.3, 6.7.1.3, 6.7.1.7 | Adjacent sites, Vote Now, signal level, leaving a weak TSCC | `t3_ms.c` 1812-1950 | t3MsTest | IMPLEMENTED_NOT_TESTED |
| 6.4.3, 6.4.4 | Registration (system, talkgroups, TATTSI list); accepted/refused/denied; SYS_AREA | `t3_ms.c` 597-626, 807, 989, 999, 1438; `t3_sys.c` 37 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.4 | De-registration | `t3_ms.c` 3054 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.5 | Mass registration | `t3_ms.c` 241, 2701-2706 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.7 | Power save | `t3_ms.c` 539-572 | t3AccessTest; radioCoreTest | **PARTIAL**: on the DM-32UV the receiver is not switched off (no `rx_sleep_dmr`, `dmr-trunking.md:848`) |
| 6.4.8 | Authentication (RC4 response; MS challenges TSCC) | `t3_sys.c` 109; `t3_ms.c` 1472-1616 | t3PduTest (standard's table 6.15/6.16 vectors); t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.9, 6.4.10 | Stun, revive, kill | `t3_ms.c` 1582-1605, 2750, 2755 | t3AccessTest; radioCoreTest | IMPLEMENTED_NOT_TESTED |
| 6.4.11 | IP connection advice | `t3_ms.c` 1394, 807 | t3AccessTest | **PARTIAL**: deleting an address is not sent (`dmr-trunking.md:565-566`) |
| 6.4.12 | Radio check, talkgroup check | `t3_ms.c` 1563-1565, 1617-1621 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.13 | Supplementary user data (SUPLI) | `t3_ms.c` 1316, 2284, 423 (`CONFIG_DMR_TRUNK_SUPL`) | t3AccessTest; t3CodeplugTest | IMPLEMENTED_NOT_TESTED |
| 6.4.14.3 | Payload interrupt; ending an ALS call | `t3_ms.c` 2917 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.4.15.2 | Interrupted talker ceases | `dmr-modem.md:337-344` | none found | **PARTIAL**: not on split-channel radios that can't listen between bursts (`dmr-trunking.md:849`) |
| 6.5, 6.6.4 | UDT short data send/receive | `t3_pdu.c` 463-530; `t3_ms.c` 2817, 1294, 2379, 2323 | t3PduTest; t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.5 | UDT polling | `t3_ms.c` 2878, 1337 | t3AccessTest; t3CodeplugTest | IMPLEMENTED_NOT_TESTED |
| 6.6.2.2.3, 6.6.4.2 | Gateways (PSTNI…), CLI | `t3_ms.c` 1209-1255 (`CONFIG_DMR_TRUNK_GW`) | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.1, 6.6.2.2 | Group and individual voice: request, grant, cancel, P_MAINT | `t3_ms.c` 2760, 365, 485, 435, 2977, 3011 | t3AccessTest; t3MsTest | IMPLEMENTED_NOT_TESTED |
| 6.6.1.7 | Broadcast / all-call | `t3_ms.c` 313, 319 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.2.4.1 | Late entry, re-grant hold | `t3_ms.c` 379-382, 411 | t3MsTest | IMPLEMENTED_NOT_TESTED |
| 6.6.1.2.2, 6.6.2.3 | Answers to C_AHOY/P_AHOY (OACSU, FOACSU, selective clear) | `t3_ms.c` 1535-1673, 1091, 2787, 2792 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.2.3.2 | Payload channel: P_CLEAR, P_MAINT, P_PROTECT, TV_Inactive | `t3_ms.c` 2047-2154, 577 | t3MsTest | **PARTIAL**: a P_CLEAR during own TX is missed (`dmr-trunking.md:850`) |
| 6.6.2.6 | Ambient listening | `t3_ms.c` 1632-1641, 460-469, 2894 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.3 | Packet data: PD/TD grants, IPI | `t3_ms.c` 2852, 2866, 388-397 | t3AccessTest | **PARTIAL**: single slot, single item only; end-to-end IP SMS unverified (`dmr-trunking.md:504-508`) |
| 6.6.3 (non-standard) | FID 0x08 PD_GRANT with two continuations | `t3_pdu.c` 101-104, 397; `t3_ms.c` 2436-2455 | t3AccessTest | IMPLEMENTED_NOT_TESTED (proprietary FID, see doc 05) |
| 6.6.6 | Status, status poll, emergency 126/124 | `t3_ms.c` 2797, 1119; `radio_sm.c` 4424 | t3AccessTest; t3MsTest | IMPLEMENTED_NOT_TESTED |
| 6.6.7 | Call diversion | `t3_ms.c` 2940-2956, 1364, 2263 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.8 | DGNA | `t3_ms.c` 2200, 352 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| 6.6.9, 6.6.10 | Duplex voice and packet data | decoded only (`t3_pdu.c` 135-138); never followed; duplex check answered 0x16 | t3PduTest | **NOT_IMPLEMENTED** ("not planned: the radios are simplex") |
| 7.1.1.1.3, D.1.2 | C_MOVE | `t3_ms.c` 1768 | t3AccessTest | IMPLEMENTED_NOT_TESTED |
| Annex C | Channel plans: learned, table, fixed formula | `t3_plan.c` 13-58; `t3_ms.c` 141, 163 | t3PduTest; t3MsTest; t3AccessTest | IMPLEMENTED_NOT_TESTED |
| C.1.1.4, 7.1.1.1.2 | CdefParms block; learning from Chan_Freq | `t3_pdu.c` 360, 412; `t3_ms.c` 2004-2012 | t3PduTest; t3SiteTest (≥ 1 channel learned) | **VERIFIED** (recording, BC_AP only); CG_AP IMPLEMENTED_NOT_TESTED |
| 7.1, A.4 | C_SYScode, Response_Check, gateway IDs | `t3_sys.c` 20, 48 | t3PduTest | IMPLEMENTED_NOT_TESTED |
| 7.1 | C_BCAST types 0, 1, 3, 7 | decoded `t3_pdu.c` 147-156; engine acts only on 2, 4, 5, 6 | t3PduTest | **PARTIAL** (decode only) |
| TS 102 361-1 B.3.12 | CRC/framing; accept-invalid-CRC rule | `t3_ms.c` 2458-2471; `t3_pdu.c` 57, 364-409, 482-530 | t3PduTest; t3MsTest; t3SiteTest (0 bad CRC) | **VERIFIED** (recording, good-CRC path) |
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
| Engine never transmits with `CONFIG_DMR_TRUNK_TX=n` (`may_send()` constant false, `t3_ms.c:54-57`) | IMPLEMENTED_NOT_TESTED: builds (doc 02), but **no host test target builds TX=n** |
| Engine never transmits on a listen-only system in a TX build | IMPLEMENTED_NOT_TESTED: `test_t3_never_keys` (radioCoreTest) covers PTT and air bursts; not run in this pass |
| Data service cannot key on a T3 channel in a TX=n build | **NOT_IMPLEMENTED** (gap found by code review; doc 03) |

## 5. What would move items to VERIFIED

1. A legally received, recorded Tier III TSCC and payload channel from real infrastructure (licensed lab or an
   authorised system), replayed through `t3ReplayTest`/`t3SiteTest`: covers hunt, broadcasts, grants and late entry,
   with nothing transmitted.
2. A listen-only run on hardware in an authorised lab (needs flashing, a later phase with its own approval).
3. A host test target built with `CONFIG_DMR_TRUNK_TX=0`, run in this project's CI, not in upstream.
4. Access procedures (registration, calls, data) need a transmitting MS and a Tier III test system. Out of scope until
   the project's RX-only rule is lifted.
