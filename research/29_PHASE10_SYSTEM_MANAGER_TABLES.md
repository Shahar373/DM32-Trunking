<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# 29 — Phase 10: explicit channel tables, unknown fields, sites, PC profiles, monitor, update plan

Phase 10 extends the on-radio System Manager (overlay patch 0004 on `rx-only-sysmgr`) and its PC tools. All work was
done offline. Nothing was flashed, no radio or live system was touched, and no transmit path was added. Upstream stays
pinned at `a8941a69`, unmodified.

Labels as in [`docs/FEATURE_MATRIX.md`](../docs/FEATURE_MATRIX.md). The Phase 10 additions are
**IMPLEMENTED_NOT_TESTED** on the radio. Tier III interoperability with a real system stays **NOT VERIFIED**.

## 1. Starting point: the installed Phase 9 image (owner-reported)

| Item | Result |
|---|---|
| Firmware | Git `4dd4e9d4`, codec `dm32-049`, merged image `af98e843…6b9e` |
| Program flash verification | PASS |
| System Manager UI on the radio | PASS |
| Profile persistence | tested by the owner |
| Conventional DMR audio | PASS: 2 calls, 48 bursts, 144 voice frames, 0 lost |
| External RF test | operator-reported PASS 14/14; measurement documentation limited |
| Firmware TX counters | 0 |
| Heap minimum free / audio stack free / watchdog max gap | 4960 B / 3700 B / 423 ms |
| Crash records | none |
| Tier III interoperability | **NOT VERIFIED** (no authorised live system) |

