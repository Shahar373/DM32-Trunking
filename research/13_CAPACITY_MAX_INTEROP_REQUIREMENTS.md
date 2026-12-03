# 13 — Capacity Max interoperability: requirements, engine coverage, gaps

**Status of the whole document: NOT VERIFIED.** No test against a Capacity Max system has been run. Nothing here
says that RadioFoundry, or the DM-32UV running it, works on Capacity Max. The matrix says which requirement each
public source names, what the engine has for it (doc 04), what the host tests show (doc 12), and what experiment
would settle it. Collected 2026-12-03 from public sources only; reliability is noted per source.

## 1. What the public sources say

| Fact | Source (reliability) |
|---|---|
| Capacity Max has an **Open System Mode** that uses the ETSI DMR trunking protocol and supports non-MOTOTRBO radios; **Advantage Mode** does not support them | [1] unofficial wiki apparently copied from the System Planner (medium) |
| Capacity Max came in MOTOTRBO R2.6, updated in R2.7; Tier 3 telephony and priority call in R2.9 (telephony needs TS 102 361-4 V1.8.1); Single Slot Data Revert in M2020.02 (needs V1.9.2/V1.10.1) | [2] Motorola Feature Catalog v2.9 (high); [3], [4] DJ0WH blog (medium) |
| A per-repeater "Advantage" licence (HVKN4324) allows Advantage Mode **only**; Open operation needs other licensing (part number not found) | [2] (high); [5] forum snippet (low) |
| Motorola radios in a mixed fleet need the Full licence HKVN4330A; "only the features defined in the DMR Association IOP test … are guaranteed to work" | [6] DJ0WH (medium) |
| Registration and authentication need the right key in the radio; Radio Management derives it and it is loaded with the third-party radio's own tool; the PSN-like value is 0 for non-Motorola radios | [1] (medium); [7], [8] search snippets only (unverified) |
| The System Access Control (SAC) list decides which radios may use the system | [2] (high) |
| The radio checks that the colour code and SYScode of the outbound match its configuration | [1] (medium) |
| Floor arbitration is for Motorola radios only; non-Motorola radios may talk over each other | [1] (medium) |
| Some non-Motorola radios "may not affiliate their talkgroup" | [7] snippet (unverified) |
| Capacity Max CSBKs with "alternate" CRC mask values were seen by an SDR decoder | [18] forum (low) |
| The DMRA IOP test specification ("Interoperability Testing for DMR Tier 3 Systems V3.2", July 2018) is for DMRA Category 1 members, not public | [15] (medium), [16] |

### DMRA Tier III IOP certificates with Capacity Max as the system

The DMRA list [10] has three certificates. They share one system: SLR5700, SLR5300 and HP Gen10 server, BS R20.21.01.07,
TSC M2021.02, test spec V3.2, and ETSI TS 102 361-4 V1.9.2.

| DMRA no. | MS | Dates |
|---|---|---|
| 2021-002 | Kirisun DP990 | Sep 2021 [11] |
| 2021-003 | Tait TP9560 | Sep 2021 [12] |
| 2021-004 | Excera EP8100 | Sep-Oct 2021 [13] |

All three report the same results: every mandatory item **Pass**, the optional multisite items Pass, and "Fast Start"
Not Tested. **Emergency, status, late entry, authentication, encryption and packet data are not on the certificates.**
No Capacity Max certificate exists after 2021 on the DMRA page.

## 2. Requirements matrix

Engine status is doc 04's (VERIFIED there means checked on a real recording of a non-Motorola system). Host is doc 12's
level P1-P3. **The last column is the Capacity Max status, and every row is NOT VERIFIED.**

### 2.1 Listen-only scope (what the lab RX-only image would do)

