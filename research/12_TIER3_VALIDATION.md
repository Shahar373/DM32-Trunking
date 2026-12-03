# 12 — Tier III validation in simulation: independent vectors, scenarios, soak, and the radio-core path

Goal (ROADMAP 2.1, completed here): check RadioFoundry's DMR Tier III mobile-station engine (`core/dmr/trunk`, unmodified)
as far as a PC can, before any test on a DM-32UV. Every result below is from a host run in this project's container on
2026-12-03. **None of it is a measurement on a radio or on air.** Nothing here transmits, touches a device, or holds
data from a real system.

## 1. Test levels: what each one can and cannot show

The tests are kept apart by what they exercise, so a pass at one level is never reported as a pass at another.

| Level | What runs | What is fed in | Shows | Cannot show | Where |
|---|---|---|---|---|---|
| **P1 — protocol: PDU coding** | `t3_pdu`, `t3_sys` (encode/decode, CRC) | **independent** ETSI vectors, built from the standard's field tables by our own code | the engine reads and writes the bit layouts as the ETSI text gives them | how a real system fills the fields; anything in the air | `simulation/vectors` (`make sim`) |
| **P2 — protocol: engine behaviour** | `t3_ms` (hunt, camp, grants, follow, return) alone | synthetic sites with ground truth (`t3gen`), with impairments | following the right calls, not the wrong ones, recovery from loss, CRC errors, TSCC gaps, other networks | timing of a real modem; a real system's habits | `simulation/t3sim`, `suite.sh`, `soak` (`make sim`, `make sim-soak`), upstream's `t3ReplayTest` |
| **P3 — radio-core receive path** | upstream's radio core (`radio_sm.c`: RX tap, retunes, trunking view) + the simulated DMR modem + the fake board radio | the same synthetic sites, a record heard only while the fake radio is tuned to its frequency | the engine works inside the radio software as built for the lab image, and nothing is transmitted | the dm32 board code (`radio_dm32.c`), the HR_C7000, RF | `tests/simcore` (`make test-simcore`) |
| **R — RF signal** | an SDR or a test set off air | a real or lab-generated DMR signal | demodulation, sync, BER, the modem's short-LC delivery | anything about a specific radio | not done (needs lab equipment; ROADMAP 2.2) |
| **H — hardware** | the lab RX-only image on a DM-32UV | an authorised lab Tier III site | the whole chain, CPU/heap/stack at run time, no RF emission | — | not done; prepared in `hardware/windows-kit` (Go/No-Go before any flash) |

P1 to P3 are in CI (P3 in the firmware job, because it builds the RX-only overlay). R and H need equipment and an
authorised site, and are the blockers listed in section 7.

## 2. P1 — independent ETSI vectors

`simulation/vectors/etsi_vectors.py` builds PDUs bit by bit from the field tables in
`simulation/vectors/ETSI_LAYOUTS.md`, a clean-room extraction of TS 102 361-4 V1.12.1 and TS 102 361-1 V2.7.1 (no
implementation code was consulted to write it). Its CRCs are computed by plain polynomial long division as B.3.8
(CRC-CCITT with the inversion polynomial) and B.3.7 (short-LC CRC-8) describe them. The CRC is also checked against
Python's own CRC-CCITT (`binascii.crc_hqx`) over 200 random messages. **No RadioFoundry code is imported.** So a fault the
engine's encoder shares with its decoder, which upstream's own round-trip tests cannot see, would show here.

`simulation/vectors/vectorcheck.c` reads the vectors and, for each, calls the unmodified engine:

| Kind | Vectors | What is checked |
|---|---:|---|
| CSBK: C_ALOHA, all nine grants (48-56), C_BCAST (types 0-7 and random), P_CLEAR, C_MOVE; grants also as MBC headers (LPCN 0xFFF, mask 0xAAAA) | 341 | `t3_crc_ok` with the vector's mask; every field from `t3_csbk_parse` (slot numbering, bit 29 = Late_Entry / HI_RATE / reserved, bit 31 = Offset / Call Direction mapped per table); `t3_csbk_build` of the parsed PDU gives back the same 12 octets |
| CG_AP last block (CdefParms type 0), including 452.250 MHz and the 999.999875 MHz maximum | 38 | CRC without a mask; colour code, channel, TX/RX frequency in Hz from `t3_cdef_parse`; `t3_cdef_build` gives the same octets |
| Short LC C_SYS_Parms / P_SYS_Parms | 40 | `dmrShortLcCrc8` = the ETSI CRC-8; `t3_sysparms_parse` fields; `t3_sysparms_build` round trip |
| C_SYScode, all four models incl. all-ones | 40 | `t3_syscode_split` model / NET / SITE / PAR per Table 6.5; `t3_syscode_join` |
| Negative: one bit flipped anywhere in 96 bits; right PDU with the wrong data-type mask | 70 | `t3_crc_ok` must refuse |
| Negative: short LC with a wrong CRC-8 | 10 | must differ |

