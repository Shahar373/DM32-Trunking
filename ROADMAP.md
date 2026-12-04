# Roadmap

Each milestone has an exit test. A milestone is done when its criteria are met **and** recorded in `research/notes/`
with the commands, the commit and the result. Phases 0-2 involve no transmission and nothing written to the radio.
Later phases need the owner's go-ahead in writing (see [docs/RESEARCH-RULES.md](docs/RESEARCH-RULES.md)).

## Phase 0: foundation

| # | Milestone | Success criteria | Status |
|---|---|---|---|
| 0.1 | Repository structure, documentation, `.gitignore`, `.gitattributes` | files exist, `tools/check-repo.sh` passes | done |
| 0.2 | RadioFoundry pinned as a submodule | `tools/check-upstream-pin.sh` passes: gitlink = `upstream/RadioFoundry.pin` = checkout, no local changes | done |
| 0.3 | License survey | [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) complete; no GPL or non-commercial code in what we build | done |
| 0.4 | Device profile | [hardware/DEVICE_PROFILE.md](hardware/DEVICE_PROFILE.md) with verified and expected values kept apart | done, with RF revision open |
| 0.5 | Host test baseline | upstream Tier III host tests pass from the pinned tree (`make test`) | done (see research/notes/0001) |
| 0.6 | Dev environment for Windows | [docs/DEV-ENVIRONMENT.md](docs/DEV-ENVIRONMENT.md), Docker image, dev container, CI | written. CI host job runs on push. Docker image, Windows/WSL2 and the CI firmware job **not run** |
| 0.7 | Firmware compile check, unmodified, receive only | `make upstream-fw-check` builds `rfoundry_dm32.bin` with `CONFIG_DMR_TRUNK_TX=n` and the pinned csky GCC 14.2.0 | **done locally** 2026-12-03: default and rxonly build, 0 warnings, `.bin` reproducible from a fresh clone ([research/02](research/02_FIRMWARE_BUILD_BASELINE.md)). CI firmware job not run (dispatch refused, HTTP 403) |
| 0.8 | Project license chosen | `LICENSE` committed | open (owner) |

## Phase 1: research, no radio

| # | Milestone | Tests | Success criteria | Status |
|---|---|---|---|---|
| 1.1 | Tier II baseline | upstream's whole host suite (`make test-all`), with the DMR voice, data and FEC tests listed | all pass at the pin; the list of Tier II tests recorded as our regression set | **done** 2026-12-03: `test-all` passes (141 s); 24-test Tier II set in `make test-tier2`, all pass ([research/10](research/10_REGRESSION_RESULTS.md)) |
| 1.2 | Tier III review against ETSI TS 102 361-4 | a traceability table: every PDU and procedure mapped to upstream code, test and status | each row labelled; upstream's "Not done yet" list reconciled | **done** ([research/04](research/04_ETSI_TIER3_TRACEABILITY.md)); T3 host tests pass. Checked against TS 102 361-4 **V1.12.1** (latest): one clause number corrected, partial references marked, opcodes match. Upstream's exact TS version UNKNOWN (newer than V1.8.1) |
| 1.3 | Tier III receive-only path isolated | which code `CONFIG_DMR_TRUNK_TX=n` removes, and whether any path can still key the transmitter | written argument plus a host test | **done**: host tests build the core with TX=0 (`tests/rxonly`). The finding is confirmed: with TX=0 an SMS on a TSCC still keys (1 `tx()`, 21 bursts). Closed by 1.7 |
| 1.4 | Capacity Plus / LCP / Capacity Max literature | per protocol: public sources, standard vs proprietary, legal notes | every fact sourced | **done** ([research/05](research/05_VENDOR_TRUNKING_GAP_ANALYSIS.md)); `protocols/*/README.md` still to be aligned |
| 1.5 | Capture plan | equipment list, legal basis, which system | approved by the owner | open |
| 1.6 | Resource budget | flash, RAM, sections, stacks, heap from the baseline build | numbers recorded | **done** for static numbers ([research/06](research/06_EMBEDDED_RESOURCE_BUDGET.md), [08](research/08_MEMORY_ANALYSIS.md)): the "920 B free" comment is stale, 15,080 B is real; run-time heap and CPU UNKNOWN |
| 1.7 | RX-only test image design | `tx_inhibit`, `rx_only` channels, automatic data replies off, or a build-time TX kill; a host test built with TX=n | a written design and a host test in our tree, upstream untouched | **done in software** ([research/09](research/09_TRUE_RX_ONLY.md)): `RFOUNDRY_LAB_NO_RF` patch on an overlay + `rx-only-lab.cfg`; 48 host runs (24 lab, 24 control) pass; the linked image has no keying code (`check-no-rf.sh`). **RF not measured** (3.4) |
| 1.8 | DMR minimal build | one image with DMR Tier II/III, FM, UI, drivers, diagnostics; P25, NXDN, APRS, hotspot, IP networking off; upstream untouched; full image still builds | builds, 0 warnings, stack check ok, reproducible | **done** ([research/07](research/07_DMR_MINIMAL_BUILD.md)): 459,036 B flash (−320,924), 150,696 B RAM (−45,680; 60,760 B free); `.bin` reproducible |

