<!-- SPDX-License-Identifier: MIT -->

# Phase 10.6: SDRTrunk differential decoder analysis

| Item | Value |
|---|---|
| Question | Why does the DM-32UV's standard receive pipeline reject every CSBK of a network that SDRTrunk labels PASSED on 98% of its CSBK records? |
| Method | SDRTrunk's source read by a separate "dirty-room" reviewer who reported in prose only (§8); the same synthetic ETSI corpus run through both decoders as black boxes; our own pipeline traced from the code |
| Status | **No root cause claimed. No Capacity Max compatibility claimed.** Findings from source inspection and simulation only |

Nothing was flashed or transmitted. No network was captured. No SDRTrunk code entered this repository.

## 1. Source revisions

| Item | Revision |
|---|---|
| DM32-Trunking | `a1b3d42` (branch `claude/wizardly-meitner-1e2y20`; the analysis base `50fdfcf` plus the Phase 10.5 physical results and the synthetic generator) |
| RadioFoundry (upstream, pinned, unmodified) | `a8941a69a2bf0f6846bae4a0739b6e55ff9772f4` |
| Overlay `rx-only-sysmgr` | patches 0001-0009, queue SHA-256 `46c00d78…9c5b92`; 0007, 0008 and 0009 unchanged |
| Installed on the radio | `31278dd3` (Phase 10.3: 0001-0006) |
| SDRTrunk | `b6ecee05a792034c6ddcbeeca8dcae045e388531` (2026-12-05), github.com/DSheirer/sdrtrunk; latest release tag v1.0.0; GPL-3.0-or-later |
| ETSI texts read | TS 102 361-4 V1.6.1 to V1.12.1, TS 102 361-1 V2.3.1 to V2.7.1 (etsi.org) |
| Synthetic corpus | `tools/dmr-tscc-synth.py corpus`, 27 cases (25 run through SDRTrunk), invented system (Large, net 3, site 1, C_SYScode 0x8C05), CC 1, MS 0 |

SDRTrunk's build asks for a JDK 27 toolchain, which this container lacks. Its DMR, FEC and CRC unit tests were compiled
with JDK 21 against its sources and run: 33 of 33 passed. The black-box harness used SDRTrunk's own slot type, BPTC and
message factory classes, and repeated the processor's mask step (the processor itself needs the newer JDK).

## 2. Architecture comparison

| Layer | DM32-Trunking on the DM-32UV | SDRTrunk |
|---|---|---|
| RF reception | FD6818 RF chip, AF output into the HR_C7000 (hardware). RSSI uncalibrated (29e §6) | an SDR's complex baseband, polyphase channelizer, decimation |
| Symbol demodulation | **inside the HR_C7000**: no symbols reach the CPU on this path | FM discriminator, RRC matched filter, 4FSK slicing; timing, gain and balance optimized at each sync; a short sync-trained equalizer |
| Synchronization | **inside the HR_C7000**: programmed ETSI sync words, THRESHOLD 0x0978786F, dynamic threshold (RF_MODE b12) | two soft correlators half a symbol apart; a hard detector (≤ 5 of 48 bits) for offline streams; locks to BS, MS or direct mode |
| CACH / TACT | chip: Hamming(7,4); AT, TC, LCSS in RX_TYPE_INFO; short LC to the CPU, CRC-8 checked in software | software Hamming(7,4); TACT can re-assign a buffer's timeslot; short LC assembled |
| Burst classification | chip: slot type Golay(20,8), data type in RX_TYPE_INFO 11:8; a Golay failure sets b29, and the driver marks the burst bad | software Golay, ≤ 3 errors; on failure the payload is still BPTC-decoded as "unknown data", marked invalid only if BPTC fails |
| FEC: BPTC(196,96) | **chip**, strength undocumented; soft values kept, used by our soft combining of repeats (`dmrSoftComb`) | three stages: minimum-distance hard decoder (search to 12 errors, 4 guaranteed), iterative hard turbo, Chase-Pyndiah soft turbo; retried when CRC fails |
| Modem interface | RX RAM 12 octets + RX_TYPE_INFO flags (CRC16 b26, Golay b29) | none (software throughout) |
| CRC validation | strict: the engine recomputes CRC-CCITT with the data type's ETSI mask; no correction; the chip's flag is counted, not trusted (0009) | CRC-CCITT with ETSI masks, **plus 1-bit correction** (any of 96 positions), **plus learned residuals** (§4), **plus an optional "Ignore CRC Checksums (RAS)"** |
| Message classification | the engine takes CSBKs, MBC headers and continuations, data headers of the profile's CC; FID 0 parsed, other FIDs ignored | every burst becomes a message object, even when BPTC fails; unknown opcodes and FIDs become "unknown" messages, logged with raw hex |
| Parser | `t3_pdu.c` (standard PDUs of 361-4) | per-vendor opcode tables (standard, Capacity Plus, Capacity Max, Connect Plus, Hytera, ...) |
| State machine | `t3_ms.c`: hunt, confirm, camp, follow; listen-only (no TX, 0001/RFOUNDRY_LAB_NO_RF) | channel following through a traffic channel pool; no transmitter |

