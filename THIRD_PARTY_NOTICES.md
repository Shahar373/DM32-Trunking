# Third-party notices

This repository holds no third-party source files of its own. Third-party code reaches it only through the
`upstream/RadioFoundry` submodule, pinned at `a8941a69a2bf0f6846bae4a0739b6e55ff9772f4`, together with the nested
submodules that commit pins. This page records the licenses found there on 2026-12-03, and what this project must do
to comply if it ever ships source or binaries built from them.

**DM32-Trunking's own license is not chosen yet.** The project owner decides it. MIT matches upstream and keeps
combining simple. Until it is chosen, the project's own files carry no license header.

## 1. RadioFoundry

| Item | Value |
|---|---|
| Upstream | https://github.com/RadioFoundry/RadioFoundry |
| Commit | `a8941a69a2bf0f6846bae4a0739b6e55ff9772f4` |
| License | MIT, "Copyright (c) 2026 The RadioFoundry Authors (see AUTHORS)" |
| License files | `LICENSE`, `AUTHORS`, `CONTRIBUTORS`, `LICENSES/`, `REUSE.toml` |
| Upstream guidance | `FORKING.md`: keep the `LICENSE`, `AUTHORS` and `CONTRIBUTORS` files and every SPDX and copyright line, add ours *below* theirs, and keep the `License:` line of the radio's About page in any image |

### 1.1 License identifiers found in the tree

Counted from the `SPDX-License-Identifier` lines of the 3,104 tracked files, nested submodules excluded:

| SPDX identifier | Files | What |
|---|---:|---|
| MIT | about 1,800 | RadioFoundry's own code and docs |
| MIT AND ISC | 3 | `core/dmr/dmrPrivacy.c`, `tests/host/dmrPrivacyTest.c` (key tables from DSD-FME `bp.h`, ISC), `core/mbe/mbe2400_tab.c` (mbelib codebooks, ISC) |
| ISC | 2 | `core/mbe/imbe_dec.c`, `core/mbe/imbe_tab.c` (mbelib, "Copyright (C) 2010 mbelib Author") |
| BSD-2-Clause | 10 | the Spleen bitmap fonts (`core/ui/fonts/spleen_*.inc`) and others listed in `LICENSES/` |
| OFL-1.1 | 6 | the JetBrains Mono fonts (`core/ui/fonts/jbmono_*.inc`) and the CJK font data |
| Apache-2.0 | (`REUSE.toml`) | Tom Select, `site/static/vendor/tom-select/` (website only, not firmware) |
| BSD-3-Clause | (`REUSE.toml`) | `platform/stm32f4/stm32f4xx_hal_conf.h` (STMicroelectronics; STM32F4 only) |
| MIT AND GPL-3.0-or-later | 1 | **not code**: an example header inside `FORKING.md` |

No GPL, LGPL or non-commercial code was found. Upstream's `docs/CLEANROOM.md` forbids GPL code and code from the
non-commercial "aftermarket firmware", and upstream's CI runs `reuse lint` and `tools/license_grep.sh` to enforce it.

### 1.2 Nested submodules (pinned by RadioFoundry)

| Component | Commit | License | In a DM-32UV image |
|---|---|---|---|
| FreeRTOS-Kernel | `3a22924e` | MIT | yes |
| newlib (C library of the csky-elf toolchain) | toolchain 14.2.0 | BSD-style | yes (`platform/hrc7000/THIRD_PARTY`) |
| TinyUSB | `1a0e4020` | MIT | no (STM32F4 only) |
| STM32F4 HAL driver | `b6f0ed38` | BSD-3-Clause | no |
| CMSIS device F4 | `0fa0e489` | Apache-2.0 | no |
| CMSIS core | `b7487de1` | Apache-2.0 | no |

## 2. Never in this repository

| Item | Owner | Why |
|---|---|---|
| AMBE+2 vocoder (codec bytes) | DVSI | proprietary. Upstream extracts it at install time from the user's own stock file and never ships it. This project does the same |
| Stock firmware files (`DM32_NRF_049_20251017.bin` and others) | Baofeng | proprietary |
| Program or data flash dumps, codeplugs, calibration | the radio's owner | personal data, and the calibration is unique to one radio |
| ETSI, DMR Association or Motorola documents | their publishers | redistribution not allowed. `research/references/` holds a list, not the files |
| Code or data from Motorola, Hytera or other vendor firmware or CPS | their owners | see [docs/RESEARCH-RULES.md](docs/RESEARCH-RULES.md), clean room |
| GPL code (for example SDRTrunk, DSD-FME, OP25, MMDVMHost) | their authors | allowed as *external tools* for observation, never copied in, unless the owner deliberately chooses a GPL license for the project |

## 3. Obligations if this project ships

- **Source:** keep `upstream/RadioFoundry` intact, with its `LICENSE`, `AUTHORS`, `CONTRIBUTORS`, `LICENSES/` and
  SPDX headers. A file copied out of upstream keeps its header, and ours goes below it.
- **Firmware image:** ship RadioFoundry's `LICENSE` text and the FreeRTOS (MIT) and newlib (BSD) notices with every
  binary, and keep the `License:` line on the radio's About page.
- **Patents and standards:** the MIT and ISC licenses grant no patent rights. DMR (ETSI TS 102 361) and the vendor
  trunking systems may be covered by patents. Review this before any distribution beyond research.
