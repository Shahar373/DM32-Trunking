# 09 — True RX only: a lab image that cannot transmit

RadioFoundry `a8941a69`, the DM-32UV. Design and software evidence of 2026-12-03. **No RF measurement has been made.**
The software checks below show that no code path in the image reaches the transmitter. They do not show that
the hardware emits nothing. §7 lists what only a measurement can settle.

## 1. Why a new mechanism is needed

Doc 03 §6 showed that upstream's `CONFIG_DMR_TRUNK_TX=n` makes the **Tier III engine** listen-only, not the radio.
FM PTT, DMR Tier II PTT, SMS, automatic replies (radio check, call alert ack), emergency, APRS, the hotspot and
the debug link can all still key. In a TX=n build the data service can still key on a Tier III channel, and §5 shows
this in a test. Upstream's run-time `tx_inhibit` setting is a user setting: a codeplug or the debug link can clear it.

## 2. Design: four independent layers

The lab image is built from [`firmware/patches/rx-only`](../firmware/patches/rx-only/) applied to a copy of the pinned
tree ([`tools/overlay.sh`](../tools/overlay.sh); the submodule itself is never modified) and
[`firmware/configs/rx-only-lab.cfg`](../firmware/configs/rx-only-lab.cfg). The patch adds one compile-time switch,
`RFOUNDRY_LAB_NO_RF`. It defaults to 0 (`core/config.h`), and the overlay's `boards/dm32/board.mk` sets it to 1.
The patch is 5 files, +36/−4.

| Layer | Where | With `RFOUNDRY_LAB_NO_RF=1` |
|---|---|---|
| 1. Radio core | `core/radio/radio_sm.c` | `tx_check()` always returns `TXDENY_INHIBIT` (PTT and data refused, the UI says so). `tx_held()` is always true. `key_tx()`, the only caller of the board's `tx()`, returns false before anything else |
| 2. Board | `boards/dm32/radio_dm32.c` | `tx()` returns false before tuning, PLL or modem set-up. `pa_select()`, `pa_key()` and `burst_on()` call `pa_off()` and return, so both PA selects stay low and DAC B stays at 0 |
| 3. Debug link | `radio_dm32.c` `dm32_chip_reg`; `platform/hrc7000/system.c` `reg()` | FD6818 register writes and SoC register writes are refused. A write could put the FD6818 in its TX state or raise a PA select in GPIO B |
| 4. Configuration | `rx-only-lab.cfg` | everything in `dmr-minimal.cfg` (APRS, hotspot, SFR, IP gateway off), plus `DMR_TRUNK_TX=n` (SUPL and gateways follow), `FM_TX_TONES=n`, `DTMF=n`, and `STUB_ENTRY=n`, because the host link's jump to a RAM stub could run code that drives any pin |

Each layer alone blocks the known paths. Layers 1 and 2 are compiled in, so no setting, codeplug or debug-link
command can undo them. The image has to be rebuilt without the patch to transmit again.

## 3. Audit of the transmitter activation paths

Read from the pinned source (paths relative to `upstream/RadioFoundry`). Line numbers are from before the patch.

**The one software path to RF.** `board.radio->tx` is called only from `key_tx()` (`core/radio/radio_sm.c:1550`).
`key_tx()` has 12 callers:

| Caller | Line | Service | In the lab image |
|---|---|---|---|
| `ptt_down` | 7044 | FM and DMR PTT entry | refused (layer 1); its own symbol is gone |
| `dmr_ptt_down` | 2680 | DMR Tier II voice, emergency hot mic | refused (1) |
| `data_send` | 2830 | SMS, radio check, call alert, ARS, LRRP, automatic replies, Tier III data | refused (1) |
| `t3_send` | 3540 | Tier III CSBKs (C_RAND, ACKs, UDT) | compiled out (`DMR_TRUNK_TX=n`) and refused (1) |
| `roam_probe` | 5755 | roaming beacon probe | refused (1) |
| `aprs_rf_service` | 6087 | APRS | compiled out (4) |
| `air_key` | 6735 | hotspot air side | compiled out (4) |
| `p25t_burst` | 6805 | P25 trunking | compiled out (4) |
| `hotspot_arm` | 7232 | hotspot | compiled out (4) |
| `sfr_rpt_begin` | 2147 | SFR repeat | compiled out (4) |
| `cw_begin` | 7336 | CW ID | compiled out (4) |
| `bench_key` | 7590 | bench/diagnostic keying | refused (1) |