**Result: 539 vectors, 5474 checks, 0 disagreements.** The committed `etsi_vectors.txt` is checked by `make sim` to be
byte-identical to what the generator writes now (SHA-256 `8c33e0c3…`).

The checker was itself tested. Five mutations of the vector file (a grant's emergency flag, a CG_AP frequency, every
short-LC CRC, a syscode NET, a negative vector's mask) each made exactly the mutated vectors fail (14, 1, 40, 10 and 10
of them).

Not covered by these vectors, with the reason:

| Gap | Why |
|---|---|
| MBCs of 3-4 blocks | the ETSI text is ambiguous about which bits the last-block CRC spans (ETSI_LAYOUTS.md section 8) |
| UDT and short data | not used by a listen-only radio; upstream's t3PduTest covers the encoding |
| FID 0x08 PD_GRANT (manufacturer) | proprietary, no ETSI layout |
| Authentication (6.4.8) | upstream's t3PduTest uses the standard's own table 6.15/6.16 vectors |

## 3. P2 — the engine on synthetic sites with ground truth

`simulation/t3gen` writes a site (TSCC and payload channel recordings in upstream's replay format, plus `calls.tsv`,
the ground truth of every call). `simulation/t3sim` runs the engine on it, writes an event trace (JSON lines: tune,
state, follow, SEND, summary), and compares each follow with the truth. A follow is right when the talkgroup or
individual ID, the channel and the slot match a call, and it starts while the call is on. A follow is **false** when it
matches no call the radio may follow (a group call, or an individual call to its own ID 1). The impairments use their own
random stream, so a lossy run has the same calls as a clean one.

### Scenario suite (`simulation/scenarios.txt`, `make sim`)

| Scenario | Site | Calls to follow | Followed | False | Notes |
|---|---|---:|---:|---:|---|
| clean | 180 s | 23 | 23 | 0 | |
| clean-long | 600 s | 74 | 74 | 0 | |
| loss-2pct | 2 % of bursts lost | 73 | 73 | 0 | |
| crc-5pct | 5 % with one bit flipped | 73 | 73 | 0 | max latency 2040 ms: the first grants hit |
| tscc-gap-12s | TSCC silent 12 s (> T_Nosig) | 71 | 71 | 0 | 2 calls inside the gap not expected; one hunt |
| reg-required | Aloha asks for registration | 73 | 73 | 0 | listen-only radio stays unregistered and still follows |
| private | 40 % individual calls | 59 | 59 | 0 | individual calls to others never followed |
| emergency | 30 % emergency | 73 | 73 | 0 | |
| absolute-mbc | 30 % MBC grants + CG_AP | 73 | 73 | 0 | |
| foreign-fid | 20 % FID 0x10 CSBKs | 73 | 73 | 0 | |
| heavy-loss | 8 % loss + 8 % CRC errors | 74 | 74 | 0 | mean latency 234 ms |
| other-network | radio set for NET+1 | — | 0 | 0 | never camps, never follows (as required) |
| combined | 1800 s, everything, gap, registration | 196 | 196 | 0 | |

Every scenario also checks that the engine never asked to send. Upstream's own replay test on the clean site passes its
17 checks.

### Soak (`make sim-soak`)

This is 24 simulated hours of a site with every impairment: 1 % loss, 2 % CRC errors, 20 % private, 10 % emergency,
10 % absolute grants, 5 % foreign FID, a 12 s TSCC gap at 12 h, and registration required. The engine is built with
AddressSanitizer and UBSan (`-fno-sanitize-recover`).

| Measure | Result |
|---|---|
| Records | 2,138,222 (0 unreadable) |
| Calls / to follow / followed | 10,936 / 9,885 / **9,885 (recall 1.000)** |
| False follows | **0** |
| Grants seen / follows / returns | 23,950 / 11,728 / 11,728 |
| Hunts | 2 (start, and after the 12 s gap) |
| CRC errors seen | 15,149 |
| Sends | **0** |
| Sanitizer findings | **none** |
| Latency to follow | mean 46 ms, max 3060 ms |
| Run time | about 15 s |

"Repeated" follows (1,843) are a second follow of the same call. A call whose voice is lost ends on TV_Inactive
(2.5 s) while its grant is still being repeated with Late_Entry, so the radio joins it again. This is the late-entry
behaviour working, not an error.

