<!-- SPDX-License-Identifier: MIT -->

# Phase 10.5: Tier III control channel and CRC investigation

| Item | Value |
|---|---|
| Radio | DM-32UV, Phase 10.3 installed (firmware `31278dd3`, codec dm32-049) |
| Development | branch `claude/wizardly-meitner-1e2y20`, base `c692909` (patches 0001-0008) |
| Symptom | with the radio ID set, Listen reaches HUNT; every control burst fails its CRC (`t3.csbk=0`, `t3.crc_bad=14320`, `t3.ticks=21020`, `t3.hunts=1`); the screen shows -40 to -80 dBm, one debug link read -101 dBm |
| New | `firmware/patches/rx-only-sysmgr/0009-Tier-III-t3_rx_diag-counts-the-modem-s-CRC-flag-agai.patch` (diagnostics only), `tools/dmr-crc-ref.py` (independent CRC reference) |
| Status | **root cause NOT determined.** No software defect found in the CRC check. The decisive check is a read-only reading on the radio (§13.1) |

Nothing was flashed or transmitted. No real network was captured. No update kit was prepared.

## 1. Executive summary

1. **The engine's CRC check is the standard one.**
   - An independent implementation (polynomial long division written from TS 102 361-1 B.3.7) agrees with the
     firmware on:
     - the published CRC-16/GSM check value;
     - Python's own `crc_hqx`;
     - all 80 CRC vectors of the upstream vector file;
     - our own synthetic CSBKs, valid and corrupted (§5).
   - The masks are the standard ones: CSBK 0xA5A5, MBC header 0xAAAA, data header 0xCCCC.
2. **The radio's counters cannot say where the CRC goes wrong.** Two very different faults give exactly the same
   `t3` counters, reproduced on the host (§10):
   - a burst received clean whose CRC octets reach the engine in another form (a fault between the modem and the
     engine);
   - a burst already bad on the air (RF, or a sender that is not standard).
3. **The radio's numbers point to a real DMR signal, decoded at the slot level.**
   - `crc_bad` counts only bursts the stack and the engine took with the profile's color code (1). Noise passes
     that filter about once in 16 (four random CC bits), plus sync and slot type.
   - The CACH AT bit was read on 66% of the slot ticks (`at_known`).
   - `t3.crc_bad=14320` over `t3.ticks=21020` slot ticks (about 10.5 minutes) is 68% of all slots: control bursts on
     both timeslots.
   - The color code and data type (Golay(20,8)) and the CACH (Hamming) decode, but the BPTC block's CRC fails on
     every burst. That suggests a systematic cause more than a weak signal. It does not prove one (§8).
4. **The one link never verified on this radio:** the HR_C7000's RX RAM delivering octets 10-11 (the CRC) as the
   standard puts them on the air.
   - On the HR_C6000 radios the same software check passes on air (`dmr_data_rx`, `dmr_signaling`: pass).
   - On the DM-32UV no CSBK or data header has ever been received and checked in software (feature matrix: not
     recorded).
   - Every host test of this path injects bursts already built by the firmware's own encoder, and so cannot see such
     a fault. This is the same trap as the radio ID in Phase 10.4.
5. **Decide it on the radio, read-only, on Phase 10.3 today (§13.1).**
   - `rfoundry_debug.py diag`, line 3, holds the modem's own count of CRC failures (`crc`).
   - If it rises with `t3.crc_bad`, the HR_C7000 itself fails the CRC: the fault is RF or the signal, not our
     software.
   - If it stays still while `t3.crc_bad` rises, the chip passes what our software fails: the fault is between them.
6. **Patch 0009 adds the `t3_rx_diag` debug link section.**
   - It counts the modem's flag and the standard check side by side, and sorts the failures by residual (missing
     mask, not inverted, swapped, another mask, scattered).
   - It counts identical repeats, and the RSSI while hunting.
   - It decides the question in one reading, and names the convention if there is one.
   - It changes nothing the engine takes.
7. **RAS is not a cause here.**
   - Access control and authentication act on messages already decoded. A listen-only radio never registers.
   - A CRC failure happens before any of that (§11).

