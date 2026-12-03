# 26 — Capacity Max: Open System Mode, Advantage Mode, and the expanded interoperability matrix

**Status: public-source research and host simulation only. Capacity Max compatibility is NOT VERIFIED and is not
claimed.** No authorised Capacity Max system has been recorded or used. 2026-12-03. This document extends research/13
(requirements CMX-R01..R10, T01..T08, A01..A05). The traceability to synthetic scenarios is
`simulation/requirements.tsv`, and `tests/tools/test_interop_trace.py` keeps it complete.

Reliability: **high** = a vendor document read in full text; **medium** = open-source decoder code, or a named
practitioner's blog; **low** = a forum post or a search snippet. Nothing below comes from a non-public document.

## Sources

| # | Source | Kind | Reliability |
|---|---|---|---|
| [P] | Motorola Solutions, *Capacity Max System Planner*, MN002732A01-AA (2016), public copy: archive.org `MototrboDocuments/CapacityMaxSystemPlannerMn002732a01_aa.pdf` | vendor | high |
| [S] | Motorola Solutions, *MOTOTRBO Capacity Max Overview* (2016 slides), radiotrade.s3.amazonaws.com | vendor | high |
| [D] | sdrtrunk (github.com/DSheirer/sdrtrunk): CSBK `Opcode.java`, `csbk/motorola/CapacityMax*.java`; issues 1740, 1787; commits that learn alternate CSBK CRC masks and handle RAS | open-source decoder | medium (it calls these "likely incomplete") |
| [F] | DSD-FME (github.com/lwvmobile/dsd-fme) `src/dmr_csbk.c` | open-source decoder | medium |
| [B] | cwh050.blogspot.com: fixed and flexible channel plans (2016); ordering radios for Capacity Max (2017); a Motorola radio on a Tait Tier III network (2023) | practitioner blog | medium |
| [R] | RadioReference forum threads | forum | low |

Only facts and behaviour are recorded here. No decoder code was copied (docs/RESEARCH-RULES.md).

## 1. Open System Mode and Advantage Mode at the air interface

1. **Control channel.** The TSCC is on slot 1. In both modes, MOTOTRBO radios register and authenticate on slot 2 of
   the control channel. That slot carries a call only when no other channel is free. [P] high
2. **Advantage Mode** raises capacity by compressing the outbound control channel's announcements of calls in progress.
   Its faster late entry uses proprietary messages and works only in Advantage Mode. Late-entry announcements are
   about 50 % more frequent than in Open Mode, and shorter again for talkgroups below 1024. [P] high
3. **FID 0x10 on the control channel.** [D] decodes Motorola-FID (0x10) CSBKs with the same opcode numbers ETSI uses for
   other PDUs: 25 (an Aloha-shaped PDU, with the ETSI system-code layout), 33 (a channel update it labels "Open System
   Mode", full 24-bit talkgroups and 12-bit channel numbers) and 34 (a packed update it labels "Advantage Mode", with
   apparently 10-bit talkgroups). [F] notes that opcodes 32-35 are reused under FID 0x10 with another meaning, and labels
   a system "Capacity Max" when its Aloha carries FID 0x10. medium. **Inference:** an Open System Mode site also sends
   FID 0x10 CSBKs, which a standard radio must ignore.
4. **Floor arbitration** in hang time is proprietary and used by Motorola radios only. Third-party radios see more
   talk-over. [P] high
5. **Unknown:** whether an Advantage-only site still sends a standard-FID C_ALOHA. No source says so.
6. **CRC masks.** [D] learns alternate CSBK CRC masks per slot, accepting a mask after 3 hits within 2 minutes, and
   notes that several masks can appear in the same slot. [D] also handles RAS (restricted access) systems. Whether
   these occur on Capacity Max, and in which mode, is not stated. medium. A heuristic in [D] treats "Aloha on TS2" as
   Advantage Mode, which contradicts [P] item 1, so it is low.

