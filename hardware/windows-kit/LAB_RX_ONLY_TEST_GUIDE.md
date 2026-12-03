# First lab test of the RX-only image on the DM-32UV

**For a later phase, after every gate in GO_NO_GO.md is Go and the flash itself has been approved separately.** This
phase does not flash and does not touch the radio. The steps follow upstream's `docs/testing/dm32-bringup.md`; only
the receive-side steps apply, because the lab image cannot transmit (research/09: `RFOUNDRY_LAB_NO_RF=1`,
`CONFIG_DMR_TRUNK_TX=n`, no FM tones, no DTMF, no stub entry).

Set-up: the radio on a bench with its antenna (or an attenuator into an authorised lab system); the K1 cable on the
port found by `Find-Dm32Port.ps1`; an RF monitor (spectrum analyser, SDR or service monitor) watching the radio's
transmit frequencies the whole time.

## Steps and pass criteria

| Step | What | Pass | Stop if |
|---|---|---|---|
| 1 | Boot | power latch holds, backlight, Home screen | no boot, reset loop |
| 2 | Debug link on the cable: `py tools\rfoundry_debug.py --port COM4 version` | `board=DM-32UV`, features include `HOSTLINK,DEBUGLINK`, no `USB`; the image's build ID matches the SHA-256 logged in G3.1 | other board or build |
| 3 | `... diag` | `uo 0` (no UART overruns) | |
| 4 | Data flash and calibration in `diag` | `flash 852018` (this radio's Puya part, read by the stub on 2026-12-03; DEVICE_PROFILE 2.5), `cal factory`, `txc` not 128, `rf A` or `rf B` (record which: this answers the RF-revision question) | **`cal none`**, or any other flash ID (the driver did not start the data flash): stop, compare dumps |
| 5 | FM receive (keys, encoder, squelch, a known FM signal on both bands) | audio, RSSI moves, squelch opens and closes | |
| 6 | DMR receive, conventional (a Tier II signal in the lab) | `tk` climbs, `V H T I` counters move; no codec: silent, calls on screen | |
| 7 | Tier III, listen only: select the lab system (staged over the debug link or from a codeplug system record with no transmit side) | the radio camps (`view --section t3`: state CAMPED, the system code), follows grants on the system's talkgroups, returns to the TSCC; `sent 0` | any CSBK sent (`sent` > 0), any carrier on the RF monitor |
| 8 | PTT, SMS, emergency key, radio check: each tried once on purpose | nothing on the RF monitor; the radio shows it refused | **any emission** |
| 9 | Long run, 1 h (then 8 h): `Measure-Dm32Runtime.ps1 -Port COM4 -Repeat 7 -IntervalSeconds 600` (1 h) | every task ≥ 64 B of stack left, heap least free ≥ 2048 B, no untracked task, no reset (`view --section reset`), no crash record, `uo`/`ov`/`aud`/`st` near 0 | a reset, a crash record, a threshold failed |
| 10 | Back to stock (only if the test is over or failed) | per the plan of G4.3; then the radio boots stock and receives as before | — |

## Run-time measurements (CPU, heap, stack)

There is no CPU-load figure on the DM-32UV (`configUSE_TRACE_FACILITY 0`, `FreeRTOSConfig.h:49`). What the debug
link gives, read-only, and what the kit records (`Measure-Dm32Runtime.ps1`, CSV next to its log):

| Measure | Key | Threshold | Source |
|---|---|---|---|
| least free stack of any task since boot | `tasks.min_free`, `tasks.min_task`; per task `tasks.free.<name>` | ≥ 64 B | upstream `tests/hil/test_task_stacks.py:20` |
| RTOS heap, least free since boot | `tasks.heap_min_free` (and `tasks.heap_free` now) | ≥ 2048 B | same, `:23` |
| interrupt stack never touched | `tasks.irq_free` | recorded | `debuglink_view_tasks.c:58` |
| tasks missed by the table | `tasks.untracked` | 0 | same test |
| CPU-load proxy: the longest the idle task did not run | `watchdog.max_gap_ms`; `watchdog.idle_age_ms` now | recorded; compare with the image's watchdog timeout | `docs/spec/debuglink.md` 367 |
| resets, crash record | `view --section reset`, `crash` (show only) | none | |

The static worst case for comparison is in research/08 (`make stack-check` on the same image). Upstream's HIL pytest
harness is **not** used here: it sets a RAM TX limit and may change saved settings before its tests
(`tests/hil/hil_plugin.py:58-151`).

## What this test shows, and what it does not

It shows that the lab image boots, keeps the calibration, receives FM and DMR, camps and follows on an authorised Tier
III site without emitting, and its resource margins at run time. It does not show Capacity Max interoperability
(research/13 needs a Capacity Max system in Open System Mode), nor anything about transmit.
