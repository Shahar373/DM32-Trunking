# Research

| Document | Topic |
|---|---|
| [02_FIRMWARE_BUILD_BASELINE.md](02_FIRMWARE_BUILD_BASELINE.md) | toolchain, build settings, sizes, SHA-256, reproducibility, CI |
| [03_DMR_CORE_ARCHITECTURE.md](03_DMR_CORE_ARCHITECTURE.md) | DMR receive path, CSBK/MBC, radio state, transmit gates, RX-only |
| [04_ETSI_TIER3_TRACEABILITY.md](04_ETSI_TIER3_TRACEABILITY.md) | TS 102 361-4 clause → code → test → status |
| [05_VENDOR_TRUNKING_GAP_ANALYSIS.md](05_VENDOR_TRUNKING_GAP_ANALYSIS.md) | Capacity Plus, LCP, Capacity Max: public sources and gaps |
| [06_EMBEDDED_RESOURCE_BUDGET.md](06_EMBEDDED_RESOURCE_BUDGET.md) | flash, RAM, sections, stacks, heap |
| [07_DMR_MINIMAL_BUILD.md](07_DMR_MINIMAL_BUILD.md) | the DMR-minimal image: switches, per-feature sizes, result |
| [08_MEMORY_ANALYSIS.md](08_MEMORY_ANALYSIS.md) | RAM map, full vs minimal vs lab, the 920 B question, stacks, heap |
| [09_TRUE_RX_ONLY.md](09_TRUE_RX_ONLY.md) | the lab image that cannot transmit: design, path audit, tests, what RF must still show |
| [10_REGRESSION_RESULTS.md](10_REGRESSION_RESULTS.md) | test-all, Tier II, Tier III, RX-only, builds, reproducibility |
| [11_SIMULATION_ARCHITECTURE.md](11_SIMULATION_ARCHITECTURE.md) | host simulation of the Tier III engine on synthetic sites |
| [12_TIER3_VALIDATION.md](12_TIER3_VALIDATION.md) | test levels; independent ETSI vectors; scenarios, soak and the radio-core path against ground truth |
| [13_CAPACITY_MAX_INTEROP_REQUIREMENTS.md](13_CAPACITY_MAX_INTEROP_REQUIREMENTS.md) | Capacity Max interoperability requirements, engine coverage, gaps (all NOT VERIFIED) |
| [14_PUYA_852018_COMPATIBILITY.md](14_PUYA_852018_COMPATIBILITY.md) | the Puya data flash against the driver: detection, commands, timings, protection, no-write tests |
| [15_RAM_DIAGNOSTICS.md](15_RAM_DIAGNOSTICS.md) | what can run from RAM through the boot ROM without flashing, memory limits |
| [16_INSTALL_RESTORE_REVIEW.md](16_INSTALL_RESTORE_REVIEW.md) | install and restore routes reviewed, mid-write failure, the route chosen |
| [17_FIRST_STAGE_REFUSAL.md](17_FIRST_STAGE_REFUSAL.md) | the first install refused by upstream's first-stage check on a stock DM-32UV: root cause, board comparison, board-aware fix, preflight |
| [18_PHYSICAL_VALIDATION.md](18_PHYSICAL_VALIDATION.md) | the lab image on the radio: results by kind of evidence (tool, firmware-reported, observation), what they do not show |
| [19_RUNTIME_MEMORY.md](19_RUNTIME_MEMORY.md) | static stack, heap and memory of the lab image; the run-time measurement plan |
| [20_AMBE_CODEC_PLAN.md](20_AMBE_CODEC_PLAN.md) | DMR voice from the owner's NRF-049 stock file with RX-only kept: steps, offline check, risks |
| [21_TIER3_CONFIG_OBSERVE_INJECT.md](21_TIER3_CONFIG_OBSERVE_INJECT.md) | Tier III on the lab image: configuration paths, staging, observation, injection options |
| [22_SYSTEM_MANAGER_DESIGN.md](22_SYSTEM_MANAGER_DESIGN.md) | design of a Tier III System Manager on the radio and the PC |
| [23_CODEC_INSTALL_ROUTE.md](23_CODEC_INSTALL_ROUTE.md) | installing the NRF-049 codec on the running lab image: route A (whole image, `--keep-below`) vs slot only, recovery, rehearsals, approval |
| [24_TIER3_ETSI_GAP_REVIEW.md](24_TIER3_ETSI_GAP_REVIEW.md) | the Tier III engine against ETSI TS 102 361-4: gaps G01-G17 ranked for listen-only, TX and Capacity Max |
| [25_MEMORY_PERFORMANCE_REVIEW.md](25_MEMORY_PERFORMANCE_REVIEW.md) | memory and performance with the codec (2,120 B audio stack, heap and watchdog unchanged) and the headroom |
| [26_CAPACITY_MAX_MODES_AND_INTEROP.md](26_CAPACITY_MAX_MODES_AND_INTEROP.md) | Capacity Max Open System vs Advantage Mode from public sources; requirements CMX-R11..R15; the interop scenarios; Phase 8 gap review (§9) |
| [27_PHASE8_TRUNKING_SYSTEM_MANAGER.md](27_PHASE8_TRUNKING_SYSTEM_MANAGER.md) | Phase 8: the soak miss, the end-to-end receive path, the replay converter, the System Manager on the radio (how it works), memory budget, what remains unverified |
| [28_PHASE9_INTEGRATED_SYSMGR_CODEC.md](28_PHASE9_INTEGRATED_SYSMGR_CODEC.md) | Phase 9: the integrated System Manager + codec image, layout and no overlap, owner-side codec merge, upgrade and rollback design (`--keep-from`), offline rehearsals, the editor's plan/table assessment, voice LC over the simulated air, memory, what remains unverified |
| [29_PHASE10_SYSTEM_MANAGER_TABLES.md](29_PHASE10_SYSTEM_MANAGER_TABLES.md) | Phase 10: explicit channel tables, unknown fields and drafts, sites, PC profile tools (JSON/CSV), the enhanced monitor, UI, the update/rollback plan to `af98e843`, memory and stack, what is implemented, simulated and physically verified |
| [29a_PHASE10_1_UPGRADE_KIT.md](29a_PHASE10_1_UPGRADE_KIT.md) | Phase 10.1: the Windows upgrade kit (prep, readiness, install, flash verify, rollback to `af98e843`, runtime, approval helper), the 110-sector `--keep-from 0x7A000` limit, parked disabled-site channels (0005) and the rollback profile check, Windows PowerShell 5.1 CI against the emulated radio |
| [29b_PHASE10_2_PLAN_BUG.md](29b_PHASE10_2_PLAN_BUG.md) | Phase 10.2: bug report and fix for wrapped frequencies after removing the calculated plan (4289.9673 / 0.00001 MHz on the radio), the plan-math audit, the Remove plan screen, the RF band guard, DM-32UV label fit, regression results |
| [29c_PHASE10_3_UPGRADE_KIT.md](29c_PHASE10_3_UPGRADE_KIT.md) | Phase 10.3: the Phase 10 → 10.3 upgrade kit (`hardware/sysmgr-p103-kit`), the 111-sector `--keep-from 0x7B000` window checked against the real images (111 sectors changed), primary rollback to `4bbc68e9` and secondary recovery to `af98e843`, rehearsals a-n, Windows CI, GO/NO-GO |
| [29d_PHASE10_4_STARTUP_INVESTIGATION.md](29d_PHASE10_4_STARTUP_INVESTIGATION.md) | Phase 10.4: why Listen leaves the monitor at State: Off. The start-up chain traced, the engine stopped by a scan, dual watch or a codeplug reload (reproduced on the host through the real service and radio core), the A-T matrix, the multisite LCN trap, fix 0007 and its diagnostics (`t3_mgr`), read-only checks for the radio, GO/NO-GO. §12: the owner's radio has no DMR ID (builtin codeplug, Own ID "Radio's ID"), the real cause there; reproduced exactly; fix 0008 |
| [29e_PHASE10_5_CONTROL_CHANNEL_INVESTIGATION.md](29e_PHASE10_5_CONTROL_CHANNEL_INVESTIGATION.md) | Phase 10.5: every control burst fails its CRC on the radio. The receive chain from the HR_C7000 to the state machine, the CRC checked against an independent reference (no defect), the counters explained, RSSI sources, the A-P matrix showing three faults with the radio's exact counters, diagnostics patch 0009 (`t3_rx_diag`), the read-only chip-flag check that decides it, an RF bench plan, GO/NO-GO; the physical results (the HR_C7000 fails the CRC itself: software excluded), the HR_C7000 receive configuration review, the synthetic-TSCC bench plan; root cause not determined |
| [29f_PHASE10_6_SDRTRUNK_DIFFERENTIAL_ANALYSIS.md](29f_PHASE10_6_SDRTRUNK_DIFFERENTIAL_ANALYSIS.md) | Phase 10.6: our HR_C7000 pipeline against SDRTrunk (source reviewed in prose by a separate reviewer, GPL code kept out). Layer comparison, Capacity Max matrix (vendor rows reverse-engineered, access-controlled rows not bypassed), what SDRTrunk's PASSED means (1-bit CRC repair, learned residuals: not a strict CRC), the 27-case synthetic corpus through both decoders, ETSI V1.7.1-V1.9.1 differences, gaps, licensing, FLASH, GO/NO-GO; no root cause, no compatibility claim |
| [29g_PHASE10_7_LABORATORY_PREPARATION.md](29g_PHASE10_7_LABORATORY_PREPARATION.md) | Phase 10.7: the closed-bench validation made ready offline. Diagnostic privacy (patch 0010: no residual value, no burst kept; every Tier III view key reviewed), firmware size (0010: 454,292 B, 364 B left, reproducible), the Windows lab toolkit (synthetic signals, offline verification, read-only collection, counter deltas, PASS/FAIL/INCONCLUSIVE), the 31-case matrix, bench layout and power budget, approval file, acceptance criteria AC1-AC8 by level, results (66 PASS offline), GO/NO-GO; no physical test run |
| [29h_PHASE10_8_HRC7000_DEEP_INVESTIGATION.md](29h_PHASE10_8_HRC7000_DEEP_INVESTIGATION.md) | Phase 10.8: the HR_C7000 receive path in AF mode (no offset compensation), C6000 against C7000, the init against the documentation (DAC C lead from a sibling radio), a 4FSK model that reproduces the radio's signature with a standard sender, the discriminator tap's feasibility and diagnostic build sizes (fits only with ten non-receive features off), the offline 4FSK analyzer, experiments E1-E11, hypotheses reassessed (H2a reopened, H2c-H2e new, H4 no longer the most consistent); no root cause |
| [29i_PHASE10_9_INTEGRATED_DIAGNOSTICS.md](29i_PHASE10_9_INTEGRATED_DIAGNOSTICS.md) | Phase 10.9: the lab findings recorded as measured (RF reference 93.37% CRC and −3911.1 Hz relative: not a valid reference; the radio framed no burst), review of patches 0007–0010, patch 0011 (the modem's own receive counters, `dmr_rx`, and versioned diagnostics), profiles A and B with sizes and SHA-256, diagnostic inconsistencies resolved, the reference gate, a PROPOSED 10.3 → 10.9 kit, Phase 11–15 plans; no root cause, no acceptance claim; GO/NO-GO |

| Folder | Holds | In Git |
|---|---|---|
| [notes/](notes/) | numbered findings and test records (`NNNN-topic.md`) | yes |
| [references/](references/README.md) | a list of sources. The documents themselves are not stored | list only |
| [captures/](captures/README.md) | RF recordings | README only |

Every note names the upstream pin it was made at.