## 2. The receive pipeline

| # | Layer | Source | Function | In | Out | HW / SW |
|---|---|---|---|---|---|---|
| 1 | RF front end | `boards/dm32/radio_dm32.c` | `status()` | antenna | RSSI 0x67, noise 0x65 | FD6818 (HW) |
| 2 | Modem | HR_C7000 | (chip) | 4FSK baseband | sync, slot type (Golay), CACH, BPTC decode, CRC-16 flag, RX RAM 12 octets | HW |
| 3 | Deframe interrupt | `drivers/modem/hrc7000/hrc7000_dmr.c` | `hrc7000_dmr_isr_*` → `rx_burst()` | RX_TYPE_INFO (0x390), RX RAM 0x160004B0 | `dmr_burst_t` in the event queue (24 deep) | SW |
| 4 | Classification | same | `hrc7000_dmr_decode()` | RX_TYPE_INFO | kind = data type, CC, sync, slot; `crc_ok` = !(CRC16 \| Golay) | SW, from HW flags |
| 5 | Soft combining | `core/dmr/fec/dmrSoftComb.c`, `hrc7000_dmr_pop()` | `dmrSoftCombTake()` | a control burst the chip failed, its soft values | the payload replaced when a combined decode scores higher; `crc_ok` stays false | SW |
| 6 | Stack | `core/dmr/call/dmr_call.c` | `rx_burst()` | burst | CC filter (`rx_cc_dropped`), then the T3 tap | SW |
| 7 | Tap | `core/radio/radio_sm.c` | `t3_tap()` | control kinds only (CSBK, MBC, data header, rate 1/2) | `t3_ms_rx()`; `t3.last_rx_op` (any CRC); **0009: `t3_rx_diag()`** | SW |
| 8 | CRC | `core/dmr/trunk/t3_pdu.c`, `core/dmr/call/dmr_lc.c` | `t3_crc_ok()`, `dmr_crc_ccitt()` | 12 octets | good / bad; bad: `crc_bad++`, dropped | SW |
| 9 | Parser | `t3_pdu.c` | `t3_csbk_parse()`, `t3_cdef_parse()`, `t3_udt_parse()` | 10 octets | `t3_csbk_t` | SW |
| 10 | Identity | `t3_ms.c`, `t3_sys.c` | `on_tscc()`, `confirm()` | C_ALOHA, C_SYS_Parms | the system code against the profile's | SW |
| 11 | State machine | `t3_ms.c` | `t3_ms_slot()`, `hunt_next()` | ticks, PDUs | HUNT → CAMPED | SW |

What has been verified where:

| Step | Host (synthetic) | On the radio |
|---|---|---|
| 1 RSSI | sim value | read, not calibrated on this radio (§6) |
| 2-4 sync, CC, slot type, CACH | driver tests on register images | yes: conventional DMR voice PASS; `at_known`, CC-filtered counts in the owner's run |
| 2-4 voice LC header octets 0-8 | yes | yes (calls shown) |
| 2-4 **CSBK octets 10-11 (CRC) in RX RAM** | **no** (tests write arbitrary octets or skip the driver) | **no** (never recorded on the DM-32UV) |
| 5 soft combining | `hrc7000DmrTest` | counters exist (`diag`, `soft` line), not read yet |
| 6-11 | yes, through the real radio core (`radioCoreTestT3m`, `t3MsTest`) | 6-8 run (counts climb); 9-11 never reached on the radio |

Unverified assumptions:
- the RX RAM octets 10-11 hold the CRC as received, mask included;
- the system sends standard ETSI CRCs;
- the soft combining never makes things worse (it replaces a payload only on a better score, and the CRC is still
  checked).

## 3. Code locations and call graph

