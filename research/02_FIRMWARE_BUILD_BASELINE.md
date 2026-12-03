# 02 — Firmware build baseline (unmodified RadioFoundry, BOARD=dm32)

Date: 2026-12-03. Upstream: RadioFoundry `a8941a69a2bf0f6846bae4a0739b6e55ff9772f4` (MIT), unmodified.
Status labels: VERIFIED, IMPLEMENTED_NOT_TESTED, PARTIAL, UNKNOWN, NOT_IMPLEMENTED.

## 1. Summary

| Item | Status | Evidence |
|---|---|---|
| Upstream dm32 image builds with the pinned toolchain | **VERIFIED** (this project's Linux container) | `make upstream-fw-check`, 0 warnings |
| Listen-only trunking build (`CONFIG_DMR_TRUNK_TX=n`) builds | **VERIFIED** (build only) | same script, `rxonly` config |
| `.bin` is reproducible from a fresh clone at another path | **VERIFIED** | identical SHA-256 (section 5) |
| Full ELF and map are reproducible | PARTIAL: they differ only in DWARF absolute paths | the ELF with debug info stripped is identical |
| GitHub Actions firmware job (`firmware=true`) | **NOT RUN**: `workflow_dispatch` returned HTTP 403 for this session's token | section 6 gives the manual steps |
| The image runs on a radio | NOT TESTED. Out of scope: nothing was flashed | — |

## 2. Toolchain

| Item | Value |
|---|---|
| Compiler | `csky-elf-gcc (GCC) 14.2.0`, the version upstream pins |
| Binutils | GNU ld 2.43.1 |
| Source | the toolchain layer of upstream's CI image `ghcr.io/radiofoundry/rfoundry-csky-gcc14:20261011b`, layer `sha256:1375ddea5d102e07053d7b1989e717e1ad5a6c8889742e5be470f82db4f2c6b0` |
| `csky-elf-gcc` binary SHA-256 | `bc2d15a13f79733d8e5d637a46da53a78324716514f50160c992062c4dcd5892` |
| Fetch | `tools/fetch-csky-toolchain.sh`: anonymous pull from ghcr.io, checks that the image manifest still lists the pinned layer, checks the layer's SHA-256, extracts `opt/csky-elf` to `~/.cache/dm32-trunking/csky-elf-14.2.0`. No Docker needed |
| Host | Linux x86_64 (Ubuntu 24.04 container) |
| Nested submodules | all five, as `Makefile:59` demands (FreeRTOS `3a22924e`, cmsis-core `b7487de1`, cmsis-device-f4 `0fa0e489`, stm32f4xx-hal-driver `b6f0ed38`, tinyusb `1a0e4020`). Only FreeRTOS is linked into a dm32 image |

## 3. Build settings (upstream's, unchanged)

| Setting | Value | Source |
|---|---|---|
| CPU flags | `-mcpu=ck803s -mlittle-endian -mno-high-registers -msoft-float` | `platform/hrc7000/platform.mk:14` |
| Optimisation | `-Os -g3 -ffunction-sections -fdata-sections -fno-common` | `Makefile:315-319` |
| Link | `--gc-sections`, map, `--print-memory-usage`; linker script `boards/dm32/memory.ld` | `Makefile:328-329` |
| LTO | off (`LTO ?= 0`) | `Makefile:336` |
| Features | `boards/dm32/config.mk` defaults: every feature the radio has hardware for, P25/P25 trunking/NXDN included; `CONFIG_DMR_TRUNK=y`, `CONFIG_DMR_TRUNK_TX=y` | `make print-config` output kept in `build/fw-baseline/default/config.txt` |
| Build stamp | clean tree → commit time (`RFOUNDRY_GIT_TIME`); source string fixed with `BUILD_SOURCE=fork BUILD_SOURCE_REPO=Shahar373/DM32-Trunking` | `tools/build_source.py` |
| Image version string | `a8941a69 1796238474 fork Shahar373/DM32-Trunking` | `version` |

The listen-only build adds only `CONFIG_DMR_TRUNK_TX=n`. `print-config` shows that it turns three switches from y to n:
`CONFIG_DMR_TRUNK_TX`, `CONFIG_DMR_TRUNK_SUPL`, `CONFIG_DMR_TRUNK_GW`.

## 4. Results

| Config | `.bin` bytes | FLASH (880 KB) | RAM (211,456 B) | MODEM_BSS (12,128 B) | Warnings |
|---|---|---|---|---|---|
| default | 779,960 | 86.55 % | 196,376 B, 92.87 % | 6,144 B, 50.66 % | 0 |
| rxonly (`CONFIG_DMR_TRUNK_TX=n`) | 765,948 | 85.00 % | 195,872 B, 92.63 % | 6,144 B | 0 |

| Config | SHA-256 |
|---|---|
| default `.bin` | `8e43ead2aff35a1dca0350b5c0971704079c3c9d28c8b7c084f4aeba77d85d85` |
| default `.elf` | `6c495f09a417d1179a488ba8a6df51e8e3b5df445b24c09d0ddbae7a5cadce44` |
| default `.map` | `43a0d7b3e67256fe24865c5a531c021033a7282c83d206480433c7740614e966` |
| default `.elf`, debug info stripped (`csky-elf-strip -g`) | `ace94f5377da5f1c9eb7acf7c5eb2a13afe4cf5e9bcad50e10212bd242b32ca5` |
| rxonly `.bin` | `4c4f8bd542478f86217fcb6cd0bc472c0cceb6c8f55064de257103ce5ed6c5a2` |
| rxonly `.elf` | `0fd7ce95d0ef1d5abba20fab2a66cb53bd3a4f80854547c7bf8324b441d24f23` |
| rxonly `.map` | `4508407e5a18851b9c4987a34586eb422c4dd980e270edc154f455b610c0a06a` |

Each `.bin` is the application image only. It holds **no codec**: upstream's installers merge the codec from the
radio's own stock firmware at install time. The images are not committed (`build/` is ignored) and must not be
flashed in this phase. Sections, stacks and per-module sizes: [06_EMBEDDED_RESOURCE_BUDGET.md](06_EMBEDDED_RESOURCE_BUDGET.md).

## 5. Reproducibility

`tools/fw-baseline.sh --repro` clones `https://github.com/RadioFoundry/RadioFoundry.git` at the pin into a fresh
temporary directory and builds the default config again with the same build directory name.

| Output | Result |
|---|---|
| `rfoundry_dm32.bin` | **identical** (`8e43ead2…5d85`) |
| ELF without debug info | **identical** (`ace94f53…32ca5`) |
| full ELF | differs (`6c495f09…` vs `09fd2307…`): `DW_AT_comp_dir` and `.debug_str` hold the absolute build path |
| map | differs (`43a0d7b3…` vs `41ec2ed2…`): the `.debug_str` sizes that follow from the path |

What goes onto a radio is the `.bin`, so for flashing purposes the build is reproducible. Building at the same
absolute path would make the ELF identical too. Not tried.

Two traps found and fixed on the way:
- the build-source string depends on the environment (`local` / `fork` / `official`), so it is now set explicitly;
- the build directory name ends up in the map, so the repro build uses the same name.

## 6. GitHub Actions

`.github/workflows/ci.yml`:
- job `host`: runs `make env check test` on every push;
- job `firmware`: runs only on a manual `workflow_dispatch` with `firmware=true`. It bootstraps all submodules, fetches
  the pinned toolchain, runs `tools/fw-baseline.sh --repro`, writes a job summary and uploads `build/fw-baseline` as
  the artifact `fw-baseline-<commit>` (kept 30 days).

**Status: the firmware job has not run.** The dispatch request from this session got
`HTTP 403 Resource not accessible by integration`. To run it:

1. GitHub → `Shahar373/DM32-Trunking` → **Actions** → workflow **ci** → **Run workflow**.
2. Branch: `claude/wizardly-meitner-1e2y20`; tick **firmware**; **Run workflow**.
3. When it finishes, download the artifact `fw-baseline-<commit>`, and compare its `default/sha256.txt` with section 4.

Or from a computer with the GitHub CLI signed in:

```bash
gh workflow run ci.yml --repo Shahar373/DM32-Trunking --ref claude/wizardly-meitner-1e2y20 -f firmware=true
```

The same build locally (Linux or WSL2):

```bash
tools/bootstrap.sh --firmware
```

```bash
export PATH="$(tools/fetch-csky-toolchain.sh):$PATH"
```

```bash
make upstream-fw-repro
```

Results land in `build/fw-baseline/`. If CI gives a different `.bin` SHA-256, the reproducibility claim above is
wrong for that environment: record it, do not adjust the table.