These are the owner's reports. This repository holds no logs of them. The rollback target of Phase 10 is this image,
`af98e843` (the owner's file, never in Git). The older fallback `658c180f` stays as described in
`hardware/install-kit/BASELINE.md`.

## 2. Explicit channel table (Objective 1)

| Capability | Radio (overlay 0004) | PC (`dm32-t3-profile.py`) |
|---|---|---|
| Calculated plan (base TX, first LCN, spacing, split, TX below RX) | kept from Phase 9 | yes |
| Table only (no plan) | Plan base TX: hold OK = remove the plan; with plan channels it asks first (Keep frequencies / Set RX unknown / Keep the plan, Phase 10.2, [29b](29b_PHASE10_2_PLAN_BUG.md)); plan rows show "Not used" | `"plan": null` |
| Direct RX entry | Channel → RX frequency, typed in kHz steps | `rx_mhz` |
| Manual LCN → frequency | LCN, RX, TX per channel | yes |
| Control / traffic role | Role row | `role` |
| Multiple control candidates | up to 4 (`T3P_CTRL_MAX`) | yes |
| TX frequency unknown | shown "Unknown (not used)"; stored as 0 | `"unknown"` |
| Add / edit / delete | Channels list → Add channel / a channel → Apply / Delete (OK twice) | JSON/CSV |
| Duplicate LCN | refused per site (and per system-wide table) | refused |
| Invalid frequency | RX outside 136-174 / 400-480 MHz refused; TX outside 100-1000 MHz refused | the same |
| Channels per profile | 8 (`RADIO_T3_CHANS`, the engine's table) | 8 |

Nothing is filled in for the user. A channel from the plan that the plan cannot resolve shows "Unresolved (no plan)"
and makes the profile a draft; it is never given a computed out-of-range value (Phase 10.2, [29b](29b_PHASE10_2_PLAN_BUG.md)).
An unknown RX makes the profile a draft. No default frequency is ever substituted.

Records: each channel is one codeplug entry (class CHANNEL), with this body:

- `lcn u16`, `rx u32`, `tx u32`, `cc`;
- flags: CONTROL `0x01`, CAND `0x10` (control candidate in a draft), PLAN `0x20` (frequencies from the plan).

Existing entries are rewritten in place (`CODEPLUG_KV_HEAD`), so a PC tail survives. New ones take free keys. Removals
go into the same journaled write as the record.

## 3. Unknown fields and drafts (Objective 2)

| Field | Status kinds | Required before starting |
|---|---|---|
| Name | known | yes (never empty, even in a draft) |
| Model, network, category, colour code | known / unknown | **yes** |
| Own ID | known (0 = the radio's DMR ID) | — |
| Calculated plan | known / not applicable (table only) | no |
| Sites | known / not applicable (any site) | no |
| Each channel's RX | known / unknown | yes, for every channel that would be read |
| Each channel's TX | known / unknown | no (listen only: never used) |
| Transmit, registration, keys | not applicable | never (refused if set) |
| At least one control channel on an enabled site (or system-wide) | — | yes |

Two checks:

| Check | Refuses |
|---|---|
| `t3p_check_store` | anything out of range or contradictory: storing is refused |
| `t3p_check` | anything the engine needs and does not have: it may be stored as a draft, but it does not start |

The draft guard is in the record, not only in the UI:

- a draft's control channels are written as candidates (CAND, not CONTROL);
- the loader, unchanged from upstream, finds no control channel, so `usable()` is false and the system never
  starts.

Unknown markers in the record are model `0xFF`, net `0xFFFF`, category 0 and cc `0xFF`. The radio shows "Draft"
in the systems list and gives the reason on the Status row. Listen on a draft is refused with a toast.

Not weakened: system identity validation (model/net/site bits) and the CSBK CRC path (untouched engine). The RX-only
protections are untouched too: patch 0001, `check-no-rf` PASS, transmit options refused by `T3P_ERR_OPTS`, and the
record's TX bit is never set.

## 4. Sites (Objective 3)

| Item | Implementation |
|---|---|
| Site name | 1-12 characters, keypad text entry |
| Site ID | below 2^(12 − network bits) (the model's site field) |
| Control candidates per site | channels with Site = this site and Role = control |
| Per-site channel table | channel `group` = the site's group (0-7); `0xFF` = system-wide |
| Enable / disable | site entry flag `0x10`; a disabled site's channels are **not loaded** (loader patch, `radio_t3_load` and `usable()`) |
| Delete | only with no channels (`Its channels first: move or delete them`); OK twice |
| Validation | unique ID, unique name (PC), a channel's site must exist, one LCN at two frequencies across enabled sites = draft, every site disabled = draft |
| Preserving records | edits rewrite only the entries the editor holds; plan rows, channels past 8, short entries and PC tails are kept (`kept` count shown by the PC read-back) |

A Phase 9 record that lists site IDs, but has no site entries, opens with those sites as "SITE <id>". The first
site entry the editor saves replaces that list.

Loader stack: `off_groups` is `always_inline` and uses the caller's entry and body buffers. The start-up task's
deepest path grew by 4 bytes, from 2036 to 2040 (§9).

## 5. Monitor (Objective 5)

| Row | Source |
|---|---|
| State | engine state (hunting, on control channel, following, …) |
| Profile | the selected profile's name and system identity (synthetic or authorised lab) |
| Control ch | LCN and colour code of the TSCC |
| Tuned | frequency and timeslot |
| Call | talkgroup only; a private call shows "Private call" with **no IDs** |
| RSSI | dBm |
| CSBK CRC ok / bad | good-CRC CSBKs / bad-CRC CSBKs |
| Grants / followed | grants seen / grants followed |
| Unmapped grants | grants to an LCN not in the table |
| Returns to control | returns after a call |
| Hunts, Other systems | hunt count, CSBKs of another system |
| RX only | "Yes" when the TX engine is not built or the profile is listen-only |
| TX sent | the firmware's TX counter (0) |

Source subscriber IDs were removed from the view (`call_src`), so the monitor does not collect them. Everything stays
on the radio's screen. Nothing is logged or sent.

## 6. PC profile tools (Objective 4)

`tools/dm32-t3-profile.py`, documented in [`docs/sysmgr-profiles/README.md`](../docs/sysmgr-profiles/README.md):

- validate (exit 0 ready / 1 draft / 2 not valid, readable reasons);
- fields;
- convert (JSON ↔ CSV);
- records;
- readback (ignores 0x03xx keys, refuses transmit);
- compare;
- limits.

Offline only: no serial port, no radio. Writing a profile to a radio stays separate.

Checks:

- `tests/tools/test_t3_profile.py`: 29 tests;
- `tests/sysmgr/check_records.py --roundtrip`: every example is encoded by the radio's own C code built for the host,
  byte for byte, with the same ready/draft verdict. 5 of 5 profiles match.

Synthetic fixtures:

| Fixture | Shows |
|---|---|
| `calculated` | a calculated plan |
| `table-only` (JSON and CSV) | an explicit table, no plan |
| `multisite` | two sites, one disabled |
| `draft` | unknown fields: stored, never started |
| `invalid` | values that are refused |

## 7. UI/UX (Objective 6)

Editor rows, top to bottom:

- Status (Ready / Draft / Not valid, OK = why);
- Name, Model, Network, Category, Color code, Own ID;
- Channels, Sites;
- Plan base TX, First LCN, Spacing, Split, TX below;
- the options (Monitor, Private calls, All-call, Emergency any TG, All talkgroups, No roaming);
- Transmit (fixed "Never (listen only)");
- Save.

Channels and Sites open lists in place of the editor, and BACK returns to the row it came from. The UI stack depth
stays within upstream's 6 levels.

| Behavior | How |
|---|---|
| Edit a value | OK, then 0-9 types; out-of-range input gives a toast and no change |
| Delete a record | OK twice ("OK again: delete"); moving away disarms |
| Mark unknown | hold OK on Model / Network / Category / Color code, a channel's RX or TX; a channel's color code: hold OK = the system's |
| Table only | hold OK on Plan base TX (asks first if channels use the plan; Phase 10.2) |
| Errors | short toasts in plain English (`That LCN is already in the table`, `RX outside 136-174 / 400-480 MHz`, `At most 4 control channels`, `Table full: the radio reads 8 channels`) |

The screens are in [`docs/sysmgr-screens`](../docs/sysmgr-screens/README.md): 30 host renders at 240×320.
`t3mgrTest` runs 203 flows in two geometries (240×320 and 160×120), 0 failed. Translations (es, fr, it, zh) are
pending, as in Phase 8: `i18n.py --check --allow-pending` passes.

## 8. Update and rollback plan (Windows)

The plan is in [`docs/sysmgr-update-plan.md`](../docs/sysmgr-update-plan.md). It moves the radio from `af98e843` to
the Phase 10 application with the same codec slot, and rolls back to `af98e843`.

Tools:

- `hardware/sysmgr-kit/SYSMGR_UPDATE_MANIFEST.txt`: the Phase 10 image, its baseline and keep-from. The Phase 9
  `SYSMGR_MANIFEST.txt` is unchanged.
- `tools/make-sysmgr-package.sh --update` (`make sysmgr-package`): package and layout check.
- `tools/dm32-sysmgr-update-prep.py`: on the owner's PC, offline. It derives the update image from the installed
  image's slot (no stock file), checks it, and rehearses on upstream's FakeRadio:
  - a: update;
  - b: interrupted, then completed;
  - c: interrupted, then rolled back;
  - d: refusals;
  - e: rollback;
  - f: rollback interrupted;
  - g: stock;
  - h: older fallback;
  - i: update, rollback, update.

`tests/tools/test_sysmgr_update_prep.py` runs all of them on a synthetic codec, with the real lab, Phase 9 (`bbcce04a`)
and Phase 10 images when the build has them. Results with the real images:

- the derived update image equals upstream's merge from the codec bytes;
- the update rewrites 110 application sectors, 0xC000..0x7A000, and nothing else.

Phase 10.1 wrote the Windows scripts: [`research/29a`](29a_PHASE10_1_UPGRADE_KIT.md). It also added patch 0005, so the
Phase 10 image of this page (`d88f8bd5…e020`) is **superseded** by `4e1d0140…0765` (firmware `928a40b9`), and the
update is limited to 110 sectors by `--keep-from 0x7A000`.

Reproducing the Phase 9 image `bbcce04a` now needs the Phase 9 commit (`4dd4e9d4`): this branch builds the Phase 10
image.

## 9. Memory and stack (static: linker map, `stack-check.txt`)

| Item | Phase 9 `bbcce04a` | Phase 10 | Δ |
|---|---|---|---|
| Image (FLASH) | 442,532 B (49.11 %) | 449,416 B (49.87 %) | +6,884 B |
| Application end / last sector | 0x780A4 / 0x79000 | 0x79B88 / 0x7A000 | +1 sector |
| Free below the codec slot 0xE8000 | 458,588 B, 111 sectors | 451,704 B, 110 sectors | −1 sector |
| RAM (static) | 150,488 B (71.17 %) | 152,752 B (72.24 %) | +2,264 B |
| MODEM_BSS | 6 KB | 6 KB | 0 |
| Codec windows (run, tables, modem SRAM) | = lab image | = lab image | identical (checked) |
| start task free | 328 | 324 | −4 |
| radio task free | 684 | 680 | −4 |
| ui task free | 276 | 276 | 0 |
| audio task free | 1616 | 1616 | 0 |
| other tasks, IRQ, start-up | — | — | unchanged |

The RAM growth is the editor's static state:

- the profile being edited and a trial copy (`t3p_t` ≤ 480 B each, checked by a test);
- the entry index table;
- toast text.

The UI keeps no state on its stack. Run-time heap and stack on the radio were not measured for Phase 10. The Phase
9 run-time figures (heap minimum 4960 B, audio stack 3700 B) are the owner's.

## 10. Regression

All runs were made here, offline, on 2026-12-04, with the final patch 0004 (overlay `ee1659eb`).

| Target | Result |
|---|---|
| `make fw-variants-repro` | every variant identical twice; lab `d66e63a6` unchanged; sysmgr `d88f8bd5…e020`; 0 warnings; `check-no-rf` PASS |
| `make test-sysmgr` | `t3mgrTest` 203 flows, 0 failed; records 3/3; round trip 5/5; `uiFlowTest` PASSED; rxOnly 4 × 12 scenarios PASSED; i18n in step (translations pending); upstream suite on the overlay PASSED |
| `make check` | pin clean, `repo: ok` |
| `make test` | t3 host tests PASSED |
| `make test-tier2` | 24 tests, 0 failed |
| `make test-rxonly` | 4 × 12 scenarios PASSED; upstream suite on the patched tree PASSED |
| `make test-simcore` | 14 runs PASS, 0 FAIL |
| `make test-tools` | 200 tests OK (after updating `test_repo_manifest` for the Phase 10 build; first run: 1 expected failure, §8) |
| `make sim`, `make sim-soak` | all scenarios passed; 24 h soak PASS |
| `make test-all` | upstream host suite PASSED (0 failures) |
| `make sysmgr-package` | layout check: codec windows identical to the lab image; application to 0x7A000; package `dm32-rx-only-sysmgr-p10-d88f8bd5.zip` |

| Preserved | How checked |
|---|---|
| FM and conventional DMR receive | upstream suite on the overlay; DMR receive code untouched by 0004 |
| NRF-049 codec compatibility | codec windows identical to the lab image's; slot untouched; update image = app + installed slot |
| Profile persistence (Phase 9 profiles) | records layout unchanged; `t3mgrTest` reads Phase 9 records, keeps PC tails |
| Bootloader, calibration | never in any write (`--keep-from`, rehearsals with a marked calibration page) |
| RX-only | patch 0001 unchanged; `check-no-rf` PASS; TX options refused; rxonly tests |
| Rollback baseline | `af98e843` in `SYSMGR_UPDATE_MANIFEST.txt`; rehearsals e/f |
| Baselines | lab `d66e63a6` rebuilt identical; codec `658c180f`, recovery `b6a58567` manifests unchanged |

## 11. Implemented, simulated, physically verified

| Capability | Implemented | Simulated / host-tested | Physically verified |
|---|---|---|---|
| Phase 9 System Manager + codec image | yes | yes | **yes (owner)** |
| Explicit channel table on the radio | yes | yes (`t3mgrTest`) | no |
| Unknown fields, drafts | yes | yes | no |
| Sites, disabled sites not loaded | yes | yes (loader mirror in the sim) | no |
| Enhanced monitor rows | yes | yes (simulated counters) | no |
| PC profile tools | yes | yes (byte-identical to the radio's C) | n/a (offline) |
| Phase 10 update / rollback preparation | yes | yes (emulated radio) | no |
| Phase 10 Windows write scripts | yes (Phase 10.1) | yes (Windows CI, emulated radio) | no |
| Tier III on a live system | engine yes | yes (simcore, ETSI vectors) | **no** |
| Capacity Max / Capacity Plus | — | — | **no** (never claimed) |
