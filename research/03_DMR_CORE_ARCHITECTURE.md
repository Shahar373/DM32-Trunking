# 03 — DMR core architecture of RadioFoundry on the DM-32UV

Read-only code review of RadioFoundry `a8941a69`, BOARD=dm32. Paths are relative to `upstream/RadioFoundry`. Each
statement comes from the code unless marked **[docs]**. The key claims were spot-checked against the source on
2026-12-03 (`may_send`, `key_tx`/`tx_held`, `tx_inhibit`, the non-FID-0 filter, the `data_deny` Tier III guard,
`feature-matrix.md`). Nothing here was run on a radio.

## 1. Layers

```
 HR_C7000 DMR modem (registers, ISRs)         platform/hrc7000/hrc7000_dmr.c, boards/dm32/dmr_glue.c
        │ hal_dmr_modem_t ops + events          hal/hal_dmr_modem.h (dmr_burst_t :49-63, events :65-83, ops :152-227)
        ▼
 dmr task (prio 5, 512 words, 10 ms poll)       evq 24 / txq 12
        ▼
 dmr_call (Tier II call engine)                 core/dmr/call/dmr_call.c, dmr_lc.c
        │ rx tap (first look at every burst)
        ├──► Tier III MS engine                 core/dmr/trunk/t3_ms.c, t3_pdu.c, t3_sys.c, t3_plan.c
        └──► data service (SMS, ARS, LRRP…)     dmrDataService.c
        ▼
 radio task (prio 4, 776 words, 10 ms tick)     core/radio/radio_task.c, radio_sm.c
        │ board.radio->rx()/tx()
        ▼
 FD6818 RF chip over a 3-wire bus               boards/dm32/radio_dm32.c
```

FreeRTOS, 7 priorities, 1 kHz tick. The `dmrrf` task (prio 6, 256 words) serves the modem's RF timing.

## 2. Hardware interfaces

| Interface | Where | Notes |
|---|---|---|
| DMR modem HAL | `hal/hal_dmr_modem.h` | bursts, events (sync, slot tick, CACH, short LC), TX queue |
| Radio HAL | `hal/hal_radio.h` | `rx()`, `tx()`, power, bandwidth |
| Modem ISRs | `boards/dm32/dmr_glue.c:160-168, 307-311` → `hrc7000_dmr_isr_sys` (`hrc7000_dmr.c:951-1002`) | |
| Timing constants | `hrc7000_dmr.c:60-74` | |
| RF section detect | `rf_detect`, `boards/dm32/radio_dm32.c:390-405` | set-up A, then B ([../hardware/RF_REVISION_IDENTIFICATION.md](../hardware/RF_REVISION_IDENTIFICATION.md)) |
| Board TX entry | `radio_dm32.c:575-578` | |

## 3. Burst reception path

1. The modem ISR reads `RX_TYPE_INFO` (0x390), decoded at `hrc7000_dmr.c:84-129`.
2. The slot comes from the CACH TC lock: 4 alternating bursts (`:545-570`, `slot_ts` `:720-745`). The access-type (AT)
   bit is attached in `push_tick` (`:927-947`). Payload copy `:852-869`; soft-combine staging `:774-786`.
3. The event goes into the 24-entry queue; the `dmr` task hands it to `dmr_call`'s `on_event`
   (`dmr_call.c:478-525`, an 8-entry queue).
4. The `radio` task runs `dmr_call_poll` → `rx_burst` (`dmr_call.c:1141-1190`):
   drop while transmitting → color-code filter (`cc_other` `:1135`) → **rx tap** → slot filter (`:1182-1188`,
   unless `both_ts` or SFR).
5. With Tier III running, the tap `t3_tap` (`radio_sm.c:3571-3622`, installed `:4012`) takes CSBK, MBC and UDT
   bursts and passes them to `t3_ms_rx`: CRC check (`t3_ms.c:2458-2462`), MBC reassembly (`:2430-2473`). Slot ticks go to
   `t3_ms_slot` (`radio_sm.c:4462-4480`), short LCs to `t3_ms_slc` (`:4491-4495`).
6. Otherwise: voice LC header → `rx_lc`; terminator → `rx_end`; voice → playback or late entry; CSBK through USBD →
   the data service (`dmr_call.c:1272-1277`).

## 4. CSBK and MBC handling

