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
| P3: the Tier III receive path through the radio core and simulated modem, lab and default builds | [`simcore/`](simcore/) on the patched overlay | `make test-simcore` |
| Offline backup verifier: NRF-049 codec window, exactly one calibration page, `cal_page.bin` in the sums (synthetic files) | [`tools/`](tools/) | `make test-tools` |
| Linked lab image has no keying code | `tools/check-no-rf.sh` (run by `make fw-variants`) | `make fw-variants` |
| Hardware in the loop | upstream `tests/hil` (pytest); **not used** until phase 3 and the owner's go-ahead | n/a |

Test levels (P1-P3 on the host, R for RF, H for hardware): [research/12](../research/12_TIER3_VALIDATION.md). Results of 2026-12-03: [research/10_REGRESSION_RESULTS.md](../research/10_REGRESSION_RESULTS.md). Every recorded
result names the pin, the command and the output summary.