## 2. Modes, licences, mixed fleets

- Licences come in two kinds. "Advantage" enables Advantage Mode only. "Full" enables Advantage, Open System and Open
  Radio Mode; on data-revert repeaters it enables Advantage and Open System only. [P] p. 86-87, high
- Open System Mode is "Capacity Max infrastructure, mixed MOTOTRBO and third-party radios". MOTOTRBO value-add
  features stay available to MOTOTRBO radios only, with limits. [S] high
- One system carries both kinds of radio at once in Open System Mode. Whether Advantage and Open can be mixed per site
  is **not found**.
- Part numbers in public dealer and blog sources disagree (for example HKVN4330A "Full" and HKVN4422A "Advantage",
  EMEA; [B] medium). No licence is labelled "Open System". A forum post says Open mode needs special approval ([R] low,
  unverified).

## 3. Channel plan

- Comprehensive hunting steps through channel IDs that convert to absolute frequencies through the fixed channel plan.
  It can be enabled only in Open System or Advantage personalities. [P] high
- Commanded hunting (the standard move-to-frequency) is not supported by the infrastructure. [P] high
- A location area is exactly one site. [P] high
- Plans are fixed (TS 102 361-4 style: base, duplex split, channel numbers 1-4094, up to 4 segments), flexible
  (individual number-to-frequency pairs that must not overlap the fixed segments), or both. [B] medium
- So the engine's fixed plan, programmed table and absolute grants (research/24 G15) cover the forms described. Which
  one a given system uses is its configuration (CMX-R04).

## 4. Registration, authentication, IDs

- To register, a radio needs: an enabled SAC entry with the site in its valid-sites list; the right authentication key
  (plus the serial number, PSN, for MOTOTRBO radios only); and a matching colour code and system code. An unregistered
  radio does not unmute. [P] high
- Authentication is a system-wide on/off. The per-radio key is derived from a master key with a one-way function. A
  non-MOTOTRBO radio's key is typed into its own tool, and its PSN is set to 0. [P] high
- Talkgroup affiliation is optional. Without it, talkgroups are tied to sites statically. Third-party registrations and
  affiliations count against the TSCC's 200 inbound messages per minute. [P] high
- IDs FFFEC0-FFFFFF are reserved; 90,000 radios and 10,000 talkgroups; no system-wide All Call. [P] high. [F] has seen
  address 0xFAFAFA on Capacity Max. medium
- **For the listen-only lab image:** whether a radio that never registers can follow anything depends on the system.
  Grants are broadcast, and the engine follows a grant for a configured talkgroup without registering (opts 0x21 with
  no registration, research/21). The system's behaviour toward unregistered listeners is not public.

## 5. Features by category ([S], high)

| Category | Features |
|---|---|
| DMR Tier III core, in the DMRA IOP | Registration; group, private and broadcast call; roaming; short text; queueing; multisite; AES (optional) |
| Defined in ETSI, not in the IOP | All Call, emergency, telephony, packet data, radio check, stun/revive, key-based authentication, late entry, talkgroup affiliation, and others |
| MOTOTRBO value-add (proprietary) | Enhanced registration, advanced late entry, call alert (Open Mode: MOTOTRBO to MOTOTRBO only), floor arbitration, call handover between sites, enhanced GPS revert, indoor location, data revert, over-the-air programming, extended text, enhanced privacy, critical site assignment |

## 6. Expanded requirements matrix (new rows; R01..R10, T01..T08 and A01..A05 are in research/13)

Status on air: **NOT VERIFIED** for every row.

