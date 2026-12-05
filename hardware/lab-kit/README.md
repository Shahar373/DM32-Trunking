<!-- SPDX-License-Identifier: MIT -->

# DM-32UV Tier III receive lab kit (Phase 10.7)

Offline and read-only tools for the closed-bench validation of the Tier III receive path
([research/29g](../../research/29g_PHASE10_7_LABORATORY_PREPARATION.md), [29h](../../research/29h_PHASE10_8_HRC7000_DEEP_INVESTIGATION.md)).
Hebrew guide: [LAB_GUIDE_HE.md](LAB_GUIDE_HE.md).

Nothing here writes or flashes the radio, and nothing transmits. The only radio access is `rfoundry_debug.py view`.
The bench generator is started by the operator by hand, only after a signed approval.

| File | What it is |
|---|---|
| `Invoke-Dm32Lab.ps1` | PowerShell 5.1 front end: `-Action matrix, signals, verify, collect, compare, report, bench-plan` |
| `lab-matrix.json` | the 31 cases (HOST, SIMULATION, PHYSICAL), the criteria, the bench steps |
| `approval.template.json` | the bench approval; refused until every field is filled |
| `profiles/lab-single-site.json`, `profiles/lab-multi-site.json` | synthetic System Manager profiles for the generator's system (listen only, placeholder frequencies) |
| `corpus/corpus.jsonl` | the 27-case synthetic ETSI corpus (`dmr-tscc-synth.py`'s own) |
| `results/verify-simulation-*.csv` | the offline validation run (numpy and plain Python) |

The Python behind it: `tools/dm32-lab.py`, `tools/dmr-4fsk-analyze.py`, `tools/dmr-tscc-synth.py`.

```
.\Invoke-Dm32Lab.ps1 -Action signals                       # C:\dm32\lab\signals
.\Invoke-Dm32Lab.ps1 -Action verify                        # PASS / FAIL per file, offline
.\Invoke-Dm32Lab.ps1 -Action collect -Port COM4 -Label p1-before
.\Invoke-Dm32Lab.ps1 -Action collect -Port COM4 -Label p1-after -Count 12 -EverySeconds 5
.\Invoke-Dm32Lab.ps1 -Action compare -Case P1 -Before C:\dm32\lab\runs\p1-before.json -After C:\dm32\lab\runs\p1-after.json
.\Invoke-Dm32Lab.ps1 -Action report
.\Invoke-Dm32Lab.ps1 -Action bench-plan -Case P1 -Approval C:\dm32\lab\approval.json
```

Exit codes: 0 PASS or done, 1 FAIL, 2 refused or usage, 3 INCONCLUSIVE. A firmware counter is never an RF
measurement: the RSP1B's independent decode and waterfall are.

Tests: `tests/tools/test_dm32_lab.py`, `tests/tools/test_4fsk_analyze.py`, `tests/tools/test_ps_kit.py`, and
`tests/windows/Invoke-PsKitTests.ps1` section 6 (Windows CI).