```
HR_C7000 IRQ ─ hrc7000_dmr_isr_* ─ rx_burst() ─ hrc7000_dmr_decode()      drivers/modem/hrc7000/hrc7000_dmr.c
                                   ├ payload ← dev->buf[C7_RX_RAM + 0..11]
                                   ├ rx_crc_err++ (chip flag)                → diag line 3 "crc"
                                   └ soft_stage() (failed control bursts)    → diag "soft" line
dmr_task ─ hrc7000_dmr_pop() ─ dmrSoftCombTake()                           platform/hrc7000/dmr_glue.c
         ─ stack cb ─ dmr_call rx_burst() ─ cc_other()? drop                core/dmr/call/dmr_call.c
                                            └ rx_tap = t3_tap()             core/radio/radio_sm.c
                                                ├ t3_rx_diag()   (0009)
                                                ├ t3_ms_rx() ─ cc_ok, settle ─ t3_crc_ok() ─ crc_bad++ | csbk++
                                                │              └ t3_csbk_parse ─ on_tscc ─ confirm → CAMPED
                                                └ radio_t3v.last_rx_op
radio tick ─ t3_tick() ─ t3_ms_slot() ×n, at_known/at_busy, t3_ms_level(view.rssi_dbm)
```

## 4. HR_C7000 interface findings

| # | Question | Finding |
|---|---|---|
| 1 | Raw or decoded? | Decoded. The chip does sync, slot type, CACH, BPTC(196,96) and checks CRC-16 itself. The RX RAM holds the 12 octets after BPTC (datasheet table 53: "CSBK / headers 10 + 2"). The soft values (196 per burst) are also kept, and used only for failed control bursts |
| 2 | Error correction in the chip | Golay(20,8) slot type, Hamming CACH, BPTC (Hamming rows and columns), QR for EMB, RS(12,9) for LC. CRC-16 is only checked: `RX_TYPE_INFO` b26. The masks are written at init: CSBK 0xA5A5 (0x364), MBC 0xAAAA, data 0xCCCC (`hrc7000.c`) |
| 3 | Is the layout read correctly? | Octets 0-8 yes (voice LC on air). Octets 10-11 for a CSBK are **never verified** on this chip (§2) |
| 4 | Real modem vs simulator | The Tier III simulator injects `dmr_burst_t` built by the firmware's encoder, CRC included; the driver tests write arbitrary octets. Neither can show a layout or mask difference in the RX RAM. **The fixtures hide this link** |
| 5 | Classification | By the slot type's data type (`RX_TYPE_INFO` 11:8) with data sync. Proven sound in part by the owner's counts: the CC filter passed 14k bursts |
| 6 | Integrity info kept? | The chip's flag travels as `dmr_burst_t.crc_ok`. **The engine ignores it** and checks itself (correct, gotchas 14.1). No counter compared the two on the Tier III path until 0009 (the data service has one, `data.rx_crc_flag_mismatch`, but the tap takes the bursts before it) |
| 7 | Counters by failure kind | Before 0009: chip `crc` (all kinds, `diag`), engine `crc_bad` (after its filters). Sync loss: `diag` line 4 (`rs/lost/stale`). No per-burst comparison |
| 8 | Loss, queues, timing | Event queue 24 deep: overflow is `diag` line 8 `ov`. The engine ticks are capped at 8 per radio tick (a stall). `req_dropped=0`. No sign of loss in the owner's keys; `ov` not read yet |

## 5. Standard CRC validation

The reference is `tools/dmr-crc-ref.py`: polynomial long division over a bit list, written from the standard's text.
It shares no code with the firmware.

| Check | Result |
|---|---|
| CRC-16/GSM check value of "123456789" (published catalogue: 0xCE3C; the DMR CRC-CCITT before its mask) | reference 0xCE3C; firmware `dmr_crc_ccitt` 0xCE3C (`radioCoreTestT3m`) |
| Against Python's `binascii.crc_hqx` (another implementation) | 29 inputs agree |
| Upstream `tests/host/data/t3_vectors.jsonl`, CRC claims | 80 vectors, 0 disagree |
| Synthetic CSBKs (C_ALOHA, C_BCAST, BS_Dwn_Act, all-zero), valid | firmware accepts all |
| ... CRC without mask, not inverted, swapped, MBC mask, one bit flipped | firmware rejects all; one coincidence: the all-zero CSBK's CRC 0x5A5A reads the same swapped (a property of the vector, still valid) |
| A valid CRC with an opcode the standard doesn't use on a TSCC (29) | taken as valid, counted in `t3.csbk`, no camp (matrix D) |
| Accept invalid CRC | off in the profile (`t3.crc_taken=0`); unchanged |