## Phase 2: simulation and recordings

| # | Milestone | Tests | Success criteria | Status |
|---|---|---|---|---|
| 2.1 | Simulation harness in our tree | builds upstream's `core/dmr/trunk` against our own test drivers, without editing upstream | runs in CI. Upstream's `t3SiteTest` and `t3ReplayTest` results reproduced | **done** ([research/11](research/11_SIMULATION_ARCHITECTURE.md), [research/12](research/12_TIER3_VALIDATION.md)): independent ETSI vectors (539, 0 disagreements); 13 scenarios with ground truth and event trace (loss, CRC errors, TSCC gap, registration, private, emergency, absolute grants, foreign FID, other network), all pass; 24 h soak under ASan/UBSan (9,885/9,885 calls, 0 false, 0 sends); the receive path through the radio core in the lab and default builds (6 sites, 0 TX). Host only: not a measurement on air |
| 2.2 | Recorded Tier III control channel replay | `RFOUNDRY_T3_RECORDINGS` with recordings of an authorised system | engine reaches *camped*, with CRC and FEC error counts recorded | open (`make -C simulation replay` takes the manifest) |
| 2.3 | Vendor CSBK survey (Cap+, LCP, Cap Max) in recordings | a passive classifier: FID, opcode, timing, slot use, never decoding content beyond headers | statistics per system; no transmit code | open |
| 2.4 | Capacity Max interoperability requirements | a matrix of requirements from public sources, mapped to the engine and the host tests, with the experiment each needs | no requirement marked verified without that experiment | **done as a plan** ([research/13](research/13_CAPACITY_MAX_INTEROP_REQUIREMENTS.md)): 10 listen-only and 8 transmit requirements, all **NOT VERIFIED**; channel-plan form, CRC masks and vendor PDUs need an authorised recording |

## Phase 3: lab, receive only (needs the owner's go-ahead)

