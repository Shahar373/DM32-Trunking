<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10.2: plan removal shows wrapped frequencies (bug report and fix)

Status of the fix: **IMPLEMENTED_NOT_TESTED** on the radio. Host tests: VERIFIED (section 6). The corrected image is
built and reproducible, **not packaged and not flashed**.

## 1. Report

Seen on the owner's DM-32UV running the System Manager overlay at `928a40b9` (image from `4e1d0140`), with a
synthetic lab profile that had one channel from the calculated plan (LCN 1).

| Step | Action |
|---|---|
| 1 | Tools → Trunked systems → the profile → Edit |
| 2 | Category: hold OK (Unknown) |
| 3 | Plan base TX: hold OK (table only) |
| 4 | Channels → the existing channel |

| Field | Shown on the radio |
|---|---|
| Status | Not valid |
| Error | Channel not on the plan |
| LCN | 1 |
| RX frequency | 4289.9673 MHz |
| TX frequency | 0.00001 MHz |
| From plan | On, drawn dimmed, could not be changed |

Labels were also cut on the radio ("Pla… TX", "Transmit", "TX frequency", "Category" next to "Unknown (needed)").

## 2. Reproduction (host)

`tests/host/t3mgrTest.c` flow `p102-reported` runs the four steps on the `planlab` fixture (one profile, plan base
455.000 MHz, split 5 MHz, LCN 1). On `928a40b9` it shows the same values as the radio. The fixture `base_10hz`
reproduces the stored state directly.

## 3. Root cause

Three defects in the overlay (patches 0002-0005), none in the upstream engine.

| # | Where | Defect |
|---|---|---|
| 1 | `ui_t3mgr.c` `ed_num_keep` | Plan base TX accepted any number. A slip ("1", OK) stored a base of 10 Hz. |
| 2 | `t3_profile.c` `t3p_lcn_hz` | 32-bit arithmetic with no range check. With base 10 Hz and split 5 MHz: `rx = 10 - 5000000` wraps to 4 289 967 306 Hz. `sb_freq` prints 4289.9673 and 0.00001: the radio's exact values. |
| 3 | `ui_t3mgr.c` hold OK on Plan base | Set `base_hz = 0` but left the channel's computed (wrapped) RX/TX and `plan = true`. The check then gave `T3P_ERR_PLAN` ("Channel not on the plan"); the From plan row was dimmed when no plan exists, so the user could not recover. |

What held: `t3p_check_store` refused the profile (band, TX range, plan), so `t3p_encode` wrote nothing and the
codeplug was not corrupted. The upstream fixed-plan lookup (`t3_fixed_lookup`) already guards `split > tx`.

What did not: `radio_sm.c` `t3_retune` tuned any `rx_hz` given to it, with no band check. No path reached it with
the wrapped value (storage refused it), but nothing stopped one.

The cut labels: the DM-32UV uses the big font (9 px) with a 10 px bezel. `t3mgrTest` only rendered 240×320 with the
standard font, so the cuts never showed in tests.

## 4. Audit

| Item | Finding | Fix |
|---|---|---|
| `t3p_lcn_hz` | unsigned underflow (`tx - split`), overflow (`base + n·sep`) | 64-bit math; refuses base outside 100-1000 MHz, LCN 0 / > 4094 / below first, spacing code > 7, TX > 1000 MHz, `split >= tx`, RX > 32 bits |
| `t3p_apply_plan` | wrote any computed value | writes 0/0 (unknown) when the plan does not resolve |
| `t3p_check_store` | base not range-checked | new `T3P_ERR_PLAN_BASE` ("Plan base not 100-1000 MHz") |
| `t3p_settle` (load) | stored channel kept `plan = true` with no plan | a channel that does not resolve goes off the plan, keeps only in-band stored values, else unknown |
| `typed()` / number entry | 32-bit multiply could wrap past 9 digits | saturating 64-bit; frequency rows take 8 digits |
| `t3_retune` | no band check | refuses `rx_hz` outside the board's RX bands, counts `t3_tune_refused` |
| PC tool `dm32-t3-profile.py` | same plan math | mirrors every guard above |
| Sentinel 0 | 0 is "unknown" for RX/TX and "no plan" for the base | kept; every reader now checks it before arithmetic |

## 5. Fix (overlay patch 0006)

`firmware/patches/rx-only-sysmgr/0006-System-Manager-plan-removal-no-wrapped-frequencies-D.patch`.

