<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# System Manager profiles on the PC (Phase 10)

`tools/dm32-t3-profile.py` reads, checks and converts the on-radio System Manager's profiles **offline**. It never
opens a serial port, never writes a radio and never builds an image. Writing a profile to a radio stays a separate,
owner-approved step (the radio's own editor, or the codeplug tools); this tool only prepares and checks files.

Every file in this folder is **synthetic**: made-up names, network numbers and frequencies. None describes a real
system. Use them for development and for learning the format.

| File | What it shows | `validate` |
|---|---|---|
| `calculated.json` | a calculated plan (base, first LCN, spacing, split); channels taken from it | ready (0) |
| `table-only.json`, `table-only.csv` | an explicit table, no plan; TX unknown on some channels | ready (0) |
| `multisite.json` | two sites, each with its own channels; one site disabled | ready (0) |
| `draft.json` | model and colour code unknown, one RX unknown: stored, never started | draft (1) |
| `invalid.json` | out-of-range values, a duplicate LCN, RX out of band | not valid (2) |

## Commands

```
python3 tools/dm32-t3-profile.py validate PROFILE        # 0 ready, 1 draft, 2 not valid; reasons in plain English
python3 tools/dm32-t3-profile.py fields PROFILE          # each field: known / unknown / not applicable / required
python3 tools/dm32-t3-profile.py convert IN OUT          # JSON <-> CSV (by extension); refuses a not-valid profile
python3 tools/dm32-t3-profile.py records PROFILE [--first-entry 0x0200]   # the codeplug records, as hex JSON
python3 tools/dm32-t3-profile.py readback RECORDS [--system N] [--out FILE]   # records back into a profile
python3 tools/dm32-t3-profile.py compare A B             # field by field; exit 1 if they differ
python3 tools/dm32-t3-profile.py limits                  # the limits below
```

`records` builds the same bytes as the radio's own encoder (`core/radio/t3_profile.c` in the overlay):
`tests/sysmgr/check_records.py --roundtrip` checks every example byte for byte against the radio code built for the
host. `readback` ignores the secret keys (0x03xx) and refuses a record that says transmit.

## Profile states

| State | Meaning | Radio |
|---|---|---|
| Ready | everything the engine needs is known and valid | can be stored and listened to |
| Draft | valid as far as it goes, something required is unknown | stored; Listen refused with the reason |
| Not valid | a value is out of range or contradicts another | refused, nothing written |

Required before start: model, network, category, colour code, at least one control channel with a known RX
frequency on an enabled site (or the system-wide table), every enabled channel's RX known. A draft stores control
channels as *candidates* (not flagged control), so the firmware's loader cannot start it even if read by older code.

Never required: TX frequency (listen only; stored as unknown when not given), the calculated plan (table only is
fine), sites (a system-wide table is fine). Not applicable: transmit, registration, keys. Missing identity fields are
read as **unknown**, never filled with defaults.

## Limits

| Item | Limit |
|---|---|
| Systems (profile slots) | 8 (0-7) |
| Channels per profile | 8 (the radio reads the first 8 channel entries) |
| Control channels | 4, at least 1 to start |
| Sites per profile | 8; site ID below 2^(12 - network bits) |
| Name / site name | 1-16 / 1-12 characters |
| LCN | 1-4094, unique per site (and in the system-wide table) |
| RX | 136-174 or 400-480 MHz; unknown only in a draft |
| TX | 100-1000 MHz or unknown; never used |
| Colour code | 0-15, per channel or the system's |
| Network | tiny 512, small 128, large 16, huge 4 values |
| Options | all_call, emergency_any, monitor, no_roaming, private |
| Entry keys | 255 (0x0200-0x02FE), shared by all systems |

## CSV layout

One row per item; column `type` is `system`, `plan`, `site` or `channel`:

```
type,field,value,lcn,rx_mhz,tx_mhz,role,cc,site,site_id,enabled,from_plan
system,name,LAB TABLE,,,,,,,,,
site,,,,,,,,NORTH,1,yes,
channel,,,1,451.20000,unknown,control,system,NORTH,,,no
```

`unknown` is written out; an empty cell in an identity field also means unknown.

## Tests

`python3 -m unittest tests/tools/test_t3_profile.py` (part of `make test-tools`).