**Layers SDRTrunk has and our pipeline cannot reach** (they are inside the HR_C7000): demodulation, symbol timing,
equalization, sync correlation, the BPTC and Golay decoders on the live path, and any soft-decision decoding beyond
the chip's stored soft values. Our software FEC (`dmrFec`) is on the live path only for soft combining. This is why
the host can prove our CRC, parser and engine (§5), but not the receive chain that fails on the radio (29e §15).

## 3. Feature compatibility matrix (high level)

| Function | Class | DM32-Trunking | SDRTrunk | Notes |
|---|---|---|---|---|
| TSCC framing, C_ALOHA (FID 0), C_BCAST, grants, Clear, Move, MBC with absolute channels, C_SYS_Parms / P_SYS_Parms | standard ETSI (361-4) | IMPLEMENTED_NOT_TESTED on air (host and simulation only) | decoded | our listen-only engine |
| C_BCAST Gen_Site_Params (type 7, V1.9.1+) | standard | parsed (`T3_ANN_GEN_SITE`) | decoded | |
| C_ALOHA Version 0-7 | standard | accepted, not gated (corpus `aloha_version_*`) | labelled from its own table | §6 |
| Capacity Max Aloha (FID 0x10, opcode 25) | vendor-specific, layout reverse-engineered by SDRTrunk ("appears") | ignored (FID ≠ 0) | decoded | NOT_SUPPORTED by us |
| Capacity Max Open Mode voice channel update (FID 0x10, opcode 33) | vendor-specific, reverse-engineered, "likely incomplete" | ignored | decoded | NOT_SUPPORTED |
| Capacity Max Advantage Mode voice channel update (FID 0x10, opcode 34) | vendor-specific, reverse-engineered | ignored | decoded | NOT_SUPPORTED |
| Capacity Max voice channel user (Full LC, FID 0x10) | vendor-specific | ignored | decoded | NOT_SUPPORTED |
| Registration, authentication | access-controlled | never sent (listen-only); not implemented for this radio | standard and vendor messages decoded, not examined | not bypassed |
| RAS (restricted access) and non-standard CRC conventions | access-controlled | **fail closed**: such CSBKs fail the CRC and the TSCC is never confirmed (simulation `altmask-all`) | learned per opcode and residual by default; optional "ignore" | not bypassed, not proposed |
| Encrypted voice | access-controlled | no key handling on this path | not decoded without keys | — |

The vendor rows come from SDRTrunk's own reverse-engineered classes and research/26; no Motorola specification of
them is public. **Full Capacity Max compatibility is not claimed** and cannot be from source inspection or simulation.

## 4. Standard decoder comparison: what "valid" means

