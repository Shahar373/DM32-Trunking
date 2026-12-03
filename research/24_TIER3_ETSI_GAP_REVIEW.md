# 24 — Tier III engine against ETSI TS 102 361-4: the gaps, ranked for this project

**Status: review of code and documents only (host). Nothing here was tested on air.** Upstream pin `a8941a69`,
2026-12-03. The clause-by-clause traceability is research/04; this document picks out what is missing or partial
there and in upstream's own "Not done yet" list (`docs/spec/dmr-trunking.md` §10), and ranks each gap by what this
project needs:

- **L**: listen-only following on the lab image (the only Tier III mode this project runs);
- **T**: a transmitting image (registration, call requests), which this project does not build;
- **C**: Capacity Max Open System Mode as a target (research/13, research/26).

Severity: **high** (a listen-only test on a real system could fail or mislead because of it), **medium** (degrades
or limits a listen-only result), **low** (only for TX or a feature the project does not use), **none** (by design).

Standard version: the latest TS 102 361-4 is V1.12.1 (2023-07). Upstream follows a version newer than V1.8.1, and
which one exactly is UNKNOWN (research/04 §1). Every clause number below is V1.12.1's.

## 1. Gaps

| ID | Clause | Gap | Source | L | T | C | Severity | Covered on the host by |
|---|---|---|---|---|---|---|---|---|
| G01 | 7.2 (CRC), Annex B | Only the standard CRC masks: CSBK 0xA5A5, MBC header 0xAAAA, data header 0xCCCC. A system whose control channel uses other masks, or more than one in the same slot, is never confirmed as a TSCC. Public decoders learn other masks on some Capacity Max sites (research/26 §1.6). `T3_OPT_ACCEPT_BAD_CRC` (0x0800) exists, but the lab profile refuses it because it would accept noise | `t3_pdu.h:20-22`; spec §1 | yes | yes | **yes** | **high** | `altmask-10pct` (a few CSBKs lost, still followed), `altmask-all` (never confirmed, 0 false follows): fail closed, not interoperable |
| G02 | 7.1.1.1.5 | C_BCAST types 0 (Ann-WD_TSCC), 1 (CallTimer_Parms), 3 (Local_Time) and 7 (Gen_Site_Params) are decoded and then ignored. Only 2 (Vote Now), 4 (MassReg), 5 (Chan_Freq) and 6 (Adjacent) are acted on. For L this means a withdrawn TSCC is not left at once, the call timers stay at the defaults, and site parameters are lost | `t3_ms.c:1990-2012` | partly | yes | yes | medium | `bcast-announce`: the ignored types do not disturb following |
| G03 | 7.1.1.1.5 type 0 | Following on from G02: a TSCC that announces its withdrawal is left only when its Alohas stop and the gap timer runs out | as G02 | yes | — | yes | medium | `tscc-gap-12s` (the gap path) |
| G04 | 6.6.2.3.2 | P_CLEAR during the radio's own TX is missed. A slot whose carrier stays keyed with idle bursts keeps the radio until the call ceiling. TV_Inactive is 2.5 s upstream, within V1.12.1 Annex A's 0-20 s | spec §10 | partly (the idle-carrier case) | yes | yes | medium | `no-pclear` (TV_Inactive return on silence); the keyed idle carrier is **not modelled** |
| G05 | 6.6.2.4.1 | Late entry is by repeated grants only. Capacity Max Advantage Mode sends compressed proprietary late-entry announcements, so the engine cannot use them | research/26 §1 | yes | — | yes | medium (Open Mode) / NOT_SUPPORTED (Advantage) | `late-entry` |
| G06 | 6.4.x, 7.1.1.1.5 types 2 and 6 | Multisite: Adjacent_Site and Vote Now are implemented, but t3gen generates neither; no synthetic multisite scenario | `t3_ms.c:1998`; simulation/README | yes | yes | yes | medium | **none** (CMX-R09: needs-generator) |
| G07 | 6.6.8.2.2 | C_DGNAHU (opcode 37) is not decoded; C_DGNAHD (36) is | `t3_pdu.h:27` | no | yes | low | low | none needed for L |
| G08 | 6.2 | Random access: no late veto when the slot turns busy | spec §10 | no | yes | yes | low (L) | `t3AccessTest` upstream |
| G09 | 6.4.7 | Power save: on the DM-32UV the receiver is never switched off (no `rx_sleep_dmr`). Correct but wasteful | spec §10 | no | — | — | low | — |
| G10 | 6.4.15.2 | Interrupted talker on split-channel radios that cannot listen between bursts | spec §10 | no | yes | — | low | — |
| G11 | 6.4.11 | IP connection advice: deleting an address is never sent | research/04 | no | yes | — | low | — |
| G12 | 6.6.3 | Packet data: single slot and single item only; IP SMS unverified end to end | research/04 | partly (data grants are not followed for audio anyway) | yes | yes | low | — |
| G13 | 6.6.9, 6.6.10 | Duplex voice and data: decoded and never followed (the radio is simplex) | research/04 | no | — | — | none (by design) | — |
| G14 | — | CACH short LC on modems with no `slc_rx_addr`. The HR_C7000 on the DM-32UV delivers short LCs (249 decoded in a recording), so it does not apply here | spec §10 | no | — | — | none | — |
| G15 | 7.1.2 / Annex C | The channel plan must be known. The engine supports fixed plans, a programmed table, learned Chan_Freq (C_BCAST 5) and absolute grants. Which form a Capacity Max system uses is a configuration of that system (fixed, flexible or both; research/26 §3) | research/13 R04 | yes | yes | **yes** | **high** for C | `absolute-mbc`, the plan tests; real plan **UNKNOWN** until a recording |
| G16 | — | TSCC on TS1 with registration bursts on TS2 (Capacity Max). Never seen by this engine on air | research/26 §1 | yes | — | yes | medium | `reg-required` (Aloha with registration required); Phase 8: `cmx-slot2-reg`, `cmx-open-mix` (outbound C_ACKD/C_AHOY of registration and authentication on TS2, a tenth of them to the radio's own ID: 0 sends) |
| G17 | 7.1.1 (FID) | Non-zero FIDs are rejected at decode, except FID 0x08's PD grant (`t3_pdu.c:101`). This is the behaviour Open System Mode needs: FID 0x10 CSBKs that reuse ETSI opcodes (25, 32-35) are dropped | `t3_pdu.c:99-104` | yes | — | yes | **none** (done) | `foreign-fid`, `cmx-fid-reuse` |

## 2. Upstream's "Not done yet" list (§10), mapped

| Upstream item | Here |
|---|---|
| CACH short LC on some modems | G14 (not this radio) |
| Late veto of a random access | G08 |
| Duplex calls | G13 |
| Power save, receiver off | G09 |
| Interrupted talker on split channels | G10 |
| P_CLEAR during own TX / keyed idle carrier | G04 |

## 3. What this means

- **Listen-only on an ETSI Tier III lab system.** No gap stops it. G02/G03/G04 and G06 limit what can be shown;
  research/12's synthetic and ETSI-vector results stand.
- **Capacity Max Open System Mode, listen-only.** G01 (CRC masks) and G15 (channel plan) can each stop it outright,
  and only a recording of the authorised system can answer them. The engine fails closed on both: no TSCC, or no
  follow, and never a false follow (`altmask-all`: 0 false). G17 is already correct. A claim of compatibility needs
  INTEROP_LAB_PLAN stages 2 and 3 (hardware/INTEROP_LAB_PLAN.md).
- **Capacity Max Advantage Mode.** Proprietary signalling (research/26). NOT_SUPPORTED, and no gap closure here
  changes that.
- **TX (registration, calls).** G07, G08, G10-G12 matter only to a transmitting image. This project does not build one,
  and the lab image's RX-only guarantees (research/09) are not touched by anything in this review.

## 4. Changes in this phase

No change to the engine: upstream is pinned and never modified. On the host, scenarios were added for G01, G02, G04,
G05, G16/G17 (simulation/scenarios.txt, `simulation/requirements.tsv`); research/10 §Phase 7 has the results.
Closing G01 would need mask learning like sdrtrunk's, which accepts a mask after repeated hits. That is a decoder
heuristic, and in a radio it would weaken the fail-closed TSCC check, so it is **not proposed** for the lab image.

## 5. Phase 8 update (2026-12-03)

- **G16:** t3gen's new `slot2=N` option puts the outbound side of registration and authentication on TS2 of the
  TSCC: C_ACKD from REGI and C_AHOY from AUTHI, one in ten to the radio's own ID. `cmx-slot2-reg` (5,020 such CSBKs,
  498 of them intact to ID 1) and `cmx-open-mix` both pass: every call followed, 0 false follows, **0 sends**. This
  is host evidence. The real message mix and timing on TS2 are UNKNOWN until a recording exists.
- **G06 (multisite)** stays uncovered. A Vote Now or Adjacent_Site would make the engine sample a neighbour, and t3sim
  replays one TSCC recording only. Covering it needs a second site in t3gen and a frequency-aware replay.
- **G01 and G15** stay the two gaps that can stop Capacity Max outright. Nothing offline closes them.
- No engine change was made. Upstream stays pinned.
