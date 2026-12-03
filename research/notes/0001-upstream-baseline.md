# 0001: upstream baseline at the pin

| Item | Value |
|---|---|
| Date | 2026-12-03 |
| Upstream | RadioFoundry `a8941a69a2bf0f6846bae4a0739b6e55ff9772f4` (2026-12-02), unmodified |
| Machine | Linux x86_64 container, cc (GCC), Python 3.13 |
| Radio | none: host-only |

## Tier III host tests (`make test`)

| Test | Result |
|---|---|
| t3PduTest | 114 vectors, 1253 checks, 0 failures |
| t3MsTest | 34398 checks, 0 failures |
| t3AccessTest | 8678 checks, 0 failures |
| t3SiteTest | 11 checks, 0 failures. A recorded TSCC (1001 bursts): engine camped after 60 ms, 497 CSBKs with 0 CRC errors, 0 foreign FIDs |
| t3CodeplugTest | all passed |
| t3ViewTest | 0 failures |
| t3ReplayTest | **skipped**: `RFOUNDRY_T3_RECORDINGS` not set (recordings are kept outside upstream's repository) |

Run time about 2 s.

## Whole host suite (`make test-all`)

Exit status 0 in 2 min 55 s (8 jobs). Every test target passed, and `radioCoreTest` passed in its variants
(7142, 6981, 7142 and 7389 checks; the trunking tests `test_t3_*`, `test_t3_never_keys` among them). Skipped:
`t3ReplayTest` (as above), and the SNMP interop check (system SNMP tools not installed).

## Receive-only configuration (`make upstream-config`)

`make BOARD=dm32 CONFIG_DMR_TRUNK_TX=n print-config`: `DMR=y DMR_TRUNK=y DMR_TRUNK_TX=n DMR_TRUNK_SUPL=n DMR_TRUNK_GW=n`.
The switch is accepted and its dependants follow it.

## Not done

- **Firmware compile** (`make upstream-fw-check`): not run. This container has neither `csky-elf-gcc` nor a running
  Docker daemon. ROADMAP 0.7 stays open.
- Pin check after both runs: clean. The build products stay inside upstream's ignored paths.