**Below the core** (`boards/dm32/radio_dm32.c`): `pa_select()` (:178) is the only code that drives a PA select pin
high. The non-zero DAC B writes (:186, :199, :217, :322, :325, :636) all sit on keying paths. The FD6818 is put in
TX by `fd6818_set_state(TX)` (:628, in `tx()`) and per DMR burst by `burst_switch` → `fd6818_dmr_burst_at(true)`
(:279, from `burst_on`). `hrc_rfburst_arm` (the per-burst DMR keying) is called only from `tx()` (:611). The HR_C7000
has no autonomous RF keying on the dm32. Its modem builds bursts, but the PA and the FD6818 TX state are driven only
by the code above.

**Bypasses that do not go through `key_tx()`:** `dm32_chip_reg` (:939, reached from `board.c:157` and
`debuglink_chipreg.c`) writes FD6818 registers. SoC `reg()` (`platform/hrc7000/system.c:78`) writes any allowed
register, GPIO B included (it refuses only while transmitting). `DL_CMD_STUB` runs host-supplied code. Layers 3 and 4
close all three.

## 4. Evidence on the linked image ([`tools/check-no-rf.sh`](../tools/check-no-rf.sh))

Run on the lab ELF by `tools/fw-variants.sh`. With `--gc-sections`, a function that no caller can reach is dropped, and
there is no LTO, so each name is one function:

| Check | lab image | minimal image (negative control) |
|---|---|---|
| absent: `key_tx`, `tx_check`, `pa_select`, `hrc_rfburst_arm`, `hrc7000_fm_tx`, `fd6818_fm_tx_prepare`, `fd6818_fm_tx_cal`, `pa_keyup_plan` | all absent | all present → **FAIL**, as expected |
| `tx()` is ≤ 8 bytes and calls nothing | 4 bytes, no calls | — |
| `burst_on()` calls only `pa_off()` | yes (8 bytes) | — |
| **result** | **PASS** | FAIL |

Still in the lab image, because the receive path uses them: `fd6818_set_state` (RX states), `fd6818_dmr_burst_at`
(the RX side of the burst switch), `fd6818_tx_audio`, `hrc_dac_b_power`, and `hrc7000_dmr_tx_begin` (modem baseband
only, with no PA or RF chip). None of them is reachable from a keying path, because those paths are gone.

## 5. Host tests: transmit attempts ([`tests/rxonly/`](../tests/rxonly/))

`rxOnlyTest.c` includes upstream's radio-core harness unchanged (`tests/host/radioCoreTest.c`: fake board radio,
simulated DMR modem, fake codeplug), builds it on the patched overlay, and runs 12 transmit attempts. A
scenario **passes in the lab build** only if the board's `tx()` is never called, the board is never seen keyed, no
tone or DTMF is generated, and the modem has no burst to send. The same scenarios are built with the switch at 0
(**control**). There, a scenario must key, or it would prove nothing. Each build is made with `CONFIG_DMR_TRUNK_TX` 1 and 0,
which gives 4 binaries and 48 runs.

```sh
make test-rxonly        # tests/rxonly/run.sh: overlay, 4 binaries, then upstream's whole host suite on the overlay
```

Result (2026-12-03), `tx()` calls / air bursts in the control build:

| Attempt | Lab TX=1 | Lab TX=0 | Control TX=1 | Control TX=0 |
|---|---|---|---|---|
| FM PTT | PASS | PASS | keys (1/0) | keys (1/0) |
| FM 1750 Hz tone burst | PASS | PASS | keys, tone | keys, tone |
| DMR Tier II PTT | PASS | PASS | keys (1/16) | keys (1/16) |
| DMR Tier II radio check (user) | PASS | PASS | keys (2/2) | keys (2/2) |
| DMR Tier II SMS | PASS | PASS | keys (2/22) | keys (2/22) |
| Automatic call alert ack | PASS | PASS | keys (1/1) | keys (1/1) |
| Automatic radio check reply | PASS | PASS | keys (1/1) | keys (1/1) |
| DMR emergency (alarm + hot mic) | PASS | PASS | keys (1/40) | keys (1/40) |
| Hotspot (MMDVM) | PASS | PASS | keys (1/0) | keys (1/0) |
| APRS over DMR | PASS | PASS | keys (1/8) | keys (1/8) |
| Tier III PTT (call request) | PASS | PASS | keys (4/4) | **refused by the engine** (0/0) |
| Tier III SMS on the TSCC | PASS | PASS | keys (6/6) | **keys (1/21)** |
| **Total** | 12/12 | 12/12 | 12/12 keyed | 11/12 keyed, 1 refused by TX=0 itself |

Two findings:

1. **The data-service gap of doc 03 §6 is real.** With upstream's `CONFIG_DMR_TRUNK_TX=0` and no patch, an SMS
   sent while camped on a Tier III control channel keys the transmitter (1 `tx()` call, 21 bursts). `TX=n` is
   therefore not enough even for Tier III. The lab image refuses it (both lab columns pass).
2. Upstream's whole host suite also passes on the patched overlay with the switch at its default of 0
   (`build/rxonly/upstream-suite.log`). So the patch changes nothing for a normal build.

The test harness was corrected once: the first radio-check scenario sent the request in the ETSI form with octet 3 =
0, which the core reads as an *answer* (`dmrDataRadioCheckKind`, `core/dmr/dmrData.c`). The control build caught it,
because nothing keyed. It now sends the FID 0x10 request form, the same one upstream's `dmrDataServiceTest` uses.

## 6. What the software evidence covers, and what it does not

| Claim | Evidence | Status |
|---|---|---|
| No radio-core path calls the board's `tx()` in the lab build | host tests, 24 lab runs + 24 controls | VERIFIED (host) |
| The keying functions are not in the lab image; `tx()` and `burst_on()` are the refusals | `check-no-rf.sh` on the linked ELF | VERIFIED (static, binary) |
| Debug-link register writes and stub entry are gone | patch + config; `STUB_ENTRY=n` in the lab `config.txt` | IMPLEMENTED_NOT_TESTED (no host test drives the board's register path) |
| The board code (`radio_dm32.c`) behaves as written | target code, not run on the host | IMPLEMENTED_NOT_TESTED |
| PA pins low and DAC B at 0 at every moment, including before `io_init` | — | **UNKNOWN** |
| The FD6818 radiates nothing in its RX states with the PA unselected | — | **UNKNOWN** |
| The PA emits nothing with select high and DAC B = 0 | — (cannot happen in this image, but it bounds the risk) | **UNKNOWN** |
| No RF at the antenna, measured | — | **NOT DONE** |

## 7. Physical RF verification (not done; needs a lab and written go-ahead)

Software verification is complete for this phase. Physical verification is a separate step, ROADMAP 3.4:

1. A spectrum analyser or SDR on a dummy load through an attenuator, covering both bands and harmonics, with
   max-hold over the whole run.
2. Press PTT on FM and DMR channels, send SMS, trigger emergency, send radio checks and call alerts *to* the radio, and
   camp on a lab TSCC with SMS attempts. These are the same 12 attempts as §5.
3. Power-on, power-off and band changes. Logic-analyser probes on PIN_UHF_PA, PIN_VHF_PA and DAC B, to bound the
   pin levels before `io_init`.
4. Pass: no emission above the analyser's noise floor that is not also there with the radio switched off.

## 8. Files

| File | Role |
|---|---|
| `firmware/patches/rx-only/0001-…patch` | the switch (5 files, +36/−4), applied by `tools/overlay.sh` with a fixed identity, so the overlay commit is always `4aee72f3` |
| `firmware/configs/rx-only-lab.cfg` | the lab switch set |
| `tools/overlay.sh` | patched copy of the pinned tree; the submodule untouched |
| `tools/check-no-rf.sh` | the binary check of §4 |
| `tests/rxonly/rxOnlyTest.c`, `rxonly.mk`, `run.sh` | the host tests of §5 |