Every message that fails the check is rejected. 0009 does not change the check.

## 6. RSSI findings

| Value | Source | Smoothing | Rate | Units, calibration |
|---|---|---|---|---|
| Screen RSSI (`view.rssi_dbm`, `core` section `rssi_dbm`) | FD6818 reg 0x67, `fd6818_rssi_dbm` = raw/2 - 160 | in DMR the **peak** of the last 120 ms (`rssi_held`, 5 polls) | poll 25 ms | dBm by the datasheet formula. **No board correction on the DM-32UV**; the same chip read 20-40 dB high behind a DM-1801 Pro's front end (`fd6818.h`) |
| `t3.level_dbm` (System Monitor) | the same view value | IIR 3/4 old + 1/4 new, once a frame; **reset at every tune**; skipped 60 ms after a tune | 30 ms | the same |
| Call RSSI (`dmr.rssi_dbm`) | the modem's per burst, else the held view value | deadband | per burst | — |
| Noise | FD6818 reg 0x65 + 25 | none | 25 ms | arbitrary |
| Modem sync | `diag` lines 0-4: ticks, `rs/lost/stale`, `ab` | counters | — | — |
| 0009 `t3rx.rssi_*` | `view.rssi_dbm` once a frame while hunting or camped | min, max, mean, last | 30 ms | the same |

Why -40 to -80 dBm on the screen and -101 dBm in one read:
1. **The radio was hunting.**
   - Hunting never confirms a TSCC, so the engine moves through the three control channels, 700 ms on each
     (`T3_DWELL_MS`).
   - Each has its own level: a near site, a far one, an empty frequency. The screen follows the tuned channel.
   - One debug link read lands on whichever channel is tuned at that moment.
2. **Peak hold.**
   - The screen shows the strongest of the last 120 ms. A bursty signal reads at its bursts, never at its gaps.
   - A single raw read can fall in a gap or a retune (matrix I: the view held -70 while the sim alternated -70 and
     -125).
3. **No calibration.**
   - The absolute numbers are not trustworthy on this radio. -40 dBm would be a transmitter very close by, or an
     offset error.

Not supported by the hardware data: BER, SNR, an absolute level. A high RSSI says energy is present on the tuned
frequency, nothing about decode quality. 0009's min, max and mean over the hunt show the spread. To tell which
channel gave which level, read `t3.rx_hz` with each sample.

## 7. The existing counters

| Counter | Updated | Stage | Reset | Valid only? | Counted twice? |
|---|---|---|---|---|---|
| `t3.ticks` | `t3_tick()`, `radio_t3v.ticks += n` | slot ticks from the modem (30 ms each) | engine start | — | no; capped at 8 per radio tick, so a stall undercounts |
| `t3.csbk` | `t3_ms_rx()`, `st.csbk += good` | after CC, settle, CRC | engine start | CRC-good CSBKs (MBC headers not) | no |
| `t3.crc_bad` | `t3_ms_rx()` and the UDT and MBC paths | after the CC filter (stack and engine), the 60 ms settle after a tune, killed/off | engine start | bad CSBK, MBC header, MBC as a whole, data header, UDT whole | **one burst once at most**: every path returns after counting; an MBC continuation is counted only when its header passed |
| `t3.at_known` | `t3_tick()`, per tick | CACH AT read by the modem in the last frames (`AT_FRESH_TICKS`) | engine start | ticks, not bursts | no |
| `t3.at_busy` | the same, AT = busy | — | engine start | — | no |
| `t3.last_rx_op` | `t3_tap()` | **before the CRC**: any control burst, `payload[0] & 0x3F` (octet 9 for a data header), an MBC continuation's first octet too | engine start | **no**: a failed burst's opcode is whatever its octet holds | — |
| `t3.last_rx_age_ms` | the same | the same | — | no | — |
| `t3.foreign` | `on_tscc()` | Alohas with good CRC and another system code | engine start | good CRC only | no |
| `t3.refused` | registration refused | after a registration | — | — | n/a (listen only never registers) |
| `t3.unverified` | `t3_ms_rx()` | the last PDU was taken with a bad CRC (Accept invalid CRC) | per PDU | — | — |