| Case | DM32-Trunking (strict) | SDRTrunk "PASSED" |
|---|---|---|
| CRC correct under the ETSI mask | valid | PASSED |
| one bit wrong anywhere in the 96 bits after BPTC | **rejected** | **PASSED**, the bit repaired silently, no marker in the log |
| a constant wrong CRC convention (no mask, not inverted, swapped, another mask, an access-controlled mask) | **rejected, always** | FAILED on the first sighting of an (opcode, residual) pair, **PASSED from the second** within about 2 minutes, with the default settings |
| "Ignore CRC Checksums (RAS)" on (default off) | no such option is enabled; the profile's accept-invalid setting stays off (`t3.crc_taken=0`) | everything PASSED, BPTC failures included |
| BPTC uncorrectable | rejected | a message is still emitted, FAILED (PASSED with ignore on) |
| MBC header | CRC with 0xAAAA | not CRC-checked when logged: PASSED unless BPTC fails |
| data blocks (CRC-9) | not on the TSCC path | not checked: PASSED |
| sync loss | a counter, never a message | a log record that is always PASSED |
| slot type Golay failure | burst bad | the payload decoded as unknown data, PASSED if its BPTC decodes |

**Meaning for the owner's aggregate (29e §16).** PASSED is `isValid()` at log time. With the default settings it
includes 1-bit-repaired CSBKs and every CSBK whose CRC fails in the same way twice. The 98.32% PASSED therefore cannot
tell a standard TSCC from one whose every CSBK fails the standard CRC with a constant residual. The 382 PASSED records
with an explicit CRC error fit SDRTrunk's behavior on voice and PI headers (an inner LC check failing inside a PASSED
carrier). The 18,046 sync loss records are framing events, PASSED by construction. The reported version range is
C_ALOHA's Version field (§6). Unknown still: the SDRTrunk release used and whether "Ignore CRC" was on.

## 5. Synthetic differential test results

The same bursts (33 bytes, BS data sync, CC 1 unless named) through both decoders. Ours: the firmware's own
`dmrFec`/`dmrCach` decoders and the overlay's `t3_pdu` (host build of `tests/tools/tscc_ref.c`, checked in
`tests/tools/test_tscc_synth.py`); the engine's state on each class from 0009's matrix (29e §10). SDRTrunk: the
black-box harness (§1), first sighting and repeated sightings, "Ignore CRC" off unless said.