| # | Milestone | Success criteria |
|---|---|---|
| 3.0 | Lab kit ready (no radio) | [hardware/windows-kit](hardware/windows-kit/README.md): port identification, tool checks, read-only backup wrapper, SHA-256 and calibration checks, restore-plan dry run, run-time measurement, [Go/No-Go](hardware/windows-kit/GO_NO_GO.md), data-flash and codec limits. **Partly run** by the owner on 2026-12-03 (tool checks, port, reads; see 3.1); next: [NEXT_STEPS.md](hardware/windows-kit/NEXT_STEPS.md). The verifier it calls has unit tests (`make test-tools`) |
| 3.1 | Full backups of program flash (1 MB) and data flash (16 MB) | two independent reads with matching SHA-256; factory calibration page located; stored off the repository. Procedure: [hardware/BACKUP_RESTORE_GUIDE.md](hardware/BACKUP_RESTORE_GUIDE.md). **Done** (owner-reported, 2026-12-03): two identical reads; `Test-Dm32Backup.ps1` ALL PASS; codec window DM32.NRF.01.049; one calibration page at 0x0B3000, `cal_page.bin` in `SHA256SUMS.txt`. Copies on other media still to be confirmed (G1.4) |
| 3.2 | Restore path rehearsed on paper, then verified | **Prepared** (owner-reported): the stock file's SHA-256 matches; it equals the application area over 873,708 B; `serial_loader --dry-run` 854 blocks. Route decided: A (boot ROM + stub, the dump's own application area) with B as fallback ([research/16](research/16_INSTALL_RESTORE_REVIEW.md)); scripts in [hardware/install-kit](hardware/install-kit/README.md). **Not run**: no write has been made |
| 3.3 | RF section (A/B) determined | **Done: A** (RadioFoundry `diag` `rf A`, owner, 2026-12-03; research/18) |
| 3.4 | First radio run of the lab RX-only image (`rx-only-lab`, research/09) | **Installed and running** (owner, 2026-12-03; research/18): boot, `flash 852018`, `cal factory`, FM receive, DMR conventional receive (2 calls, 0 lost frames). **Open**: the external RF measurement ([hardware/RF_MONITOR_PLAN.md](hardware/RF_MONITOR_PLAN.md)), Tier III on an authorised lab system, endurance, return to stock |
| 3.5 | External RF measurement of every transmit attempt | [hardware/RF_MONITOR_PLAN.md](hardware/RF_MONITOR_PLAN.md) with a positive control; `Record-Dm32RfTest.ps1` CSV. **NOT RUN** (gate G4.2) |
| 3.6 | Run-time memory and endurance (10 min, 1 h, 8 h) | `Measure-Dm32Runtime.ps1`: every task ≥ 64 B free, heap least free ≥ 2,048 B and steady, no reset or crash ([research/19](research/19_RUNTIME_MEMORY.md)). **NOT RUN**; static check passes (least free: idle 120 B) |
| 3.7 | Tier III listen-only on an authorised lab system | [hardware/TIER3_LAB_PLAN.md](hardware/TIER3_LAB_PLAN.md): staging (RAM, listen only) from `tools/dm32-t3-lab.py`, `Watch-Dm32Tier3.ps1` events with no TX alarm, nothing on the RF monitor. **NOT RUN**; needs an authorised source. Tier III / Capacity Max / Capacity Plus **NOT VERIFIED** |
| 3.8 | Return to stock and back | `Restore-Dm32Stock.ps1`, `Test-Dm32Progmem -Against backup` identical. **NOT RUN** |
| 3.9 | DMR voice with the owner's NRF-049 codec, RX-only kept | **Installed and running** (owner, 2026-12-03; research/18 §8): 131/131 sectors, whole-flash PASS, `codec=dm32-049`, 594 voice frames 0 lost 0 concealed, clear audio, TX counters 0; memory [research/25](research/25_MEMORY_PERFORMANCE_REVIEW.md). **Open**: external RF of the codec image, endurance 1 h / 8 h |
| 3.10 | System Manager (radio screens, PC configurator) | [research/22](research/22_SYSTEM_MANAGER_DESIGN.md). Radio screens: **built** in the `rx-only-sysmgr` variant (research/27), not flashed. PC side, offline: `dm32-sysmgr.py` (multi-system plans: check, records, read-back diff), `dm32-t3-lab.py`, `dm32-t3-records.py`, `dm32-t3-watch.py`; no write to a radio |
| 3.11 | Tier III / Capacity Max interoperability, listen only | ETSI gap review [research/24](research/24_TIER3_ETSI_GAP_REVIEW.md); Capacity Max modes and requirements [research/26](research/26_CAPACITY_MAX_MODES_AND_INTEROP.md), `simulation/requirements.tsv` (22 scenarios, host only; Phase 8 review research/26 §9); lab plan [hardware/INTEROP_LAB_PLAN.md](hardware/INTEROP_LAB_PLAN.md). **NOT RUN on air**; Capacity Max **NOT VERIFIED** |
| 3.12 | Phase 8: System Manager on the radio, end-to-end receive path, replay converter | [research/27](research/27_PHASE8_TRUNKING_SYSTEM_MANAGER.md): `rx-only-sysmgr` variant (8 listen-only profiles, editor, monitor; +6,400 B flash, +672 B RAM, stacks unchanged), `make test-sysmgr`, `make test-simcore` end to end, `tools/dm32-t3-convert.py`. **Host only**; the variant is **not flashed** and needs its own approval; external RF **NOT RUN** |
| 3.13 | Phase 9: integrated RX-only System Manager + NRF-049 codec, upgrade kit, voice LC on air (simulated) | [research/28](research/28_PHASE9_INTEGRATED_SYSMGR_CODEC.md): image `bbcce04a…` (+6,764 B flash, +576 B RAM vs the installed lab image), codec slot identical and untouched, `hardware/sysmgr-kit` (upgrade / rollback `--keep-from 0xE8000`, Hebrew guide), rehearsals offline, editor keeps PC tables. **Not flashed**; external RF **NOT RUN** and required by the upgrade approval |

