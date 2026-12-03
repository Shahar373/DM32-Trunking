# Tier III lab experiment: listen only, authorised system only

**Status: NOT RUN.** Stage 9 of FIRST_HARDWARE_EXPERIMENT.md. No flash: the installed lab image (SHA-256 `d66e63a6…`)
already has the Tier III engine, with transmit not built (research/21 §1). **Tier III, Capacity Max and Capacity Plus
stay NOT VERIFIED until this plan's results are recorded, and then only for what was observed.**

## 1. Preconditions (all, or do not start)

| # | Condition |
|---|---|
| P1 | A written authorisation for the Tier III source: who operates it, the licence or exemption, the frequencies, the place. Without it, stop |
| P2 | The source is authorised equipment: a licensed Tier III system the owner is allowed to monitor, or a Tier III test set / TSCC generator operated under that authorisation. This project provides no transmitter or waveform |
| P3 | Conducted set-up where possible: source → attenuators → the DM-32UV's antenna port, or both in a shielded enclosure; the RF monitor of RF_MONITOR_PLAN.md runs on the radio's frequencies the whole time |
| P4 | RF_MONITOR_PLAN.md passed (gate G4.2), or at least run in the same session before this plan |
| P5 | The radio has a DMR ID (radio settings) or the profile has `own_id`: without one the engine does not start |
| P6 | The lab profile JSON (below) filled with the authorised system's values and `"authorisation"` |

## 2. The profile

```
py C:\dm32\DM32-Trunking\tools\dm32-t3-lab.py --dump-default > C:\dm32\lab\t3-profile.json
```

Edit: `name`, `authorisation`, `model`, `net`, `site`, `cc`, `plan` (MS TX of the first channel in Hz, first LCN,
separation code 0-7 = 5/6.25/10/12.5/15/20/25/30 kHz, `tx_low`, `split_hz`), `control` (LCNs of the TSCCs), `payload`,
`talkgroups`, `own_id`. Keep `opts` 0x21 (listen only, private calls); 0x08 (follow every talkgroup) may be added.

```
py C:\dm32\DM32-Trunking\tools\dm32-t3-lab.py --profile C:\dm32\lab\t3-profile.json --check
py C:\dm32\DM32-Trunking\tools\dm32-t3-lab.py --profile C:\dm32\lab\t3-profile.json --codeplug
py C:\dm32\DM32-Trunking\tools\dm32-t3-lab.py --profile C:\dm32\lab\t3-profile.json --stage --port COM4
```

`--stage` prints one `rfoundry_debug.py … t3 setup … --opts 0x21 --no-start` command. It writes RAM only (power-off
clears it) but it changes the radio's state: run it only at the lab, by the owner's decision, by hand. The kit's
scripts never run it.

## 3. Steps

| # | Action | Observe | Stop if |
|---|---|---|---|
| 1 | Radio on, idle; RF monitor on; `.\Watch-Dm32Tier3.ps1 -Port COM4 -Seconds 60` in a second window | `t3.built=1`, `tx_built=0`, state `off` | tx_built 1 |
| 2 | Tune the radio (VFO) to the TSCC's MS RX frequency; run the printed `t3 setup … --no-start` | its printout: `t3.on=0`, the staged syscode | an error |
| 3 | `py …\rfoundry_debug.py --port COM4 t3 start`; start `Watch-Dm32Tier3.ps1 -Port COM4 -Seconds 1800` | hunt → camped; `reg listen`; `csbk` climbing, `crc_bad` low | any TX alarm; any line on the RF monitor |
| 4 | The source grants a talkgroup call on a followed talkgroup | `grant` and `follow` events, state follow, `call` dst = the talkgroup; return to the TSCC at the call's end | as 3 |
| 5 | A grant to a talkgroup not followed; a private call to another ID | grant counted, not followed | as 3 |
| 6 | A grant to an LCN not in the plan or the channel list | `unmapped` counts; stays camped | a reset |
| 7 | The source stops the TSCC for > 5 s, then resumes | hunt, then camped again | as 3 |
| 8 | Press PTT once, on the trunked state | refusal on screen; `sent 0`; nothing on the monitor | anything sent |
| 9 | `t3 stop`; radio off | | |

Long run: steps 3-4 for 1 h with `Measure-Dm32Runtime.ps1` before and after (research/19 R4).

## 4. Pass, records, and what it shows

Pass: steps 3-8 as observed, no TX alarm, nothing on the RF monitor, no reset or crash. Keep the watcher's
`t3-events.csv` and `t3-snapshots.jsonl`, the RF monitor's traces and the lab log privately (never in Git); report
the counts and states only, never the system's identities or frequencies if the system is not the owner's.

A pass shows: **DMR Tier III listen-only operation (hunt, camp, follow, return) against that system: VERIFIED (owner,
firmware-reported + instrument)**, for that source and its configuration. It does not show interoperability with
Capacity Max or Capacity Plus (vendor protocols, research/05 and 13), registration, or any transmit function.

## 5. Without an authorised source

Nothing on air. The host replay covers the engine of the same build: `make sim`, `make sim-soak`,
`make test-simcore`; `dm32-t3-lab.py --sim` prints the commands for the default profile (t3gen's site).