## 4. P3 — the whole receive path through the radio core

`tests/simcore/simCoreTest.c` includes upstream's radio-core harness unchanged, as `tests/rxonly` does. It boots the
radio, starts DMR with the simulated modem giving slot numbers only, and stages the system as the debug link would:
listen only, ID 1, monitor, the manifest's TSCC and fixed plan. It then delivers each record through
`sim_rx`/`sim_short_lc` only while the fake board radio (`hw.rx_hz`) is tuned to the record's frequency. So every retune
the engine asks for goes through `radio_sm.c` before it has any effect. Follows are read from the radio's own trunking
view (`radio_t3v`), as the UI and the debug link see them.

It is built from the RX-only overlay tree twice:

| Build | Settings |
|---|---|
| `simCoreLab` | `RFOUNDRY_LAB_NO_RF=1`, `CONFIG_DMR_TRUNK_TX=0`: the lab image's settings |
| `simCoreDefault` | patch switched off, Tier III transmit built in: upstream's default |

| Scenario (`tests/simcore/scenarios.txt`) | Lab build | Default build |
|---|---|---|
| clean 180 s | 23/23, 0 false | 23/23, 0 false |
| loss 2 % + CRC 5 %, 300 s | 36/36, 0 false | 36/36, 0 false |
| absolute MBC 30 % | 37/37, 0 false | 37/37, 0 false |
| private 40 % + emergency 30 % | 33/33, 0 false | 33/33, 0 false |
| TSCC gap 12 s | 36/36, 0 false | 36/36, 0 false |
| combined 600 s | 61/61, 0 false | 61/61, 0 false |

In every run: board `tx()` 0, never keyed, 0 bursts handed to the modem, 0 modem TX starts, 0 CSBKs sent, and 0
harness check failures. The radio core counts its CRC errors itself (116 in the combined run), so corrupted bursts do
reach the engine through the RX tap.

Negative controls (run by hand, not kept as scenarios):

| Control | Result |
|---|---|
| The radio set for another NET | never camps; both builds **FAIL** as they must (recall 0) |
| One call's talkgroup changed in the ground truth | both builds report exactly 1 false follow and **FAIL** |

So the test can fail, and a pass is not vacuous.

## 5. Findings

| # | Finding | Level | Effect |
|---|---|---|---|
| F1 | No disagreement between the ETSI field tables and the engine for any PDU the vectors cover | P1 | removes "the engine's encoder and decoder share an error" as a risk for those PDUs |
| F2 | The engine follows every followable call under 8 % loss + 8 % CRC errors, and never a wrong one | P2 | |
| F3 | The radio core passes the engine's behaviour through unchanged in both builds; the lab build sends nothing | P3 | the lab image's receive path is ready for a hardware test, as far as a host can tell |
| F4 | Earlier phases' generator faults (misaligned frames, wrong ground truth around TSCC gaps) were in the generator, not the engine | P2 | recorded so a future regression is not misread |

Nothing found here is a fault in the engine. It is still **not VERIFIED**: no row of doc 04 moves to VERIFIED on
synthetic data, because synthetic data cannot show how a real system behaves.

## 6. Status

| Item | Status |
|---|---|
| Independent ETSI vectors against the engine | VERIFIED (host) |
| Scenario suite with ground truth, event trace | VERIFIED (host) |
| 24 h soak under ASan/UBSan | VERIFIED (host) |
| Radio-core receive path, lab and default builds | VERIFIED (host) |
| In CI | P1, P2 and soak in the host job; P3 in the firmware job (workflow_dispatch) |
| Behaviour on a real Tier III system | UNKNOWN: needs an authorised recording (ROADMAP 2.2) |
| Capacity Max interoperability | NOT VERIFIED (research/13) |
| Run on a DM-32UV | NOT DONE: Go/No-Go in `hardware/windows-kit/GO_NO_GO.md` |

## 7. What only a lab can add

| Need | Unlocks |
|---|---|
| An authorised off-air recording of a Tier III TSCC + payload channel (`research/captures/README.md`) | doc 04 rows to VERIFIED via `RFOUNDRY_T3_RECORDINGS` and `t3sim`/`simCoreTest` with that manifest |
| A DMR signal generator or a test system | level R: sync, BER, short-LC delivery by the HR_C7000 |
| An authorised Capacity Max system (Open System mode) | research/13's requirements |
| A DM-32UV with full backups, on the bench | level H, after every Go/No-Go item |

## Reproduce

```sh
make sim            # vectors + upstream replay + scenario suite
make sim-soak       # 24 h, sanitizers
make test-simcore   # radio-core path (builds the RX-only overlay)
```