| Item | Behaviour |
|---|---|
| CSBK CRC | CRC-CCITT masked 0xA5A5; MBC header 0xAAAA; MBC continuation unmasked (`t3_crc_ok`, `t3_pdu.c:57`) |
| Bad CRC | dropped and counted (`crc_bad`). Optional `T3_OPT_ACCEPT_BAD_CRC` takes a PDU only when the same 12 octets were seen twice; such a PDU marks the engine `unverified`, which blocks sending |
| MBC | the continuation must follow on the same slot within 130 ms (`MBC_GAP_MS`) |
| FID | only FID 0 is parsed (`t3_pdu.c:100-104`). Exception: FID 0x08 PD_GRANT with LB=0 and LPCN 0xFFF…, an MBC header (`t3_ms.c:2436-2455`) |
| Other FIDs | counted, keep a followed call alive, two in a row while hunting name an "incompatible system", then dropped (`t3_ms.c:2476-2487`). **Manufacturer CSBKs (e.g. FID 0x10) are never interpreted** |
| UDT | header masked 0xCCCC, DPF=0, SAP=0; block CRC over all data octets |
| Short LC | CRC-8 checked by the caller; two identical foreign words needed before acting |

Opcode coverage is in [04_ETSI_TIER3_TRACEABILITY.md](04_ETSI_TIER3_TRACEABILITY.md).

## 5. Radio state management

| Item | Value |
|---|---|
| Task | `radio_task.c:46-53`: prio 4; stack 776 words with DMR; request queue 16 |
| Loop | `radio_sm_tick()` every 10 ms, `radio_sm_poll()` every 25 ms (`radio_sm.h:29,31`) |
| Top state | `RS_IDLE`, `RS_RX`, `RS_TX`, `RS_TX_DENIED` (`radio.h:45-50`) |
| DMR sub-state | `RDMR_IDLE`, `RX`, `RX_OTHER`, `TX_WAIT`, `TX`, `TX_ENDING`, `TX_DATA`, `TX_PERMIT` (`radio.h:162-170`) |
| Channel kinds | conventional (FM/DMR by `mode`), `DMR_TRUNK`, `P25`, `P25_TRUNK`, `NXDN`, `DMR_AES` (`codeplug_modes.h:35-40`) |
| Other modes | flags inside `radio_sm_t`: hotspot, SFR repeater, scan/dual watch, VFO, T3 (`t3_on`, fallback `t3_fb`), air bench, APRS RF phase |
| Requests | `radio_sm_request()` `radio_sm.c:9337`; `req_flags[]` (`:8727`) decides what each cancels (APRS, roaming, scan) |
| Tuning | `set_channel()` `:1221` → `t3_channel()` (start/keep/leave a trunked system) → `load_channel()` → `tune()` `:951` |
| Tier III lifecycle | `t3_channel` `:4114` → `t3_tick` `:4446` (start, up to 8 slot ticks, drain `T3_ACT_TUNE`/`T3_ACT_SEND`, fallback) → `t3_stop`/`t3_leave`/`t3_off` |

### Tier II call engine (`core/dmr/call`)

- Phases: `RX_VOICE`, `RX_BUSY`, `TX_ACCESS`, `TX_WAKEUP`, `TX_VOICE`, `TX_ENDING`, `TX_DENIED`, `TX_DATA`, `TX_PERMIT`
  (`dmr_call.h:205-218`).
- Timers (`dmr_call.h:38-68`): fade 390 ms, resume 1500 ms, wake-up 3 × 600 ms, repeater hold 300 ms, listen-before-talk
  120 ms direct / 180 ms repeater, repeater hang 3 s, reply window 10 s, data timeout 10 s.
- Accepting: group calls via `group_listened()` (`:552`); private calls via `rx_accept()` (`:580`); own echo dropped.
- `dmr_lc.c`: full LC, RS(12,9), embedded LC, CRC-CCITT, BS activation CSBK, talker alias, GPS.

## 6. Transmit gating, and what "RX only" really means

**Single chokepoint.** Every keying in `radio_sm.c` goes through `key_tx()` (`:1541`), which refuses when `tx_held()`
(`:1536`: `set.tx_inhibit`, a pending hardware option, or a critical battery) or the RAM test limit
`tx_limit_allows(hz)` says no, and only then calls `board.radio->tx()`.

**PTT order** (`ptt_down` `:6926`): role denies (hotspot, bench, SFR repeater) → `tx_check()` (`:1553`: INHIBIT, AM,
BCAST, MODE, AES, **RX_ONLY**, NO_FREQ, BAND, HWOPT, BATTERY, BUSY) → `t3_ptt_down` → `dmr_ptt_down` (NO_CODEC,
NO_DMR, NO_ID) → NXDN/air/P25T → FM → `key_tx()`. Board refusals become `TXDENY_REFUSED`/`TXDENY_HWOPT`.

**Three different "receive-only" mechanisms:**

