# 05 — Vendor trunking: Capacity Plus, Linked Capacity Plus, Capacity Max — gap analysis

Public-source literature only (2026-12-03). No vendor firmware, CPS or protocol capture was used, and none may be
(clean-room rules, [../docs/RESEARCH-RULES.md](../docs/RESEARCH-RULES.md)). Statements are the cited source's, not
measurements. Labels: VERIFIED, IMPLEMENTED_NOT_TESTED, PARTIAL, UNKNOWN, NOT_IMPLEMENTED.

## 1. Four categories

| Category | Meaning |
|---|---|
| **Standard** | defined in a published ETSI DMR document (TS 102 361-1…-4) |
| **Proprietary** | vendor over-the-air signalling not in the ETSI documents (e.g. manufacturer FIDs). Public documents describe what it does, not how it is coded |
| **Verified** | what this project has actually confirmed: builds, host tests, recordings (docs 02-04) |
| **Gap** | what a DM-32UV with RadioFoundry would need and does not have |

## 2. What the public sources say

### 2.1 Capacity Plus (single site)

| Fact | Source |
|---|---|
| No dedicated control channel; a "rest channel" that idle radios monitor and that moves | Motorola brochure [1]; RadioReference wiki [4] |
| No central controller: the repeaters coordinate among themselves; the rest channel picks the next | System Planner [3]; [4] |
| Up to 12 repeaters (24 voice paths) and over 1600 radios per site (brochure figures) | [1], [2] |
| Signalling is MOTOTRBO-specific; third-party radios need the vendor's licence | [2], [4] |

### 2.2 Linked Capacity Plus (now "Capacity Plus Multi-Site")

| Fact | Source |
|---|---|
| Capacity Plus sites linked over IP, up to 15 sites | SmartPTT [11]; DJ0WH [12]; TRBOnet guide [13] |
| Roaming beacon appended to the Capacity Plus beacon (every fifth beacon, per DJ0WH) | [12] |
| Same proprietary signalling family as Capacity Plus | [11]-[13] |

### 2.3 Capacity Max

| Fact | Source |
|---|---|
| Dedicated control channel plus a central system server (trunk controller) | Motorola EMEA/LACR pages [5], [6]; FAQ [8] |
| Built on ETSI DMR Tier III | Motorola press release [7]; [5] |
| **Advantage mode** (MOTOTRBO radios): Motorola's own over-the-air signalling, the default, enables vendor features | DJ0WH wiki and blog [9], [10]; Day Wireless [14] |
| **Interoperability ("Open") mode**: standard Tier III with vendor features off, for third-party radios; forum sources say it needs a licence | [9], [10] |
| DMR Association certificate 2021-002: Capacity Max (SLR5700, R20.21.01.07) with a Kirisun DP990 MS passed Tier III interop tests: registration, multisite talkgroup voice, message trunking, call granted, call queued. 2021-003: the same with a Tait TP9560 | DMRA [15], [16], [17] |

## 3. Classification

| System / mode | Standard part | Proprietary part | Public specification of the proprietary part |
|---|---|---|---|
| Capacity Plus | DMR Tier II physical layer, bursts, voice, CACH | rest-channel beacons, channel assignment, all trunking control | none found |
| Linked Capacity Plus | as Capacity Plus | the roaming beacon, inter-site behaviour as seen by the MS | none found |
| Capacity Max, Advantage mode | Tier III base (TSCC, Aloha, grants) | Motorola OTA extensions (manufacturer FIDs) | none found |
| Capacity Max, Interoperability mode | **TS 102 361-4 Tier III** | none needed by a third-party MS (per [9], [10], [15]) | n/a |

## 4. Gap analysis for a DM-32UV running RadioFoundry `a8941a69`

| Goal | Status | Evidence / gap |
|---|---|---|
| Tier II conventional (keep working) | IMPLEMENTED_NOT_TESTED on this radio | upstream's on-air tests ran on other DM-32UV units; this radio has not been flashed |
| Tier III MS (ETSI) | IMPLEMENTED_NOT_TESTED; a few items PARTIAL / NOT_IMPLEMENTED | [04_ETSI_TIER3_TRACEABILITY.md](04_ETSI_TIER3_TRACEABILITY.md). On air: not recorded on any board |
| Capacity Max **Interoperability** | **UNKNOWN**: the most reachable target | it is Tier III, which the engine implements. Unknown: system licence and provisioning for third-party radios, which TS 102 361-4 version the system follows, the authentication key and model, and whether any non-FID-0 PDU is required. No test against a Capacity Max system exists |
| Capacity Max **Advantage** | **NOT_IMPLEMENTED** | the engine drops every non-FID-0 CSBK except one FID 0x08 grant form (doc 03 §4). No public specification. Implementing it would need clean-room reverse engineering of legally received traffic, which the project's rules do not yet allow |
| Capacity Plus | **NOT_IMPLEMENTED** | no rest-channel or beacon decoding in the code. No public specification |
| Linked Capacity Plus | **NOT_IMPLEMENTED** | depends on Capacity Plus |
| Receive-only monitoring of any of the above | PARTIAL | Tier III listen-only works on one recording (doc 04, VERIFIED rows). Nothing for the proprietary systems |