| ID | Requirement | Source | Engine (doc 04) | Host (doc 12) | Experiment needed | Capacity Max |
|---|---|---|---|---|---|---|
| CMX-R01 | Hunt and confirm the TSCC by C_ALOHA; check colour code and C_SYScode (model, NET, site, PAR) | [1]; IOP "Hunting" [11-13] | VERIFIED (other system); auth list IMPLEMENTED_NOT_TESTED | P1 Aloha, syscode vectors; P2 all scenarios; P3 | Off-air recording of a Capacity Max TSCC in Open System Mode → `t3sim`/`simCoreTest`; then the RX-only image on it | NOT VERIFIED |
| CMX-R02 | Read C_SYS_Parms short LC and the CSC | ETSI 7.1.2 | VERIFIED (other system) | P1, P2, P3 | as R01 | NOT VERIFIED |
| CMX-R03 | Decode TV_GRANT/BTV_GRANT with logical channel numbers, and follow the talkgroup | IOP "Talkgroup voice" | IMPLEMENTED_NOT_TESTED | P1 all grants; P2; P3 | as R01, and know which channel plan the system uses (see R04) | NOT VERIFIED |
| CMX-R04 | Map the LPCN to a frequency: fixed plan, a programmed table, or absolute grants (CG_AP) | ETSI Annex C | IMPLEMENTED_NOT_TESTED; BC_AP VERIFIED on another system | P1 CG_AP; P2 absolute-mbc | **unknown which form Capacity Max uses**: no public source. Read it from a recording | NOT VERIFIED |
| CMX-R05 | Hold the call on voice, return on P_CLEAR or TV_Inactive | ETSI 6.6.2.3.2 | PARTIAL | P2, P3 | recording with payload channel | NOT VERIFIED |
| CMX-R06 | Late entry into a call in progress | ETSI 6.6.2.4.1 | IMPLEMENTED_NOT_TESTED | P2 (repeated grants) | recording; **not on the IOP certificates** | NOT VERIFIED |
| CMX-R07 | Ignore manufacturer-FID PDUs on the control channel without losing the TSCC | [18]; doc 05 | IMPLEMENTED_NOT_TESTED | P2 foreign-fid | recording: which FIDs and how often Capacity Max sends them is not public | NOT VERIFIED |
| CMX-R08 | Accept Capacity Max's CRC masks | [18] "alternate" masks (low) | standard masks only (`t3_pdu.h`); `T3_OPT_ACCEPT_BAD_CRC` exists | P1 masks, negative vectors | recording: compare CRC failures by PDU type. **A real risk**: if the system uses other masks, the engine would count them as CRC errors | NOT VERIFIED |
| CMX-R09 | Hunting / site change between sites of one system | IOP "Hunting – Site Change" | IMPLEMENTED_NOT_TESTED | P2 uses NO_ROAM (one site) | multisite lab system | NOT VERIFIED |
| CMX-R10 | Emergency calls are followed and shown | not on certificates | IMPLEMENTED_NOT_TESTED | P2 emergency | lab system | NOT VERIFIED |

### 2.2 Needs transmit: outside this phase (TX is off in the lab image)

| ID | Requirement | Source | Engine | Experiment needed | Capacity Max |
|---|---|---|---|---|---|
| CMX-T01 | Registration: accepted / denied / de-registration | IOP mandatory | IMPLEMENTED_NOT_TESTED | TX image, licensed lab, the radio on the SAC list | NOT VERIFIED |
| CMX-T02 | Authentication with the key Radio Management derives | [1], [7] | IMPLEMENTED_NOT_TESTED (ETSI 6.4.8 vectors pass upstream) | the system's key; whether the key format matches ETSI 6.4.8 is **not public**; not on the certificates | NOT VERIFIED |
| CMX-T03 | Talkgroup call request: granted / refused / queued; message and transmission trunking | IOP mandatory | IMPLEMENTED_NOT_TESTED | TX image, lab | NOT VERIFIED |
| CMX-T04 | Individual voice: OACSU, FOACSU (accepted / refused), single-frequency OACSU | IOP mandatory | IMPLEMENTED_NOT_TESTED | TX image, lab | NOT VERIFIED |
| CMX-T05 | Individual short data | IOP mandatory | IMPLEMENTED_NOT_TESTED | TX image, lab | NOT VERIFIED |
| CMX-T06 | Talkgroup affiliation | [7] (unverified) | IMPLEMENTED_NOT_TESTED | lab | NOT VERIFIED |
| CMX-T07 | Talk-over without floor arbitration | [1] | n/a (a system behaviour) | lab | NOT VERIFIED |
| CMX-T08 | Telephony (R2.9), priority call, single slot data revert | [2]-[4] | gateways IMPLEMENTED_NOT_TESTED; others UNKNOWN | lab, system licences | NOT VERIFIED |

### 2.3 Administrative prerequisites (not engine features)

