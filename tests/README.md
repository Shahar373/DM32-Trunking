# Tests

| Level | Where | Run |
|---|---|---|
| Repository hygiene, upstream pin | `tools/check-repo.sh`, `tools/check-upstream-pin.sh` | `make check` |
| Upstream Tier III host tests (pinned, unmodified) | `upstream/RadioFoundry/tests/host` | `make test` |
| Upstream whole host suite | the same | `make test-all` |
| DMR Tier II regression set (24 tests, one by one) | `tools/tier2-regression.sh` | `make test-tier2` |
| Lab RX-only image: every transmit attempt, lab and control builds | [`rxonly/`](rxonly/) on the patched overlay | `make test-rxonly` |
| P1: independent ETSI vectors against the engine's PDU code | [`../simulation/vectors/`](../simulation/vectors/README.md) | `make sim` |
| P2: synthetic Tier III sites: upstream's replay test, 13 scenarios against ground truth | [`../simulation/`](../simulation/README.md) | `make sim` |
| P2: 24 simulated hours, every impairment, ASan + UBSan | the same | `make sim-soak` |
| P3: the Tier III receive path through the radio core and simulated modem, lab and default builds, end to end per call: camp on the TSCC, retune, the voice LC heard on air (header, embedded, terminator), voice frames to the vocoder, return | [`simcore/`](simcore/) on the patched overlay | `make test-simcore` |
| On-radio System Manager (`rx-only-sysmgr` overlay): its five screens in upstream's UI simulator (81 checks), `t3p_check`, the records byte-identical to `dm32-t3-records.py`, the RX-only tests and upstream's suite on that tree | [`sysmgr/`](sysmgr/) | `make test-sysmgr` |
| Offline backup verifier: NRF-049 codec window, exactly one calibration page, `cal_page.bin` in the sums (synthetic files) | [`tools/`](tools/) | `make test-tools` |
| Read-only data-flash probe: only read opcodes reach the stub, protection/SFDP/calibration-scan verdicts, and a run through upstream's real `stubtool.Radio` with no write op sent | [`tools/test_flash_probe.py`](tools/test_flash_probe.py) | `make test-tools` |
| Calibration decoder equals upstream's `baofeng_cal.c` (300 pages, compiled from the pinned tree), int32 overflow warned | [`tools/test_cal_decode.py`](tools/test_cal_decode.py), [`tools/cal_ref.c`](tools/cal_ref.c) | `make test-tools` |
| Install prep: stock/dump/image agreement, wrapped or foreign images refused, restore file checked, first-boot prediction | [`tools/test_install_prep.py`](tools/test_install_prep.py) | `make test-tools` |
| Board-aware write front end: upstream's first-stage refusal reproduced on a synthetic DM-32UV stock image, the install and restore written exactly, DB25-D and GENERIC unchanged, refused images and flags, exit codes 0/2/3 | [`tools/test_dm32_stubtool.py`](tools/test_dm32_stubtool.py) | `make test-tools` |
| Tier III lab profile and watcher: profile guards (listen only, DMR ID, bands, authorisation), system code and plan against upstream's definitions, the default profile equal to t3gen's site, the staging command parsed by upstream's real `rfoundry_debug.main` into the expected debug-link calls; watcher events, every TX alarm, replay, keys present in upstream's view code | [`tools/test_t3_lab.py`](tools/test_t3_lab.py) | `make test-tools` |
| Codec-merged image check: merges made by upstream's `hrc7000_codec.merge` with a synthetic NRF-049-layout codec (and the real lab image when built) pass; a changed application byte, bad padding, bad CRC, wrong magic or tag, a slot past the flash fail | [`tools/test_codec_check.py`](tools/test_codec_check.py) | `make test-tools` |
| Codec install route: expected whole-flash files (bootloader, application, padding, slot), rehearsals on upstream's FakeRadio (install, interrupted install + rerun, refused over stock before any write, RX-only recovery, return to stock, reinstall), the front end's `--keep-below` through upstream's real `main()`, CODEC_MANIFEST consistency | [`tools/test_codec_prep.py`](tools/test_codec_prep.py) | `make test-tools` |
| Tier III records (System Manager PC side): system, channel and tag records byte-identical to upstream's `DebugLink.t3_*_record` and `name_check`; decode round trips; the listen-only audit | [`tools/test_t3_records.py`](tools/test_t3_records.py) | `make test-tools` |
| Windows kits, static (no PowerShell here): ASCII, balanced brackets outside strings, every Dm32 function called defined, every `$p.` path property set, called scripts present, codec write builders use `--keep-below` and the codec approval | [`tools/test_ps_kit.py`](tools/test_ps_kit.py) | `make test-tools` |
| Codec run-time verdict (`Test-Dm32CodecRuntime.ps1`): device-format logs (`codec=absent` without codec, `dm32-049` with it) pass; no-codec accepts only `absent`, a codec only the manifest's `codec-id`; each of 22 required readings fails closed when missing; every transmit indicator, threshold, truncated line and the PTT `ue` rule | [`tools/test_codec_runtime.py`](tools/test_codec_runtime.py) | `make test-tools` |
| RF verdict (`Record-Dm32RfTest.ps1`): separate VHF/UHF baselines and positive controls, all 14 attempts on both bands, NaN/Infinity/blank/out-of-range never pass, the firmware's TX counters after the set, the codec approval's pattern | [`tools/test_rf_verdict.py`](tools/test_rf_verdict.py) | `make test-tools` |
| Stable baseline: BASELINE.md's hashes, codec-id, keep-below and upstream pin agree with MANIFEST.txt, CODEC_MANIFEST.txt and the submodule | [`tools/test_baseline.py`](tools/test_baseline.py) | `make test-tools` |
| Offline System Manager (`dm32-sysmgr.py`): multi-system plans checked as a whole (numbers, names, system codes, talkgroups, channels, listen only), records numbered across systems and equal to the records tool's, read-back diff with field-level differences, no radio access | [`tools/test_sysmgr.py`](tools/test_sysmgr.py) | `make test-tools` |
| Replay converter (`dm32-t3-convert.py`): CRC equal to upstream's, the synthetic text log and the stand-in lab capture convert, a lab capture without authorisation or profile is refused, a lab site cannot land in the tracked tree, a t3gen site to CSV and back byte for byte with the same t3sim verdict | [`tools/test_t3_convert.py`](tools/test_t3_convert.py) | `make test-tools` |
| The records checker of the on-radio System Manager (`tests/sysmgr/check_records.py`) | [`tools/test_sysmgr_records.py`](tools/test_sysmgr_records.py) | `make test-tools` |
| Interop traceability: every requirement of research/13 and 26 in `simulation/requirements.tsv`, every listen-only one with existing scenarios or a stated reason, every scenario covering one | [`tools/test_interop_trace.py`](tools/test_interop_trace.py) | `make test-tools` |
| Windows kits under **Windows PowerShell 5.1**: PowerShell's own parser on every script, the guards, both verdict scripts end to end offline, the codec approval with the logs they write | [`windows/Invoke-PsKitTests.ps1`](windows/Invoke-PsKitTests.ps1) | CI job `windows-ps` |
| Install package: the lab image equals `hardware/install-kit/MANIFEST.txt`, reproducible zip | `tools/make-install-package.sh` | `make install-package` |
| Linked lab image has no keying code | `tools/check-no-rf.sh` (run by `make fw-variants`) | `make fw-variants` |
| Hardware in the loop | upstream `tests/hil` (pytest); **not used** until phase 3 and the owner's go-ahead | n/a |

Test levels (P1-P3 on the host, R for RF, H for hardware): [research/12](../research/12_TIER3_VALIDATION.md). Results of 2026-12-03: [research/10_REGRESSION_RESULTS.md](../research/10_REGRESSION_RESULTS.md). Every recorded
result names the pin, the command and the output summary.
