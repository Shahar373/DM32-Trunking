<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# Phase 10.4: Tier III start-up investigation (Listen → State: OFF)

The owner's report: on the physical DM-32UV, choosing **Listen** in the System Manager leaves the System Monitor at
`State: Off`. It never shows Hunting.

This phase traces the whole start-up chain, reproduces the failure on the host and fixes it in an overlay patch (0007).
- **Nothing was flashed.** Nothing was transmitted. The radio's configuration was not touched.
- Only synthetic profiles were used.
- The RX-only protections, the codec, RAS, authentication and access control are unchanged. No protocol feature was
  added. The write window is unchanged. No update kit was prepared.

| Item | Value |
|---|---|
| Baseline on the radio (owner's report) | Phase 10.3, firmware `31278dd3`, codec `dm32-049`, merged image `0a261aa4…a756`, program flash `60aa73a6…b015`, all hardware tests PASS |
| Owner's profile | explicit channel table, no plan, 3 enabled sites, 6 channels, 3 control channels, Large model, RX-only |
| Diagnostics before Listen (owner) | `t3.built=1 t3.tx_built=0 t3.on=0 t3.state=off t3.ticks=0 t3.csbk=0 t3.grants=0 t3.hunts=0 t3.sent=0 t3.ra_tries=0` |
| Diagnostics after Listen | **none yet**. A display-only fault was therefore kept open until the host reproduction (§4) |
| Fix | `firmware/patches/rx-only-sysmgr/0007-System-Manager-Listen-survives-a-scan-dual-watch-and.patch`, overlay HEAD `da8f8f9f` |
| Status | the fix is IMPLEMENTED_NOT_TESTED on the radio. The cause is reproduced on the host and **not yet confirmed on the radio** (§1) |

## 1. Root cause

The failure was reproduced end to end on the host, through the real service, loader and radio core (§4). The cause
found: **the engine starts, then is stopped a moment later by the radio core itself.**

Listen starts the Tier III engine *untagged*, on whatever conventional channel the radio is on. Any later
`set_channel()` to a conventional channel calls `t3_channel()`, which calls `t3_off()`. Three paths do that without
the user doing anything:

| # | Path | When | Host result before the fix |
|---|---|---|---|
| 1 | **Zone scan** running when Listen is pressed | the next scan step, about 150 ms after the start | `t3.on=0`, `t3.state=off`, `t3.hunts=1` |
| 2 | **Dual watch** running when Listen is pressed | the next alternation (`dual_tune`) | the same |
| 3 | **A codeplug reload** while listening | a setting changed, a CPS or zone write, a new radio ID: `reload()` → `select_position()` → `set_channel()` | Off for good after the reload |

**Dual watch survives a power cycle.** `SETTINGS_DUAL_ON`: "it ran at power off, and comes back at power on". So a
radio left in dual watch fails at every Listen, after every restart. That would give exactly the owner's symptom.

**What is not yet known:** whether the owner's radio was scanning or in dual watch. Phase 10.3 has no key that records
why the engine stopped. So this is the **reproduced, most likely cause**, not a cause confirmed on the radio. §10 gives
the read-only commands that settle it on the radio as it is, without a new image:
- `scan≠off` or `dual.a≠-` before Listen, and after Listen `t3.on=0` with `t3.hunts≥1`: cause 1 or 2, confirmed;
- `t3.hunts=0` after Listen: the engine never started, which is a different fault (§10 table).

The other suspects were ruled out on the host (§5). None of them reproduces.

## 2. Exact code locations (upstream pin `a8941a69` + patches 0001-0006)

| Step | Location | What happens |
|---|---|---|
| Listen | `core/ui/ui_t3mgr.c` `act_select()`, case `A_LISTEN` | running: stop. TX flag: toast. Not usable: draft toast. Else `ui_svc_t3m_select(n)`, then push `t3-monitor` |
| Service | `core/ui/ui_svc_t3m.c` `ui_svc_t3m_select()` → `post(select_job)` | refused when a storage job runs or the codeplug is foreign |
| Job | `ui_svc_t3m.c` `select_job()` (housekeeping task) | `radio_t3_load(n, radio_t3_staged())`. On failure: "System not usable" toast. Else `T3_OPT_LISTEN_ONLY`, then `radio_req_t3(RADIO_T3_START)` |
| Loader | `core/radio/radio_trunk_cp.c` `radio_t3_load()` | the record, sites, key, channels (disabled-site groups skipped), control candidates (≤4); true when `nctrl>0` |
| Queue | `core/radio/radio_task.c` `radio_req_t3()` → `post(RREQ_T3)` | a full queue is counted in `req_dropped` |
| Start | `core/radio/radio_sm.c` `t3_start()` → `t3_begin()` | `nctrl==0` or no ID: `unavail=1`, stays Off. Else `t3_on`, `t3_ms_start()` → HUNT, `hunts=1` |
| **Stop (the fault)** | `radio_sm.c` `set_channel()` → `t3_channel()` → `t3_off()` | a conventional channel number stops any engine, tagged or not |
| … from scan | `radio_sm.c` `scan_step()` / `scan_tune_pos()` → `set_channel()` | cause 1 |
| … from dual watch | `radio_sm.c` `dual_tune()` → `set_channel()` | cause 2 |
| … from reload | `radio_sm.c` `reload()` → `select_position()` → `select_in_zone()` → `set_channel()`; `enter_vfo()` → `t3_off()` | cause 3 |
| Publish | `radio_task.c` `publish()` | `radio_sm_t3_brief()`, `shared_t3 = radio_t3v` on every loop |
| Monitor | `ui_t3mgr.c` `mon_item()` `M_STATE` | `mon.on ? state : "Off"`. It did not say why it was Off (a diagnostic gap, now closed) |

## 3. Call graph

```
UI task                         housekeeping task                radio task
-------                         -----------------                ----------
act_select(A_LISTEN)
 ├─ ui_svc_t3m_slot(): usable?
 └─ ui_svc_t3m_select(n)
     └─ post(select_job) ───────▶ select_job()
                                   ├─ radio_t3_load(n, staged)
                                   │   └─ record, sites, key, channels, ctrl[]
                                   ├─ opts |= LISTEN_ONLY
                                   └─ radio_req_t3(START) ─────────▶ t3_request(START)
                                                                      └─ t3_start()
                                                                          ├─ [0007] scan/dual on? scan_stop_asked()
                                                                          ├─ t3_off_why(RESTART)
                                                                          ├─ t3s = staged; radio_t3_fix()
                                                                          └─ t3_begin()
                                                                              ├─ nctrl==0 / no ID → unavail, Off
                                                                              └─ t3_ms_start() → HUNT
                                                                     radio_sm_tick() → t3_tick()
                                                                     scan_step() / dual_tune()   (cause 1, 2)
                                                                      └─ set_channel() → t3_channel() → t3_off()
                                                                     reload()                    (cause 3)
                                                                      └─ select_position() → set_channel() → t3_off()
                                                                         [0007] → t3_begin() again
                                                                     publish() → shared_t3
push(t3-monitor)
 └─ mon_item() ◀── ui_svc_t3m_monitor() ◀── radio_with_t3_view(shared_t3)
```

## 4. Reproduction

**Harness.** `radioCoreTestT3m`, a new build of upstream's `radioCoreTest` with `CONFIG_T3_MGR=1`:
- it links the **real** `ui_svc_t3m.c` and `t3_profile.c` with the radio core;
- the save job writes the records into the test codeplug;
- the select job stages through the real loader and posts `RADIO_T3_START`;
- the radio core runs the engine;
- only the queue and the UI's copy of the view are stand-ins, and they behave as `radio_task.c` does.

No RF source. A usable profile must reach HUNT with nothing on the air.

**Before the fix** (patches 0001-0006, the radio's firmware):

| Scenario | Result |
|---|---|
| Listen during a zone scan | engine on, HUNT, `hunts=1` at the start; Off about 150 ms later (the next scan step); the monitor shows Off |
| Listen during dual watch | the same, at the next alternation |
| A reload while listening | Off after the reload, and it stays Off |
| Every other scenario of §5 | passes |

The check with the fix taken out (a temporary copy of `radio_sm.c`, restored afterwards) gives **6 failed checks**:
the reload, the scan and the dual-watch scenarios. With the fix, all 7343 checks pass.

**Did earlier tests hide this path? Yes.**
- `t3mgrTest` uses `tests/host/sim/t3m_sim.c`, a stand-in service whose select "starts it camped". The real
  `ui_svc_t3m.c` was never run in a host test.
- `radioCoreTest` stages the engine directly (`RADIO_T3_START` after `t3_stage_with`) or uses trunk-tagged channels.
  It never starts the engine on a conventional channel, during a scan or dual watch, or across a reload.
- Upstream's suite builds `radioCoreTest` with `CONFIG_T3_MGR=0`, so the System Manager's loader path was not built
  there either.
- The Phase 10.3 hardware runtime test reads `t3.*` before Listen only. It never presses Listen.

## 5. Test matrix (`radioCoreTestT3m`, real service, loader and radio core)

`listen_matrix` and `listen_sequences` in `tests/host/radioCoreTest.c` (overlay patch 0007).

| Id | Scenario | Expected | Result |
|---|---|---|---|
| A | calculated plan, 1 control channel | HUNT, listen only | PASS |
| B | explicit table, 1 control channel | HUNT | PASS |
| C | control + 2 traffic | HUNT | PASS |
| D | 2 enabled sites, distinct LCNs | HUNT | PASS |
| E | **the owner's shape:** 3 sites, 6 channels, 3 control, Large, TX unknown | HUNT; staged `nctrl=3 nchans=6 nsites=3 model=2` | PASS |
| F | unknown TX on every channel | HUNT (RX-only not refused) | PASS |
| G | Large model, site 255, LCN 4094 | HUNT | PASS |
| H | one site disabled | HUNT; staged `nctrl=1` (the enabled site's) | PASS |
| I | draft (model unknown, no control flag) | Listen refused: draft toast; the job's own refusal too | PASS |
| D2/E2 | 3 sites numbering their channels from LCN 1 each | `T3P_ERR_LCN_CONFLICT`, stored as a draft, Listen refused (§6) | PASS |
| J | invalid (RX 50 MHz, out of band) | not stored; Listen refused | PASS |
| K | save, reload, Listen; **a reload while listening** | HUNT; after the reload HUNT again, `stop_why=reload`, `reloads+1` | PASS (failed before) |
| L | Listen right after boot | HUNT | PASS |
| M | Listen, Stop, Listen | Off (`stop_why=user`), then HUNT | PASS |
| N | Monitor read 50 times after Listen | no state change | PASS |
| O | 9 profile switches | each Listen takes its profile | PASS |
| P | 20 start/stop cycles | HUNT then Off each time | PASS |
| Q | **Listen during a zone scan** | scan ends (back to its start), HUNT 2 s later, `scan_ended+1`, no stop | PASS (failed before) |
| R | **Listen during dual watch** | dual watch ends (`dual_stops+1`, as the user's stop), HUNT 2 s later | PASS (failed before) |
| S | a channel step, then a scan started, after Listen | Off, `stop_why=channel`, then `stop_why=scan` | PASS |
| T | a start with nothing to hunt on (debug link) | Off, `last_fail=no_control`, `unavail=1` | PASS |
| — | Listen while a save job runs | refused as busy, `busy+1`, nothing half started | PASS |
| — | every scenario | `sim.air_count` unchanged, `t3.sent=0`, `t3.ra_tries=0` | PASS |

**The 13 questions:**

| # | Question | Answer |
|---|---|---|
| 1 | Does Listen reach the service? | Yes: `listens` and `loaded` count every Listen (35 of 35 in the sequences) |
| 2 | Is the profile loaded in full? | Yes: E stages 3 control, 6 channels, 3 sites, Large |
| 3 | Do the UI's Ready and the start's requirements conflict? | No: `usable` = `radio_t3_usable()`, the loader's own test. A draft is refused before the job |
| 4 | Is table-only refused for having no plan? | No: B-H have no plan and start |
| 5 | Is RX-only refused for unknown TX? | No: E and F start |
| 6 | Are control channels assigned to sites correctly? | Yes: H hunts only the enabled site's. Multisite LCN numbering is a trap, though (§6) |
| 7 | Channel, memory or queue limits? | No: 6 of 8 channels, 3 of 4 control, no queue drop (`t3m_qdrop=0`) |
| 8 | A race between profile load and engine start? | No: one job stages, then posts. Listen during a save is refused as busy. Fixed in passing: `running` is now set before the job is posted |
| 9 | Does the engine start, then stop at once? | **Yes, when a scan or dual watch runs (causes 1, 2), or at a reload (cause 3)** |
| 10 | Does opening the Monitor change the engine? | No (N) |
| 11 | Does the Monitor show a stale snapshot? | No: it reads `shared_t3`, published every radio loop. It showed Off because the engine was Off |
| 12 | Does the frequency guard refuse valid values? | No: 450-455 MHz and the owner's band pass; only 50 MHz (J) is refused, at save |
| 13 | Simulator vs hardware differences? | Yes: the stand-in service started camped; the hardware path through `select_job` and the radio core was never run (§4) |

## 6. Table-only and multisite findings

- **Table-only works.** An explicit table without a plan stages its control channels and hunts (B-H).
- **Disabled sites work.** Their channels are left out of the hunt (H).
- **Multisite trap (by design, not a start-up fault).** The radio keeps **one LCN table per system**. If each site
  numbers its channels from LCN 1, the same LCN has two frequencies:
  - `t3p_check` returns `T3P_ERR_LCN_CONFLICT`;
  - the profile is stored as a **draft** (no control flags);
  - Listen is dimmed and refused with the draft toast.

  If the owner's 3-site profile uses LCNs 1-2 at every site, Listen is refused *before* the engine. That is a
  different symptom: a toast, not State Off. The editor shows the profile as not ready. Fix: give each channel of the
  system its own LCN.

## 7. The fix (patch 0007, under `CONFIG_T3_MGR`)

1. **`t3_start()` ends a running scan or dual watch first**, back where it began (`scan_stop_asked(sm, true)`, the
   user's own stop: the UI does not start dual watch again). A scan or dual watch can't run with the engine:
   both retune the one receiver.
2. **A reload restarts an engine the System Manager started.** `reload()` notes an untagged running engine; once
   the channel is back, it calls `t3_begin()` on the same `t3s`: still listen only, hunting again. A trunk-tagged
   channel's engine is the channel's own and comes back with it, as before.
3. **Still by design:** a channel, VFO or scan change the user makes *after* Listen stops listening. The reason is
   now recorded and shown.
4. **Diagnostics** (counts only: no subscriber IDs, no frequencies):
   - `radio_t3_view_t.mgr`, kept across engine restarts:
     - `starts started refused last_fail` (`none`, `no_control`, `no_id`);
     - `stops stop_why` (`user`, `channel`, `scan`, `dual`, `vfo`, `reload`, `restart`);
     - `scan_ended reloads`;
   - the service: `listens busy loaded unusable last`;
   - **debug link section `t3_mgr`** (40; `dmrip` moves to 41, as the enum requires), with the staged system's shape
     (`staged_sys ctrl chans sites listen_only`), `on state unavail hunts sent`. `rfoundry_debug.py` knows the
     section. `docs/spec/debuglink.md` documents it;
   - the **Monitor's State row** says why it is Off ("Off: scan", "Off: dual watch", "Off: new channel",
     "Off: VFO", "Off: reloaded", "Off: no control ch", "Off: no radio ID"), flagged as a warning. A user's stop is
     plain "Off". New `TR()` keys, `i18n.py --sync` (translations pending, as for 0002-0006);
   - `t3mgrTest` draws each reason in both geometries (DM-32UV 240×320 and 160×120). The first wordings
     ("Off: no control channel", "Off: channel changed") cut the "State" label on the DM-32UV and were shortened.
     Shots: `t3m-monitor-off-scan.png`, `t3m-monitor-off-no-ctrl.png`.

Unchanged: the RX-only protections (`RFOUNDRY_LAB_NO_RF`, `CONFIG_DMR_TRUNK_TX=n`, `T3_OPT_LISTEN_ONLY`), the codec,
the write window, every protocol path.

## 8. Before / after

| Check | Before (0001-0006) | After (0001-0007) |
|---|---|---|
| `radioCoreTestT3m` | 6 failed (K reload, Q scan, R dual) | 7343 checks, PASSED |
| `t3ViewTestMgr` (section fits a reply at its widest) | — | PASSED |
| `tests/sysmgr/run.sh` | PASSED (Phase 10.3) | **all passed**: `t3mgrTest` 425 flows (was 410 before the Off-reason flows), records 3/3, roundtrip 5/5, `uiFlowTest`, RX-only 4×12, i18n, upstream suite |
| `make test-tools` | PASSED | 233 tests, OK |

`tests/sysmgr/run.sh` runs:
- `t3mgrTest` with the DM-32UV screen shots and layout check;
- records against `dm32-t3-records.py`;
- 5 profile roundtrips;
- upstream `uiFlowTest` (401 flows);
- `rxOnlyLab`, `rxOnlyControl`, `rxOnlyLabT3Rx`, `rxOnlyControlT3Rx` (12 scenarios each);
- the i18n catalogs;
- upstream's whole host suite on the overlay, now with `radioCoreTestT3m` and `t3ViewTestMgr`.

## 9. Flash and RAM

`tools/fw-variants.sh --repro --out build/fw-variants-p104 rx-only-sysmgr` (csky-elf-gcc 14.2.0):

| Item | Phase 10.3 (0001-0006, `31278dd3`) | Phase 10.4 (0001-0007, overlay `da8f8f9f`) | Change |
|---|---|---|---|
| Application `.bin` SHA-256 | `7ef684f5…2ee9` | `3e757d6cadfc61a4eb4b6e46c94e3d5768d9d8e8c7e998305da69112af08f5de` | — |
| FLASH | 451,196 B (50.07 %) | 452,508 B (50.22 % of 880 KB) | +1,312 B |
| RAM (static) | 152,784 B | 152,832 B (72.28 % of 211,456 B) | +48 B (`radio_t3_view_t.mgr` 14 B, the service's counts, `t3_reloading`) |
| Heap | not changed by 0007 (no allocation added) | — | 0 |
| Task stacks, least free (static check) | radio 680, ui 276, start 324, host 1340, audio 1616 B | the same, every task | 0 |
| Compiler warnings | 0 | 0 | — |
| `check-no-rf` (linked image) | PASS | PASS | — |
| Reproducible (`--repro`, second tree at another path) | `.bin` identical | `.bin` identical | — |

- The radio task's deepest path is unchanged: `scan_start > scan_step > scan_stop > dual_tune > set_channel > …`.
- The new `t3_start > scan_stop_asked > scan_stop > dual_tune > set_channel` path is no deeper.
- The image is **not** a deliverable of this phase: no update kit, no merged image, nothing for the radio. It was
  built only for the size and warning checks.

## 10. Physical radio: read-only check (no new image needed)

These commands only read (`view`). They don't stage, start or stop anything and they don't transmit. Use the debug
tool the owner already has (`rfoundry_debug.py`, from the pinned upstream, or the kit's copy):

1. **Before Listen**, on the radio as it is now:

   ```
   python rfoundry_debug.py --port COM4 view --section features
   ```

   Note `scan=`, `dual.a=`, `dual.b=`, `dual.sel=`.
2. Press **Listen** on the profile. Wait 5 seconds.
3. **After Listen:**

   ```
   python rfoundry_debug.py --port COM4 view --section t3 --section t3_roam --section core
   ```

   Note `t3.on`, `t3.state`, `t3.hunts`, `t3.unavail`, `t3.sys`, `req_dropped`.
4. Optional: `tools/dm32-t3-watch.py --port COM4 --out DIR --seconds 30` while pressing Listen (also read-only).

| Before Listen | After Listen | Meaning |
|---|---|---|
| `scan=zone` or `dual.a≠-` | `t3.on=0`, `t3.hunts≥1` | **causes 1/2 confirmed**: the engine started and the scan or dual watch stopped it. Workaround on Phase 10.3: stop dual watch or the scan, then Listen. Fixed by 0007 |
| `scan=off`, `dual.a=-` | `t3.on=0`, `t3.hunts≥1` | started, then stopped by something else (a reload, a channel change). 0007's `t3_mgr` names it |
| any | `t3.on=0`, `t3.hunts=0`, `t3.unavail=1` | the start found no control channel: the staged system was empty. A different fault; report it |
| any | `t3.on=0`, `t3.hunts=0`, `t3.unavail=0` | the start never reached the radio core: look for a toast ("Busy", "System not usable", "A draft"), `req_dropped` |
| any | `t3.on=1` | the engine runs: a display fault. Report it with a screenshot |

## 11. GO / NO-GO

| Decision | Status |
|---|---|
| Root cause | **reproduced on the host, not yet confirmed on the radio** (§1). Run §10 first: it needs no flashing |
| Fix 0007 | **GO for review**: offline tests pass, no warnings, RX-only unchanged, no protocol change |
| Update kit for 0007 | **NO-GO now.** Not prepared, as asked. Prepare it after the review and §10's result |
| Physical flashing | **NO-GO.** Not approved |
| Tier III status | not VERIFIED. Listen is IMPLEMENTED_NOT_TESTED on hardware until a physical Listen reaches HUNT |