**Is `t3.crc_bad=14320` 14,320 different CSBKs?**
- It is 14,320 **bursts** with the right color code that failed, after the settle filter.
- On a control channel the same few CSBKs repeat, so they are not 14,320 different messages.
- Over 21,020 slot ticks that is 68% of all slots. A TSCC on one timeslot fills at most 50%, so failing control
  bursts came on both slots.
- 0009's `t3rx.rep_bad` counts how many of them were identical to the slot's last failure.

`t3.last_rx_op=0x1d` (opcode 29) is not a C_ALOHA (25). It was read from a burst whose CRC failed, so it proves
nothing about the system. 0009 adds `t3rx.good_op`, the last opcode that passed.

## 8. Confirmed defects

| # | Defect | Severity | Fixed |
|---|---|---|---|
| 1 | No counter on the Tier III path compares the modem's CRC flag with the engine's check: the radio's fault can't be placed | diagnostic | 0009 `t3_rx_diag` |
| 2 | `t3.last_rx_op` and `last_rx_age_ms` include bursts that failed their CRC; read alone they mislead | diagnostic | documented; 0009 adds `t3rx.good_op` and `good_age_ms` |
| 3 | The host fixtures never pass a control burst through the HR_C7000 driver's RX RAM into the engine; the chip's CRC octet layout is assumed | test gap | documented here; it cannot be closed without the chip (§13) |

**No defect was found in the CRC computation, the masks, the parser or the state machine.** The root cause on the
radio is not determined.

## 9. Diagnostic limitations

- `t3_rx_diag` counts what reaches the tap. Bursts the stack drops for another color code are counted only in
  `dmr_stats` (`rx_cc_dropped`).
- The chip's `crc` count (`diag`) covers every burst kind, voice included. On a control channel that is nearly all
  control bursts.
- The soft combining may change a failed burst's payload before the tap. `chip_bad_crc_ok` counts a repaired one;
  `rep_bad` can rise when combining settles on one decode. Read the `soft` line of `diag` with it.
- Residual classes describe a failure. They prove nothing about the sender without the chip flag next to them.
- RSSI is uncalibrated on this radio. No BER or SNR is available.

## 10. Proposed fixes and reproduction

0009 (diagnostics only, `CONFIG_T3_MGR`):
- the radio core's tap calls `t3_rx_diag()`;
- the debug link section 41 is `t3_rx_diag` (`dmrip` moves to 42, only in builds with it);
- docs: `docs/spec/debuglink.md`, `docs/spec/dmr-trunking.md` 6.2.

The engine's decisions are untouched. No fix to the decode chain is proposed until §13.1 says where the fault is.

Matrix (`test_t3_rx_diag`, `radioCoreTestT3m`; 3 s of one burst per frame unless said; synthetic, no RF):