| Mechanism | Scope | Enforced in | Covers |
|---|---|---|---|
| `radio_settings_t.tx_inhibit` ("refuse every transmission", `radio.h:87`) | whole radio, saved setting | `key_tx()` | **every** path. Set over the debug link; no on-radio menu was found |
| channel `rx_only` | one channel | `tx_check()` only | PTT, data service, roaming probe, SFR repeater, air bench, P25T. **Not** hotspot, APRS AFSK, CW ID |
| `T3_OPT_LISTEN_ONLY` | one trunked system (record without the TX flag, `radio_trunk_cp.c:87`, or an `rx_only` channel, `radio_sm.c:4152-4155`) | `may_send()` in the T3 engine | the engine's own CSBK/UDT/voice access |
| build `CONFIG_DMR_TRUNK_TX=n` | the whole image | `may_send()` constant false + `#if` blocks in `radio_sm.c` | T3 access, T3 voice, SUPL, gateways. **Everything else still transmits** |

**Paths that can key the transmitter** (all through `key_tx`):

| Path | Still present with `CONFIG_DMR_TRUNK_TX=n` |
|---|---|
| FM PTT, DMR Tier II voice, P25/NXDN conventional | yes |
| DMR data: SMS, ARS, LRRP, TMS ACK, automatic radio-check / call-alert replies (on by default, `radio_sm.c:3278`) | yes |
| emergency alarm and hot mic | yes |
| hotspot/MMDVM, its CW ID; SFR repeater and its CW ID | yes |
| APRS AFSK, APRS over DMR | yes |
| roaming probe (BS_Dwn_Act), P25 trunk bursts, debug-link PA key run | yes |
| T3 access CSBK/UDT (`t3_send`) | code present, unreachable |
| T3 granted voice, ALS hot mic | no |

**Finding (code review, untested): the listen-only build has a data-path hole on a trunked control channel.**
With `CONFIG_DMR_TRUNK_TX=n`, `data_deny()` loses its Tier III guard (`radio_sm.c:2809-2816`, verified) and
`data_tx_start()` loses its `data_t3_start` branch (`:3043-3047`, verified). The system's `LISTEN_ONLY` goes into the
engine options, not into the channel's `rx_only`. So on a running T3 system whose channel tag allows TX, a data-service
send (user SMS, APRS over DMR, ARS, emergency alarm) can reach `data_send()` → `key_tx()` on the frequency `t3_retune`
put in `view.ch.tx_hz`, i.e. the TSCC or payload uplink. This contradicts upstream's own statement "A system in
listen-only mode never transmits, whatever the build" (`docs/spec/dmr-trunking.md:249`) for this path.
Mitigations that exist: incoming CSBK/UDT on the TSCC are consumed by the T3 tap, so automatic replies are not
triggered there, and PTT is refused by `t3_ptt_down`. Status: **UNKNOWN in practice**; the host tests
(`test_t3_never_keys`) cover PTT only and never run a TX=n build.

**Consequence for this project's RX-only lab rule:** `CONFIG_DMR_TRUNK_TX=n` is **not** sufficient. An RX-only test
image would need `tx_inhibit` set and verified, every test channel tagged `rx_only`, and the data service's automatic
replies off, or a dedicated build-time TX kill. That is a design decision for a later phase, not implemented here.

**Follow-up (2026-12-03):** the data-service gap above is now shown by a host test: with `CONFIG_DMR_TRUNK_TX=0`,
an SMS on a Tier III control channel keys the transmitter. The lab image that blocks every path is in
[09_TRUE_RX_ONLY.md](09_TRUE_RX_ONLY.md).

## 7. Limits and known gaps (from code and [docs])

| Item | Status |
|---|---|
| Slot-timed late veto of a random access whose slot turned busy | NOT_IMPLEMENTED (`dmr-trunking.md:846`) |
| Receiver sleep for power save: dm32 has no `rx_sleep_dmr` | PARTIAL (`dmr-trunking.md:848`) |
| Blind while keyed: a P_CLEAR during own TX on the payload channel is missed | PARTIAL (`dmr-trunking.md:850`) |
| Rate ¾ data TX on the C7000 | broken **[docs]** |
| "Data and CSBK transmission on the C7000 … not on air" | **[docs]** `modem-hrc7000.md:1188` |
| Tier III on a live trunked system with a DM-32UV | not checked **[docs]** `hardware-dm32.md:1796` |
| Doc/code mismatches | LCSS handling; PA keying timing; Timer 4 vs Timer 3; refused call request denies `TXDENY_TRUNK` in code vs `TXDENY_NO_DMR` in `dmr-trunking.md` 11 |
| CPU load of the DMR path on the CK803S | UNKNOWN (no measurement in the repository) |
