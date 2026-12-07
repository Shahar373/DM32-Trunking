# DM32-Trunking

Research and development toward open firmware for the **Baofeng DM-32UV** with DMR trunking: ETSI Tier III,
Motorola Capacity Plus, Linked Capacity Plus and Capacity Max. The project builds on
[RadioFoundry](https://github.com/RadioFoundry/RadioFoundry), the MIT-licensed open firmware that already runs on the
DM-32UV and implements a Tier III mobile station.

> **סיכום בעברית:** פרויקט מחקר ופיתוח לקושחה פתוחה עבור Baofeng DM-32UV, עם דגש על DMR Trunking (Tier III,
> Capacity Plus, Linked Capacity Plus, Capacity Max). הפרויקט נמצא כעת **בשלב מחקר בלבד**: אין שינוי בקושחה המקורית,
> אין צריבה למכשיר ואין מימוש פרוטוקולים חדשים. הבדיקות מתבצעות בסימולציה, ובהמשך במעבדה מורשית במצב RX Only.

## Status: research, no radio (phases 0-2)

| Rule | In force |
|---|---|
| Upstream firmware is not modified | yes. `upstream/RadioFoundry` is pinned and checked clean. Our changes are a patch queue applied to a copy (`tools/overlay.sh`) |
| Nothing is written to a radio | yes. No flash target, no flashing tool |
| No new protocol code | yes, except the receive-only Capacity Plus rest channel pilot the owner asked for: a lab patch, off by default ([research/30](research/30_CAPPLUS_REST_PILOT.md)) |
| Testing | host simulation first, then an authorised lab, **receive only** |

The full rules are in [docs/RESEARCH-RULES.md](docs/RESEARCH-RULES.md), and the plan is in [ROADMAP.md](ROADMAP.md).

## Goals

| Goal | Starting point in upstream (pinned `a8941a69`) | Our work |
|---|---|---|
| DMR Tier II: keep it working | implemented and checked on air on the DM-32UV | regression tests, so trunking work never breaks conventional DMR |
| DMR Tier III: verify the existing implementation | a full ETSI TS 102 361-4 mobile station (`core/dmr/trunk`, `docs/spec/dmr-trunking.md`) with host tests and a listen-only build switch | independent verification against the standard, recordings and the radio, receive only |
| Capacity Plus | none. Upstream decodes FID 0 only and ignores vendor CSBKs | protocol research from public material and passive lab observation; a receive-only pilot showing the last Rest LSN on a fixed carrier, host-tested, not yet on a radio ([research/30](research/30_CAPPLUS_REST_PILOT.md)) |
| Linked Capacity Plus | none | as above, multi-site |
| Capacity Max Interoperability | partly, as far as the system speaks standard ETSI Tier III to third-party radios | find what a standard Tier III MS needs to work with it |
| Capacity Max Advantage | none | research only. Feasibility is open (see [protocols/README.md](protocols/README.md)) |

## Target radio

Baofeng DM-32UV, stock firmware **`DM32.NRF.01.049`** (verified on the radio), RadioFoundry board `dm32`, HR_C7000
SoC and FD6818 RF chip (expected). The RF section revision is UNKNOWN. Details and open questions:
[hardware/DEVICE_PROFILE.md](hardware/DEVICE_PROFILE.md). Backup procedure: [hardware/BACKUP_RESTORE_GUIDE.md](hardware/BACKUP_RESTORE_GUIDE.md).

Research results so far: [research/](research/README.md) documents 02-06 (firmware build baseline, DMR core, ETSI Tier III
traceability, vendor trunking gaps, resource budget).

## Layout

| Path | What |
|---|---|
| [upstream/](upstream/README.md) | RadioFoundry as a pinned, read-only submodule, and the pin record |
| [research/](research/README.md) | notes, reference list, capture rules |
| [protocols/](protocols/README.md) | one folder per protocol target: what is known, sources, open questions |
| [firmware/](firmware/README.md) | build configurations (DMR-minimal, lab RX-only) and the RX-only patch queue |
| [simulation/](simulation/README.md) | host-side models and replay of recorded control channels |
| [tests/](tests/README.md) | test levels and our own tests (RX-only) |
| [hardware/](hardware/README.md) | the target radio, lab set-up, RF safety |
| [tools/](tools/) | bootstrap, pin check, environment check, test runners |
| [docker/](docker/), [.devcontainer/](.devcontainer/devcontainer.json) | the build and test container |
| [docs/](docs/) | development environment (Windows, WSL2, Docker) and research rules |
| [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) | licenses |

## Quick start

On Linux, WSL2 or macOS:

```bash
git clone --recurse-submodules -b claude/wizardly-meitner-1e2y20 https://github.com/Shahar373/DM32-Trunking.git
```

```bash
cd DM32-Trunking && tools/bootstrap.sh && make env check test
```

`make test` runs upstream's DMR Tier III host tests from the pinned, unmodified tree in a few seconds. For Windows
(WSL2 or Docker Desktop), see [docs/DEV-ENVIRONMENT.md](docs/DEV-ENVIRONMENT.md).

## License

Not chosen yet. The owner decides; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Upstream is MIT.