| Test | Scenario | t3 (engine) | t3_rx_diag |
|---|---|---|---|
| A, E, K | valid CSBKs, one control channel | CAMPED, csbk 50, crc_bad 0 | chip_ok 50, crc_ok 50, good_op 0x19 |
| B | modem passes, CRC without mask | **HUNT, csbk 0, crc_bad 46**: the radio's signature | chip_ok_crc_bad 50, res_no_mask 50, same 49, rep 49 |
| B | ... not inverted / swapped | the same | res_not_inverted 50 / res_swapped 50 |
| B | one bit always wrong, modem flags it | **the same signature** | chip_bad 50, res_other 50, same 49, rep 49 |
| C | noise payloads, modem flags them | **the same signature** | chip_bad 50, res_other 50, same 0, rep 0 |
| D | valid CRC, opcode 29 | HUNT, csbk 46, crc_bad 0 | crc_ok 50, good_op 0x1d |
| F, G, J | a burst in three, each twice, 45/75 ms steps | CAMPED, crc_bad 0 | crc_ok = bursts |
| H | no bursts, -125 dBm | HUNT | bursts 0, rssi -125/-125/-125 |
| I | level alternating -70 / -125 per slot | HUNT | rssi max -70, mean -72 (peak hold) |
| L | three control channels, no mask | HUNT (moving), csbk 0 | chip_ok_crc_bad = bursts |
| M | the owner's shape through the System Manager (Large, 3 sites, 6 channels, 3 control, table, listen only, lab Own ID) | valid: CAMPED; no mask: HUNT, csbk 0, crc_bad 45 | chip_ok_crc_bad = bursts |
| N | 10 minutes of the radio's case | HUNT, csbk 0, crc_bad 9143, ticks >15000 | res_no_mask 10000 |
| O | nothing sent in any of it | `sim.air_count` unchanged, `t3.sent 0` | — |
| P | the independent reference | published check value and 9 vectors agree | — |

Cases B (interface), B-flip (systematic, on air) and C (noise) all give the engine's counters exactly as the radio
showed them. Only the modem flag and the residual tell them apart.

## 11. RAS and protocol compatibility

- **RAS** (registration and access control, TS 102 361-4 6.4) and **authentication** (7.10) exchange decoded
  messages: an Aloha's Mask and Service function, a C_ACKD reason, a challenge.
  - They need a CRC-good PDU first.
  - A listen-only radio never registers (`t3.sent=0`, `ra_tries=0`).
  - **RAS cannot make a CRC fail.** It is not bypassed, and there is no reason to.
- A CRC failure can mean:
  - a decode or interface fault (ours);
  - an RF fault;
  - a sender that is not ETSI standard: a manufacturer's variant with other masks, scrambling or encryption of the
    control channel.
- `t3rx.res_other_mask` and a constant `res_same` would show the first kind of variant. Scrambling or encryption would
  look like noise with the modem's flag also bad. That is unsupported, and it would stay unsupported.
- **Unsupported message** = a CRC-good PDU the engine doesn't use (matrix D): counted in `t3.csbk`, no camp. On the
  radio `t3.csbk=0`, so nothing reached that stage.

## 12. Before and after

| Item | Before (0001-0008, `c692909`) | After (0001-0009) |
|---|---|---|
| Engine behavior | unchanged | unchanged (matrix A-O as before; full suite §12.1) |
| Debug sections | ..., 40 `t3_mgr`, 41 `dmrip` | ..., 40 `t3_mgr`, **41 `t3_rx_diag`**, 42 `dmrip` |
| Widest `t3_rx_diag` reply | — | 842 B of 1002 (fits, `t3ViewTestMgr`) |

### 12.1 Regression (offline)