| ID | Prerequisite | Who | Status |
|---|---|---|---|
| CMX-A01 | A Capacity Max system in **Open System Mode** with the licence for it, on a system the owner may use for tests | system owner | UNKNOWN |
| CMX-A02 | The radio's ID on the SAC list; talkgroups provisioned | system administrator | UNKNOWN |
| CMX-A03 | The authentication key from Radio Management (only if the system asks for it) | system administrator | UNKNOWN |
| CMX-A04 | A licence to transmit on the system's frequencies (for 2.2) | regulator / owner | UNKNOWN |
| CMX-A05 | The DMRA IOP V3.2 test list, if a formal IOP run is the goal (DMRA Category 1 membership) | — | not public |

## 3. Gaps and what closes them

| Gap | Closed by | Needs |
|---|---|---|
| The channel plan form Capacity Max sends (R04) | one recording of a busy TSCC | SDR or the lab image, authorised site |
| CRC masks (R08) | per-PDU CRC failure counts in that recording (`t3sim` trace) | as above |
| Manufacturer PDUs on the TSCC (R07) | the `foreign`/`other_fid` counters in that recording | as above |
| Whether a listen-only radio may camp without registering (R01 with Reg = 1) | the Aloha's Reg bit in the recording; the engine stays camped as a listener (doc 12, reg-required) | as above |
| Everything in 2.2 | a TX image and a licensed lab with the system's operator | out of scope of the RX-only phase |

## 4. Conclusion

The parts of Capacity Max interoperability a listen-only radio needs are all implemented in the engine, and pass the
host tests (doc 12). None has been tried on Capacity Max. Three facts that decide whether it works are not public
and can only come from an authorised recording: the channel-plan form, the CRC masks, and the manufacturer PDUs. The
IOP certificates cover registration, voice set-up and short data, which all need transmit, and do not cover late
entry or emergency. Compatibility therefore must not be claimed until the experiments above are run.

## Sources

1. https://cwh050.mywikis.wiki/wiki/Capacity_Max (unofficial MOTOTRBO wiki, 2022)
2. MOTOTRBO Feature Catalog v2.9, June 2018: https://northgeorgiacommunications.com/wp-content/uploads/2022/05/mototrbo-feature-catalog-2.9.pdf
3. https://cwh050.blogspot.com/2018/06/dmr-tier-3-telephone-interconnect.html
4. https://cwh050.blogspot.com/2020/09/capacity-max-single-slot-data-revert.html
5. https://forums.radioreference.com/threads/motorola-dmr-system-question.466685/ (snippet only)
6. https://cwh050.blogspot.com/2017/01/ordering-mototrbo-radio-for-use-on.html
7. https://pdfcoffee.com/capacity-max-system-planner-r29-pdf-free.html (unofficial copy; snippet only)
8. https://www.scribd.com/document/517987708/Manual-Motorola-Radio-Management (snippet only)
9. https://www.motorolasolutions.com/en_xa/products/mototrbo/mototrbo-capacity-max.html
10. https://dmrassociation.org/iop-certificates-and-test-results.html
11. https://dmrassociation.org/public-downloads/iop-certificates/2021/2021-002_Tier_3_Motorola_SLR5700_SYS_and_Kirisun_DP990_MS_Certificate.pdf
12. https://dmrassociation.org/public-downloads/iop-certificates/2021/2021-003_Tier_3_Motorola_SLR5700_SYS_and_Tait_TP9560_MS_Certificate.pdf
13. https://dmrassociation.org/public-downloads/iop-certificates/2021/2021-004_Tier_3_Motorola_SLR5700_SYS_and_Excera_EP8100_MS_Certificate.pdf
14. https://dmrassociation.org/public-downloads/iop-certificates/2021/Motorola_DMR_IOP_Class_Models-Tier_3_2021-03-tests_with_Tait.pdf
15. https://www.dmrassociation.org/dmr-iop-certification.html
16. https://dmrassociation.org/public-downloads/documents/PMRExpo_2022_DMR_Tier_III_Update.pdf
17. https://www.criticalcomms.com.au/content/radio-systems/article/motorola-launches-dmr-tier-iii-capacity-max-1405059172
18. https://groups.google.com/g/sdrtrunk/c/oFFej8_Isko (forum, 2024)