| Case | Expect (strict ETSI) | Ours: FEC / CRC / parse | Ours: engine | SDRTrunk 1st | SDRTrunk repeated |
|---|---|---|---|---|---|
| aloha_valid | accept | 0 / ok / C_ALOHA 0x8C05 | camps (matrix A) | PASSED | PASSED |
| bcast_valid (invented body) | accept | 0 / ok / C_BCAST | taken | PASSED, parsed as Ann_WD_TSCC | PASSED |
| unknown_op_valid (CSBKO 63) | accept, unknown | 0 / ok / op 63, not parsed | counted, no camp (matrix D) | PASSED, "unknown opcode" | PASSED |
| vendor_fid_valid (FID 0x10, invented body) | accept, not interpretable | 0 / ok / FID 16, not parsed | ignored | PASSED, **parsed as a Capacity Plus neighbor list** | PASSED |
| crc_no_mask | reject | ok / **fail** | hunts (matrix B) | FAILED | **PASSED** |
| crc_not_inverted | reject | ok / **fail** | hunts | FAILED | **PASSED** |
| crc_swapped | reject | ok / **fail** | hunts | FAILED | **PASSED** |
| crc_mbc_mask | reject | ok / **fail** | hunts | FAILED | **PASSED** |
| payload_flip_after_crc | reject | ok / **fail** | hunts (matrix B flip) | **PASSED (1-bit repair)** | PASSED |
| fec_1bit, fec_2bit_two_rows, fec_3bit_spread | accept | 1, 2, 3 corrected / ok | camps | PASSED (1, 2, 3 corrected) | PASSED |
| fec_overload (28 errors) | reject | -1 / fail | hunts | FAILED, emitted as an unknown vendor CSBK | FAILED (PASSED with ignore on) |
| rbits_set (R bits 1010) | accept | 0 / ok | camps | PASSED, shown as "RAS:5" | PASSED |
| cc2 | accept at FEC, then CC filter | ok / ok, CC 2 | dropped before the engine (`cc_other`) | PASSED (CC filtered later) | PASSED |
| dt_data_header (mask 0xCCCC) | data header, not a CSBK | ok / fails the CSBK mask, passes 0xCCCC | handled as a data header | PASSED as a data header | PASSED |
| all_zero_pdu | reject | 0 / fail | hunts | FAILED | learnable (residual 0) |
| slot_type_3bit | accept | Golay corrects 3 / ok / C_ALOHA | camps | not run; by the source review: corrected (≤ 3) | |
| slot_type_overload (6 errors) | reject: the type is unknown | **slot type rejected** (the decoder's best guess, CC 2 DT 1, is flagged bad) | burst bad (chip b29) | not run; by the source review: the payload is decoded as "unknown data", **PASSED** if its BPTC decodes | |
| aloha_version_0 … 7 | accept | ok / ok / Version read back 0-7 | camps | PASSED; labels "1.0.0-1.5.1", "1.6.1", "1.7.1-1.9.1", "RESERVED 3-7" | PASSED |

Agreement: every valid case, every FEC case and the slot type decode agree. Disagreement: the four constant CRC
conventions and the one-bit flip, which SDRTrunk's defaults make PASSED. Our pipeline rejects every invalid case,
every time.

The R bits: our engine ignores them, as the standard asks of a receiver. SDRTrunk prints them as "RAS"; whether a
network uses them for access control is not examined here.

## 6. Confirmed implementation gaps and the ETSI version review

### 6.1 Gaps in our pipeline (confirmed from the code)

| # | Gap | Effect | Kind |
|---|---|---|---|
| G1 | No raw symbols or demodulator quality from the live path: the chip decodes and keeps only flags. RECV_INFO_COUNT (0x164: sync errors, FSK error or EVM) is documented "read for BER/EVM only" and not shown in any view | the radio cannot say whether its symbols were marginal (offset, overload) or clean but wrong (a convention) | diagnostic |
| G2 | The discriminator tap (`CONFIG_AIR_RAW`) is not in the installed build and does not fit the window (§10) | no on-radio raw capture for an independent decode | diagnostic, size |
| G3 | Host and simulation tests inject `dmr_burst_t` after the chip: demodulation, sync, Golay and the chip's BPTC are never exercised (29e §4 row 4). The new synthetic tests exercise our software decoders, which the live path uses only for soft combining | test coverage | coverage |
| G4 | 0009's `t3rx.last_res` shows the last CRC residual's value. If the network applies an access-controlled CRC convention, that value is derived from access-control material | exposure risk; the class counts and `res_same` already answer the diagnostic question | access control |
| G5 | No corrected-bit count on the live path (the chip reports none for BPTC) | as G1 | diagnostic |

**Not gaps** (deliberate, keep): no CRC correction, no residual learning, no "ignore CRC", vendor FIDs ignored, no
version gating, CC filtering before the engine. Each SDRTrunk behavior in §4 that we lack is one that would accept data
a strict ETSI receiver must reject, or would bypass an access-control convention.

**Observations on SDRTrunk** (reference only, not ours to fix): MBC headers logged without a CRC check; an unknown
multi-block CSBK checked with the CSBK mask instead of the MBC header mask; data blocks' CRC-9 not checked; a
data header BPTC failure compared against the wrong sentinel; a bad slot type still producing a valid-looking message;
an invented FID 0x10 body parsed as a Capacity Plus neighbor list. They explain part of the PASSED records that carry
no verified CRC.

### 6.2 ETSI TS 102 361 versions 1.7.1 to 1.9.1

C_ALOHA's 3-bit Version field (361-4 clause 7.2.32, table 7.92/7.93/7.94 depending on the edition):

| Value | Meaning (ETSI) | SDRTrunk's label |
|---|---|---|
| 0 | up to V1.5.1 | 1.0.0-1.5.1 |
| 1 | V1.6.1 | 1.6.1 |
| 2 | V1.7.1, extended in later editions to V1.8.1, V1.9.1 and V1.9.2 | 1.7.1-1.9.1 |
| 3 | V1.10.1 (added in V1.10.1) | RESERVED 3 |
| 4 | V1.11.1 (added in V1.11.1) | RESERVED 4 |
| 5-7 | reserved | RESERVED |

The owner's "1.7.1-1.9.1" is Version = 2 sent by the network.

Changes between versions that a listen-only TSCC decoder meets:

| From → to | Change | Our engine |
|---|---|---|
| 1.6.1 → 1.7.1 | C_ALOHA Site_TS_Sync and Offset bits; P_SYS_Parms (SLCO 3); duplex grants; colour code rules | parsed (`t3_aloha_t`, `T3_SLCO_P_SYS_PARMS`) |
| 1.7.1 → 1.8.1 | Late_Entry bit in TV_GRANT; multi-item PD/TD grants (CSBKO 55, 56) | grants parsed; multi-item grants are data, not followed by a voice listener |
| 1.8.1 → 1.9.1 | C_BCAST Gen_Site_Params (type 7); USBD; C_SYScode DMRLA ranges from 1 | `T3_ANN_GEN_SITE` defined |
| 1.9.1 → 1.9.2 | C_ALOHA TSCCAS bit | parsed (`tsccas`) |
| 1.9.2 → 1.10.1 | Version 3; PAR-only C_SYScode change need not force a leave | version not gated |

TS 102 361-1 V2.3.1 to V2.7.1: the CRC masks (table B.21), CRC-CCITT, BPTC(196,96), Golay(20,8), the sync patterns
and the CACH are unchanged; additions only (an RC CRC-7 and USBD's mask 0x3333). **No version difference explains a CRC
failure on every CSBK.** Regression: `aloha_version_0..7` added to the corpus (the parser reads each back; nothing is
gated).

## 7. Physical validation requirements

### 7.1 Test coverage: what our tests bypass

| Stage SDRTrunk exercises | Our tests | Covered by |
|---|---|---|
| demodulation, timing, equalizer, sync | bypassed (the chip) | nothing on the host; bench only |
| slot type Golay, CACH | software decoders: `test_tscc_synth` (synthetic stream), upstream `dmrFecTest`; the chip's: bench only | |
| BPTC FEC | software: `test_tscc_synth` (1-3 errors, overload); the chip's: bench only | |
| CRC and masks | `dmr-crc-ref.py`, corpus, 0009 matrix | complete on the host |
| parser and unknown handling | corpus, `t3PduTest` | complete on the host |
| state transitions | 0009 matrix A-P, simulation (`altmask-all`, `cmx-open-mix`) | complete on the host |

### 7.2 Host or radio

What the host can decide, and what only the radio can:

| Difference | Host (now) | Needs the HR_C7000 |
|---|---|---|
| CRC algorithm, masks, octet order | done: §5, 29e §5, 27-case corpus | — |
| BPTC, Golay, CACH, short LC decoders | done: synth against `dmrFec`/`dmrCach` bit for bit | the chip's own decoders (the live path does not use `dmrFec`) |
| Parser, unknown opcode and FID handling, Version 0-7 | done: corpus | — |
| Engine state: fail closed on bad CRC and on another mask | done: 0009 matrix B, simulation `altmask-all` (research/26) | — |
| Demodulation, sync, symbol decisions | not on the host: the chip does them | **bench §18 of 29e** |
| Chip CRC on a standard TSCC | — | **bench step 1**: the decisive test of H3 |
| Overload, offset, multipath | — | bench steps 4 and 6 |
| Which CRC convention the real network uses | — | only 0009's `t3_rx_diag` residual class on the radio (installed later, with its own approval), see §6 and §9 |
| Simultaneous SDRTrunk vs HR_C7000 | — | bench step 7: both on the same synthetic IQ, at the same time |


## 8. Licensing considerations

| Item | Finding |
|---|---|
| This repository | MIT (overlay patches carry upstream RadioFoundry's MIT headers; our tools MIT) |
| RadioFoundry clean-room rules | `docs/CLEANROOM.md`: no GPL code, no code derived from it; implementers work from standards and permissive code. FEC is written from TS 102 361-1 |
| SDRTrunk | GPL-3.0-or-later (§1). Its voice path relies on a separate AMBE library, not in its repository. Copying or translating its code into this repository, or into a patch linked into the firmware, would make the result a derivative under the GPL: **not done, not proposed** |
| How this phase kept the split | a separate reviewer read SDRTrunk and returned prose only (behavior, file names as references). The black-box harness that drove SDRTrunk lived in a scratch directory outside the repository and is not committed. Our generator and tests are written from ETSI text alone and were finished before the reviewer's report arrived |
| What may be used | facts about behavior (what it accepts, what a label means), public standards, measured results. Not its tables, structure or identifiers beyond standard names |
| Running SDRTrunk on the bench | using GPL software as a separate program imposes nothing on this repository |
| Before any future reuse | a separate licensing review, as asked |



## 9. Recommended improvements

| # | Recommendation | Where | Firmware cost |
|---|---|---|---|
| R1 | Keep strict CRC: no 1-bit CRC repair, no residual learning, no "ignore CRC". Document why SDRTrunk's PASSED is not comparable (this report, the Hebrew guide) | policy | 0 |
| R2 | Bench validation of 29e §18 with step 7: SDRTrunk ("Ignore CRC" off, release recorded) and the DM-32UV on the same synthetic IQ at the same time; read SDRTrunk's FAILED-then-PASSED pattern on the `crc_*` fault streams to confirm §4 on air | bench, needs approval | 0 |
| R3 | The corpus as the bench's fault streams (`dmr-tscc-synth.py iq --fault no_mask`, `flip`, `noise`) and slot type error cases (`slot_type_3bit`, `slot_type_overload`): **done** in this phase | host tool | 0 |
| R4 | Before any install of 0009: drop the residual's value (`t3rx.last_res`), keep the class counts and `res_same` (G4). Needs its own patch, review and tests; not done in this phase (0009 preserved) | overlay | about -40 B |
| R5 | Later, if space is found: show RECV_INFO_COUNT (0x164) sync errors and FSK error/EVM in `t3_rx_diag` (G1) | overlay | about +200 B code, does **not** fit the 156 B left |
| R6 | Do not adopt Capacity Max vendor PDUs from SDRTrunk's reverse-engineered layouts; if ever wanted, from a public specification and a separate licensing review | — | — |

## 10. FLASH and RAM estimates

Measured with the csky toolchain on the sysmgr configuration (0001-0009), host builds only, nothing flashed:

| Build | FLASH | RAM | Fits the 111-sector window (454,656 B)? |
|---|---|---|---|
| 0009 (current candidate) | 454,500 B | 153,096 B | yes, 156 B free |
| + discriminator tap (`CONFIG_NXDN=y CONFIG_AIR_RAW=y`), for on-radio raw 4FSK capture | 485,296 B (+30,796) | 156,720 B (+3,624) | **no**, 30,640 B over |

| Recommendation | Code size estimate | Fits? |
|---|---|---|
| R1, R2, R3, R6 (policy, bench, host tools, docs) | 0 B firmware | yes |
| R4 (drop the `t3rx.last_res` value, keep the class counts) | about -40 B | yes |
| R5 (RECV_INFO_COUNT sync errors and FSK error/EVM in `t3_rx_diag`) | about +200 B code, +8 B RAM | **no** with 156 B free, unless something else is cut |
| Accepting another CRC mask | not proposed: excluded by the constraints | — |

No change to the window is proposed.

## 11. GO / NO-GO

| Item | Verdict |
|---|---|
| Root cause of the CRC failures | **not determined**. SDRTrunk's evidence does not separate the chip's receive path (H3) from a non-standard or access-controlled CRC convention (H4): its default PASSED absorbs a constant residual |
| Full Capacity Max compatibility | **not claimed** (source inspection and simulation only) |
| Adopting SDRTrunk's acceptance behaviors (1-bit CRC repair, residual learning, ignore CRC) | **NO-GO**: violates strict CRC and could bypass access control |
| Copying or translating SDRTrunk code | **NO-GO** without a separate licensing review; none was copied |
| Synthetic generator and corpus (`tools/dmr-tscc-synth.py`, `tests/tools/test_tscc_synth.py`) | **GO**: committed, host only |
| Closed-bench validation (29e §18, with step 7) | **NO-GO** until written approval for a closed-bench transmission |
| R4 (0009 without the residual value) | **GO for a separate patch review** before any install of 0009 |
| Lab build with the discriminator tap | **NO-GO**: 30,640 B over the 111-sector window; the window is not widened |
| Flashing the radio, an update kit | **NO-GO**, as asked |
| Phase 11 | **NO-GO** until `t3.csbk > 0` on a standard signal |