| Check | Result |
|---|---|
| `tests/sysmgr/run.sh` | all passed: the upstream host suite on the overlay, uiFlowTest, 440 System Manager flows (0 failed), RX-only lab and control with and without Tier III RX (12 scenarios each) |
| `radioCoreTestT3m` | 18,025 checks PASSED (the matrix of §10 and Phase 10.4's tests) |
| `t3ViewTestMgr` | 0 failures; the new section's widest reply 842 B |
| Independent CRC reference | PASS (check value, `crc_hqx`, 80 upstream vectors) |
| Profile record roundtrip | part of the suite (`t3CodeplugTest`, `t3mgrTest`): pass |
| Warnings | 0 |
| No-RF check | PASS (no transmit symbol; `tx()` 4 bytes, calls nothing) |
| Reproducible build | `.bin` identical on a second build: `d06d65d9e8d576f2…` |
| Stacks | every task fits; radio 680 B free, ui 276 B free (unchanged) |

### 12.2 FLASH and RAM

| Image | FLASH | RAM | Free in the 111-sector window (0xC000..0x7B000 = 454,656 B) |
|---|---|---|---|
| 0001-0006 (installed Phase 10.3 kit image) | 451,196 B | — | 3,460 B |
| 0001-0007 | 452,508 B | 152,832 B | 2,148 B |
| 0001-0008 | 452,804 B | 152,840 B | 1,852 B |
| **0001-0009** | **454,500 B** (+1,696) | **153,096 B** (+256) | **156 B** |

**0009 fits the 111-sector window with 156 B to spare.** Any further change will need a 112th sector, which means a
new window review. The window was not widened. If space is needed, 0009's RSSI statistics or residual classes can
be dropped (about half of it).

## 13. Laboratory validation plan

### 13.1 Now, read-only, Phase 10.3 (no flashing, no transmitting, no configuration change)

1. Start Listen as before (with Own ID). Let it hunt for a minute.
2. Read, then read again 60 s later:
   ```
   py tools\rfoundry_debug.py diag
   py tools\rfoundry_debug.py view --section t3
   ```
3. Compare the increase of `diag` line 3 (`C… D… crc… u…`) with the increase of `t3.crc_bad`:

| Δ`crc` (chip) vs Δ`t3.crc_bad` | Meaning | Next |
|---|---|---|
| about equal or more | the HR_C7000 itself fails the CRC: RF or a non-standard signal | §13.3 RF bench with a known-good synthetic TSCC |
| near 0 | the chip passes, our software fails: the RX RAM octets or the mask path | install 0009 later and read `t3_rx_diag`; a driver fix |
| in between | mixed: weak signal plus something else | 0009 |

Also note:
- line 3's `C` (control bursts) against `t3.crc_bad`: C counts every CC;
- the `soft` line;
- line 8 `ov` (queue overflow);
- `t3.rx_hz` and `rssi_dbm` from `view --section core`, two or three times, to pair each level with its channel.

Nothing here captures or stores content from the network: counters only.

### 13.2 After a future install of 0009 (needs its own approval)

Read `view --section t3_rx_diag` after a minute of hunting:
- `chip_ok_crc_bad` ≈ `crc_bad`: the interface. `res_*` names the convention.
- `chip_bad` ≈ `crc_bad` with `res_same`/`rep_bad` high: systematic on air (a variant or a stuck bit).
- `chip_bad` ≈ `crc_bad` with `res_same` near 0: noise or scrambling.

### 13.3 Closed RF bench (planned only; no transmission in this phase)

| Item | Plan |
|---|---|
| Setup | ADALM-PLUTO → fixed attenuators (≥ 60 dB total, plus the step) → dummy load T → DM-32UV antenna port; SDRplay RSP1B on the T's monitor port; screened, no antenna; lowest Pluto power |
| Signal | a synthetic TSCC: BS sync, CACH, C_ALOHA and C_BCAST of an invented system code, CC 1, built by an encoder **independent of the firmware** (`tools/dmr-crc-ref.py` CRCs, a separate BPTC and 4FSK modulator) and checked first on the RSP1B by a separate decoder |
| Steps | 1 valid TSCC, -60 dBm: expect CAMPED, `chip_ok`=`crc_ok`. 2 the same CSBK sent without the mask: expect `chip_bad` (the chip checks with the mask). 3 levels -60 to -120 dBm in 5 dB steps: where `crc_bad` begins. 4 one slot vs both slots. 5 three frequencies: the hunt and its RSSI |
| Separates | RF failure (3), modem interface (1 vs `chip_ok_crc_bad`), CRC implementation (§5 plus 1), parser (1: camps), protocol variant (only by comparison with the real system's residual classes) |
| Needs | a written approval for transmitting into the closed bench; a frequency allowed for test |

## 14. GO / NO-GO

| Item | Verdict |
|---|---|
| Root cause | **not determined**, as reported. No software defect found in CRC, masks, parser or state machine |
| Read-only check §13.1 on Phase 10.3 | **GO**: no flashing, decides chip vs software |
| Patch 0009 | **GO for review**: diagnostics only, tests pass, engine unchanged |
| Combined update kit (0007-0009) | **NO-GO** now: not prepared, as asked |
| RF bench §13.3 | **NO-GO** until a written approval for transmitting into a closed bench |
| Phase 11 | **NO-GO** until the control channel decodes (`t3.csbk > 0`) |