## 5. What is verified, in one place

| Statement | Status |
|---|---|
| RadioFoundry decodes a real Tier III TSCC recording (camps, system code, C_SYS_Parms, Chan_Freq) | VERIFIED (upstream's recording, host test run here) |
| A Capacity Max system can serve a third-party Tier III MS | VERIFIED by the DMR Association certificates [15], [16] for *those* radios, not for RadioFoundry |
| Capacity Plus / LCP over-the-air format | UNKNOWN (no public spec) |
| Capacity Max Advantage format | UNKNOWN (no public spec) |

## 6. Legal and ethical boundaries (for later phases)

- Receiving and decoding a trunked system's control channel is legal only where local law allows it. Transmitting on
  a commercial system needs the operator's permission and a licence.
- Reverse engineering a proprietary protocol for interoperability is regulated differently by country (e.g. EU
  Directive 2009/24/EC art. 6 covers software, not air protocols). Needs legal review before any work begins.
- Interoperability mode itself may be a licensed feature on the infrastructure. That is the operator's matter, not
  something the radio can bypass, and this project will not try to.

## 7. Recommendations

1. Make **Capacity Max Interoperability (= Tier III)** the first vendor target. Everything it needs is ETSI-defined.
2. Find an authorised test system (operator, dealer lab, or a DMRA-style interop event). Begin with listen-only
   recordings fed to `t3ReplayTest`.
3. Keep Capacity Plus, LCP and Advantage as research items: NOT_IMPLEMENTED, with no work until there is a legal
   opinion and a public or lawfully obtained description.
4. Get the current TS 102 361-4 version and check the matrix in doc 04 against its text.

## Sources

1. Motorola Solutions, MOTOTRBO Capacity Plus brochure — https://www.motorolasolutions.com/content/dam/msi/docs/business/_documents/brochure/_static_files/mototrbo_capacity_plus_brochure.pdf
2. Motorola Solutions, Capacity Plus (EMEA) — https://www.motorolasolutions.com/en_xu/products/mototrbo/mototrbo-capacity-plus.html
3. MOTOTRBO System Planner (copy) — https://northgeorgiacommunications.com/wp-content/uploads/2022/05/Motorola-MotoTRBO-System-Planner.pdf
4. RadioReference wiki, MOTOTRBO — https://wiki.radioreference.com/index.php?title=MOTOTRBO
5. Motorola Solutions, Capacity Max (EMEA) — https://www.motorolasolutions.com/en_xu/products/mototrbo/mototrbo-capacity-max.html
6. Motorola Solutions, Capacity Max (LACR) — https://www.motorolasolutions.com/en_xl/products/mototrbo-systems/mototrbo-capacity-max.html
7. Motorola Solutions press release — https://www.motorolasolutions.com/newsroom/press-releases/motorola-solutions-offers-innovative-expansion-professional-radio-solutions.html
8. Capacity Max FAQ — https://www.radioandtrunking.com/Motorola-Max/MOTOTRBO%20Capacity%20Max_FAQ_v1.pdf
9. DJ0WH wiki, Capacity Max — https://cwh050.mywikis.wiki/wiki/Capacity_Max
10. DJ0WH blog, mixed systems — https://cwh050.blogspot.com/2024/01/mixed-systems-or-how-simple-question.html
11. SmartPTT, Linked Capacity Plus — https://support.smartptt.com/hc/en-us/articles/200241358-1-Linked-Capacity-Plus-General-Information-Requirements
12. DJ0WH wiki, Multisite Capacity Plus — https://cwh050.mywikis.wiki/wiki/Multisite_Capacity_Plus
13. TRBOnet, LCP configuration guide — https://trbonet.com/faq/images/2005/HP_MSR_20-20_Linked%20Capacity%20Plus%20(LCP)%20Config%20Guide.pdf
14. Day Wireless, Capacity Max — https://www.daywireless.com/motorola/mototrbo/systems/capacity-max.htm
15. DMR Association, IOP certificate 2021-002 — https://www.DMRassociation.org/downloads/iop-certificates/2021/2021-002_Tier_3_Motorola_SLR5700_SYS_and_Kirisun_DP990_MS_Certificate.pdf
16. DMR Association, IOP certificate 2021-003 — https://www.DMRassociation.org/downloads/iop-certificates/2021/2021-003_Tier_3_Motorola_SLR5700_SYS_and_Tait_TP9560_MS_Certificate.pdf
17. DMR Association, IOP certification — https://dmrassociation.org/dmr-iop-certification.html
18. ETSI TS 102 361-4 versions — https://etsi.org/deliver/etsi_TS/102300_102399/10236104/