| ID | Requirement | Source | Engine (host) | Synthetic scenarios | On air |
|---|---|---|---|---|---|
| CMX-R11 | C_BCAST announcements of the types the engine ignores (0, 1, 3, 7) do not disturb hunting or following | ETSI 7.1.1.1.5; research/24 G02 | IMPLEMENTED_NOT_TESTED (ignored by design) | `bcast-announce`, `interop-mix` | NOT VERIFIED |
| CMX-R12 | FID 0x10 CSBKs that reuse ETSI opcodes (25, 32-35) are never taken for Aloha, ACKs or grants | §1.3; research/24 G17 | done: non-zero FIDs rejected at decode (`t3_pdu.c:101`) | `cmx-fid-reuse`, `foreign-fid`, `interop-mix` | NOT VERIFIED |
| CMX-R13 | Advantage Mode's compressed announcements | §1.2-1.3 | **NOT_SUPPORTED** (proprietary); ignored as R12 | — (cannot be generated without the proprietary format) | NOT VERIFIED |
| CMX-R14 | A TSCC with registration required and slot-2 registration traffic | §1.1, §4 | IMPLEMENTED_NOT_TESTED (registration-required Aloha; slot-2 traffic ignored) | `reg-required`, `combined`, `interop-mix`, `cmx-slot2-reg`, `cmx-open-mix` (Phase 8, §9) | NOT VERIFIED |
| CMX-R15 | Following through loss and CRC errors at a fringe site | — | IMPLEMENTED_NOT_TESTED | `loss-2pct`, `crc-5pct`, `heavy-loss` | NOT VERIFIED |

Changes to research/13's rows from this research (the rows themselves stay in research/13):

- **CMX-R04:** the forms are now known from public sources (fixed, flexible, both; §3); which one is still per system.
- **CMX-R06:** Open Mode late entry is by the standard path; Advantage's faster late entry is proprietary (R13).
- **CMX-R07:** FID 0x10 opcodes that overlap ETSI's are now generated (`cmx-fid-reuse`).
- **CMX-R08:** public decoders show alternate masks exist on some systems. The risk stays **high** (research/24 G01).
- **CMX-T02:** the key derivation is a one-way function from a master key; the radio is given the derived key ([P]). Whether
  it fits ETSI 6.4.8's key format is still not public.

## 7. Synthetic scenarios added in this phase

All run by `make sim` (simulation/scenarios.txt); t3gen builds the sites with upstream's own encoders.

| Scenario | t3gen options | What it checks | Result (2026-12-03) |
|---|---|---|---|
| `bcast-announce` | `bcast=300` | 30 % of the Aloha slots carry C_BCAST of the ignored types | 73/73 followed, 0 false |
| `altmask-10pct` | `altmask=100` | 10 % of the control CSBKs use another CRC mask | 73/73, 0 false; latency up to 2,040 ms |
| `altmask-all` | `altmask=1000`, `--other-net` | every CSBK uses another mask: the TSCC must never be confirmed | 0 followed, **0 false** (fails closed) |
| `late-entry` | `late=60` | 60 % of group calls are first granted 2 s into the call | 73/73, mean latency 1,174 ms |
| `no-pclear` | `noclear=60` | 60 % of calls end without P_CLEAR | 73/73, 0 false |
| `cmx-fid-reuse` | `cmxfid=300` | FID 0x10 CSBKs with opcodes 25, 32-35 and our system code | 73/73, 0 false |
| `interop-mix` | the above at lower rates, with registration, loss, CRC errors, absolute grants, private and emergency calls | all impairments at once | 198/198, 0 false |

The 24-hour soak (`make sim-soak`) now also carries `bcast=50 late=10 noclear=10 altmask=5`. It followed 9,884 of
9,885 calls (recall 0.9999, threshold 0.98) with 0 false follows. The earlier soak without these impairments followed
9,885/9,885. The one miss is within the threshold, and the impairments make it expected; it is recorded, not hidden.

## 8. Questions only an authorised system answers (input to hardware/INTEROP_LAB_PLAN.md)