## Phase 4 and later (not planned in detail)

Our own code for vendor trunking interoperability, receive first. It is planned only after phases 1-3 show what is
legally and technically possible. Transmit stays out of scope until a separate written decision.

## Risks

| Risk | Mitigation |
|---|---|
| Losing factory calibration | phase 3.1 before anything else; upstream's protected regions |
| The radio's Puya data flash (JEDEC `852018`): upstream's driver at the pin accepts it, while upstream's hardware notes say Puya radios fail flash init | first-boot stop criterion: `diag` must show `flash 852018` and `cal factory` ([DEVICE_PROFILE 2.5](hardware/DEVICE_PROFILE.md), Go/No-Go G4.1) |
| Wrong stock file on restore (generic 049 on an NRF radio) | DEVICE_PROFILE.md 2.4; SHA-256 check |
| Capacity Plus / Max are proprietary | clean room, public sources and passive observation only; legal review before any release |
| `CONFIG_DMR_TRUNK_TX=n` mistaken for a receive-only radio | shown by test (research/09 §5); lab runs use only the `rx-only-lab` image |
| The RX-only patch drifts from upstream on a pin move | `tools/overlay.sh` fails if the patch does not apply; `make test-rxonly` and `check-no-rf.sh` re-run on every pin move |
| Software RX-only taken as RF-proven | research/09 §6-7 keep the two apart; 3.4 needs the measurement |
| No data-flash restore tool for the DM-32UV | backups are the record; the firmware cannot write below 0x700000; the area above changes for good ([windows-kit/DATA_FLASH_RESTORE_LIMITS.md](hardware/windows-kit/DATA_FLASH_RESTORE_LIMITS.md)) |
| NRF-049 codec never run on a radio upstream | first flash without the codec ([windows-kit/NRF049_CODEC_COMPATIBILITY.md](hardware/windows-kit/NRF049_CODEC_COMPATIBILITY.md)); merged image checked offline before any approval ([research/20](research/20_AMBE_CODEC_PLAN.md)) |
| No way to inject Tier III traffic on the radio | host replay for the engine; on air only from an authorised source ([research/21](research/21_TIER3_CONFIG_OBSERVE_INJECT.md) §3) |
| Capacity Max uses CRC masks or a channel plan the engine does not expect | research/13 R04, R08; research/24 G01, G15: the engine fails closed (`altmask-all`: 0 false follows); read them from an authorised recording before any claim |
| Capacity Max Advantage Mode | proprietary announcements (research/26 §1): NOT_SUPPORTED; FID 0x10 PDUs are dropped at decode (`cmx-fid-reuse`) |
| Upstream moves fast (1377 commits) | pinned submodule; deliberate pin moves with the baseline re-run |
| AMBE+2 licensing | never in the repository; codec taken from the owner's own radio or file |