| Behavior | Now |
|---|---|
| Plan base entry | 100-1000 MHz only; otherwise toast "Base: 100-1000 MHz, 8 digits", no change |
| Hold OK on Plan base, no plan channels | plan removed, toast "Plan removed" |
| Hold OK on Plan base, N plan channels | new screen "Remove plan (N)": **Keep frequencies** (each channel becomes a typed channel with its current valid values), **Set RX unknown** (a valid draft), **Keep the plan** (or BACK) |
| A plan channel the plan cannot resolve | RX/TX "Unresolved (no plan)", From plan "On, no plan", both WARN; never a number |
| From plan row | can always be turned off; turning on needs a valid base |
| A stored profile with no plan / a bad base (another tool) | loaded with those channels off the plan; toast "No plan: channels off it (N)"; garbage values dropped to unknown |
| Storage | an unresolved mandatory value is a draft (RX 0), never a computed value |
| RF | `t3_retune` refuses out-of-band frequencies |
| Labels on the DM-32UV | shorter alternates ("Unknown", "Never", "Table only", "CRC ok / bad", "Grants/followed"); no cut text |

RX-only protections and approval gates are unchanged: no TX path, `Transmit: Never` fixed, the lab no-RF patch (0001)
and the approval helper untouched.

## 6. Regression results (host, offline, synthetic fixtures)

| Suite | Result |
|---|---|
| `t3mgrTest` (3 geometries incl. DM-32UV 240×320i10×5, any cut text fails) | 401 flows, 0 failed |
| `t3mgrTest` unit checks: plan edges (17 cases), unresolved values, storage guard, drop plan, migration (4 cases) | PASS |
| `radioCoreTest` `test_t3_band_guard` (fails without the guard) | 7166 checks PASS |
| upstream `uiFlowTest`, `rxOnlyTest` ×4 | PASS |
| `i18n.py --check --allow-pending` | PASS |
| `tests/tools` (all PC tools; `test_t3_profile.py` 42 incl. the new `PlanEdges`) | 223 tests PASS |
| firmware variants, zero warnings, reproducible | see section 7 |

## 7. Corrected build

`make fw-variants-repro` with the pinned upstream `a8941a69` and patches 0001-0006 (overlay commit `31278dd3`):

| Item | Value |
|---|---|
| `rx-only-sysmgr` image | `7ef684f5eaabdcef1feae4ee6510b2266ff12569151add1a6ffc47c90e612ee9`, 451,196 B, firmware `31278dd3` |
| Reproducible | second build: `.bin` and stripped ELF identical (the debug ELF and map differ by build path, as before) |
| Warnings | 0 |
| No-RF check | PASS |
| Memory | FLASH 451,196 B (50.07 %, +1,620 B over `4e1d0140`), RAM 152,784 B (72.24 % → 72.25 %, +32 B) |
| Static stack free | start 324, radio 680, ui 276, audio 1616 B: unchanged |
| Program flash | 0xC000..0x7A27C: below the codec slot (0xE8000) with 449,924 B free. It needs **111** sectors, one more than `4e1d0140` (110) |

**Update window.** The reviewed Phase 10.1 kit pins `keep-from: 0x7A000` and `update-sectors-max: 110`. The corrected
image passes 0x7A000 by 636 B, so a kit built from it would have the window 0xC000..0x7B000 (111 sectors,
`--keep-from 0x7B000`), which `dm32-sysmgr-update-prep.py` derives from the larger image. Sector 0x7A000 lies
between the application and the codec slot (one of the empty sectors the Phase 10.1 kit refuses to write). That is a change to a reviewed safety
limit: it needs its own review, rehearsal and approval.

The update kit and its manifests (`SYSMGR_UPDATE_MANIFEST.txt`) still describe `4e1d0140`; they were **not** changed. A new kit from the
corrected image needs its own review, rehearsal and owner approval before any flash.

## 8. Physical status

| Item | Status |
|---|---|
| Bug seen on `928a40b9` | observed by the owner |
| Fix on the radio | IMPLEMENTED_NOT_TESTED |
| Radio label fit | IMPLEMENTED_NOT_TESTED (host render at the radio's geometry only) |
| Tier III, Capacity Max, Capacity Plus | not verified |

## 9. Proposed radio check (for a future kit, not part of the `928a40b9` acceptance plan)

| Check | How | PASS when |
|---|---|---|
| Plan removal | the report's four steps on a synthetic profile with one plan channel; then each choice of "Remove plan (1)" in turn | no frequency outside the bands is ever shown; Keep frequencies: the channel keeps 450.00000 MHz, From plan Off; Set RX unknown: DRAFT, RX "Unknown (needed)"; Keep the plan: no change |
| Slip on Plan base | type `1`, OK | refused with "Base: 100-1000 MHz, 8 digits"; the base is unchanged |
| Label fit | every System Manager screen | no label or value cut ("…") |
| RX only | as check L | TX counters 0 |