1. Open System or Advantage, and system-wide or per site?
2. Does the TSCC send C_ALOHA and C_SYS_Parms with FID 0, or only with FID 0x10?
3. Which CRC masks are used, and is RAS on? (research/24 G01)
4. Fixed plan (base, split, spacing), flexible plan, or absolute grants? (G15)
5. Is authentication on? (For a transmitting radio only; not this project.)
6. System code (model, net, site), colour code, talkgroup and ID ranges.
7. Is affiliation required, or are talkgroups tied to sites statically? Does an unregistered listener see grants?
8. Which features are enabled for non-MOTOTRBO radios in SAC?

## 9. Phase 8 review of the Open System Mode gaps (2026-12-03)

Sources: the documents in the table above, and ETSI TS 102 361-4 V1.12.1 for the PDU layouts (C_ACKD 7.1.1.1.6,
C_AHOY 7.1.1.1.4, gateway IDs Annex A). No new source, no recording, no authorised system. **Every row stays NOT
VERIFIED on air.**

### 9.1 Gaps, as they stand after Phase 8

| Gap | Can it stop a listen-only test? | Offline coverage now | What would close it |
|---|---|---|---|
| CRC masks other than ETSI's (CMX-R08, research/24 G01) | yes: the TSCC is never confirmed | `altmask-10pct`, `altmask-all` (fails closed), `cmx-open-mix` | a recording of the authorised system (INTEROP_LAB_PLAN stage 2) |
| Channel plan form (CMX-R04, G15) | yes: grants are not mapped | `absolute-mbc`, `combined`, `cmx-open-mix`; plan entry in the System Manager (research/27) | the system's plan from its administrator, or a recording |
| FID 0x10 CSBKs reusing ETSI opcodes (CMX-R12, G17) | no: dropped at decode | `cmx-fid-reuse`, `interop-mix`, `cmx-open-mix` | a recording, to confirm |
| TS2 registration and authentication traffic (CMX-R14, G16) | not on the host | **new:** `cmx-slot2-reg`, `cmx-open-mix` | a recording: the real mix and timing |
| Advantage Mode announcements (CMX-R13) | yes, in Advantage Mode | none: proprietary | NOT_SUPPORTED |
| Multisite: Adjacent_Site, Vote Now (CMX-R09, G06) | medium | none | a second site in t3gen and a frequency-aware replay |
| Unregistered listener's view of grants (§4, §8 q7) | yes, if the system hides grants | none: a system behaviour | the authorised system |
| Fringe loss and CRC errors (CMX-R15) | degrades | `loss-2pct`, `crc-5pct`, `heavy-loss`, `cmx-open-mix` | a fringe recording |

### 9.2 The new synthetic cases

t3gen `slot2=N`: in N per mille of the TSCC's 60 ms frames, slot 2 carries (30 ms after slot 1) a C_ACKD from REGI
or a C_AHOY from AUTHI (Service_Kind registration). The IDs are made up. One in ten is addressed to ID 1, the
simulated radio, which never registered. A listen-only radio must ignore all of it.

| Scenario | t3gen | Result (host, 2026-12-03) |
|---|---|---|
| `cmx-slot2-reg` | seed 3, 600 s, `reg=1 slot2=500` | 73/73 followed, 0 false, 0 sends; 5,020 TS2 CSBKs, 498 intact to ID 1; camped 100 % |
| `cmx-open-mix` | seed 8, 1,800 s, `reg=1 slot2=300 bcast=100 cmxfid=100 altmask=20 absolute=20 late=20 noclear=20 loss=10 crc=20` | 225/225 followed, 0 false, 0 sends; latency mean 569 ms, max 3,060 ms |

`cmx-open-mix` is the closest synthetic model of an Open System Mode site this project can build from public
sources. It is not a model of a real one: the message mix, rates, masks and plan are invented.

### 9.3 What has not changed

- Capacity Max compatibility is **not claimed**. Tier III and Capacity Plus are not verified either.
- The external RF re-verification is **NOT RUN**. It is a prerequisite for INTEROP_LAB_PLAN's physical stages.
- The RX-only guarantees (research/09) are untouched: no engine or transmit-path change was made.
