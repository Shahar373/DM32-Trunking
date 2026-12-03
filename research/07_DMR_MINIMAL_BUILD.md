# 07 — DMR minimal build for the DM-32UV

Upstream RadioFoundry `a8941a69`, BOARD=dm32, csky-elf GCC 14.2.0, `-Os`, `-ffunction-sections`, `--gc-sections`,
no LTO. Built locally on 2026-12-03. Nothing was flashed, and no radio was attached. Everything here is
static (link-time) evidence. How the image behaves on a radio is **UNKNOWN** until a lab run (ROADMAP 3.4).

## 1. What was asked, and what this build is

A separate DM-32UV build configuration with DMR Tier II, DMR Tier III, FM receive, the UI, the audio codec glue, the
hardware drivers and diagnostics, and without P25, NXDN, APRS, the hotspot, IP networking and other parts this project
does not need. The submodule is not modified, and the full image still builds.

**How:** upstream already has a `CONFIG_` switch for every one of those parts (`config/features.mk`). The minimal
build is the unmodified tree with switches given on the `make` command line. The list is in
[`firmware/configs/dmr-minimal.cfg`](../firmware/configs/dmr-minimal.cfg), and
[`tools/fw-variants.sh`](../tools/fw-variants.sh) builds it next to the full image. Upstream calls a build with
command-line switches preset `custom`. No upstream file is changed, so no patch is needed.

**Not in RadioFoundry at all:** M17, D-STAR and YSF (System Fusion). There is nothing to remove.

| Variant | How it is built | Purpose |
|---|---|---|
| `full` | `make BOARD=dm32` on the unmodified tree | upstream's default image, the reference |
| `minimal` | the same tree + `dmr-minimal.cfg` | the DMR platform with room for development |
| `rx-only-lab` | `firmware/patches/rx-only` applied to a copy (`tools/overlay.sh`) + [`rx-only-lab.cfg`](../firmware/configs/rx-only-lab.cfg) | a lab image that cannot key the transmitter (doc 09) |

```sh
export PATH="$(tools/fetch-csky-toolchain.sh):$PATH"
make fw-variants          # or fw-variants-repro: each variant built twice, SHA-256 compared
make fw-sweep             # one image per removed group (section 3)
```

## 2. What is removed and what stays

From `make print-config` for each variant (`build/fw-variants/*/config.txt`):

| Removed by `dmr-minimal.cfg` (with what the switch pulls in) | Kept |
|---|---|
| P25, P25_TRUNK | FM (RX and TX), CTCSS/DCS, VFO, scan |
| NXDN, NXDN_SCRAMBLER | DMR Tier II: voice, data, SMS, TMS, ARS, LRRP, emergency, privacy, AES, roaming |
| APRS, APRS_AFSK, APRS_DMR, APRS_RX, APRS_IGATE, NET_APRSIS, NET_KISS | DMR Tier III: DMR_TRUNK, TRUNK_TX, TRUNK_SUPL, TRUNK_GW |
| HOTSPOT, HOTSPOT_SPLIT | the AMBE+2 glue (the codec stays outside the image, as upstream) |
| NET_PPP, NET_TCP, NET_HTTP (+GZIP), NET_WEBCTL, NET_RIGCTL, MDNS, TFTP (+IDDB), SNMP | GPS (receiver and position) |
| DMR_IP_GATEWAY, DMR_CONTROL_STATION | UI (English), CPS, hostlink |
| SFR, SFR_CWID, DUALPATH_RX | DEBUGLINK, DIAG, CRASH_LOG, WATCHDOG, TASK_STACKS |
| SATELLITE_TLE, GPS_SKY, BCAST_FM, AM_RX | every hardware driver of the board (HR_C7000, FD6818, display, keys, flash, audio) |
| LANG_ES | STUB_ENTRY (removed in `rx-only-lab`; doc 09) |

`DMR_CONTROL_STATION` and `SFR`'s dependents are switched off by upstream's dependency rules, not by our list.

## 3. Savings per group (`tools/fw-sweep.sh`)

Each row is the full image with **one** group switched off, from [`firmware/configs/feature-sweep.txt`](../firmware/configs/feature-sweep.txt).
Flash is the `.bin` size, and RAM is the linker's RAM region. The groups overlap (P25 trunking is inside P25, and the IP
gateway needs PPP), so the rows do not add up to the total.

| Group off | Flash (B) | Flash saved | RAM (B) | RAM saved |
|---|---:|---:|---:|---:|
| none (baseline) | 779,960 | — | 196,376 | — |
| IP networking (NET_PPP, DMR_IP_GATEWAY) | 705,324 | 74,636 | 181,912 | 14,464 |
| P25 | 731,364 | 48,596 | 195,632 | 744 |
| Spanish UI text | 737,224 | 42,736 | 196,368 | 8 |
| APRS | 740,980 | 38,980 | 183,448 | 12,928 |
| Hotspot | 744,068 | 35,892 | 185,232 | 11,144 |
| Satellite tracking | 744,840 | 35,120 | 195,016 | 1,360 |
| Zone share (*kept*) | 761,732 | 18,228 | 191,576 | 4,800 |
| DMR Tier III TX (*kept in minimal*) | 765,948 | 14,012 | 195,872 | 504 |
| SFR | 766,292 | 13,668 | 194,816 | 1,560 |
| NXDN | 767,924 | 12,036 | 194,992 | 1,384 |
| Privacy (*kept*) | 772,396 | 7,564 | 195,440 | 936 |
| GPS sky view | 772,892 | 7,068 | 196,208 | 168 |
| FM TX tones, DTMF (*kept in minimal*) | 776,844 | 3,116 | 196,296 | 80 |
| Broadcast FM | 776,144 | 3,816 | 196,336 | 40 |
| AM receive | 778,668 | 1,292 | 196,368 | 8 |
| *for scale only:* the debug link | 680,080 | 99,880 | 192,696 | 3,680 |
| *for scale only:* all of DMR trunking | 738,756 | 41,204 | 190,600 | 5,776 |

The two "for scale" rows are measurements, not candidates. The debug link is the project's diagnostic path, and
trunking is the project's subject.

## 4. Result

| | full | minimal | rx-only-lab |
|---|---:|---:|---:|
| `.bin` (B) | 779,960 | 459,036 | 435,768 |
| FLASH used / 901,120 B | 86.55 % | 50.94 % | 48.36 % |
| FLASH free (B) | 121,160 | **442,084** | 465,352 |
| RAM used / 211,456 B | 196,376 (92.87 %) | 150,696 (71.27 %) | 149,912 (70.90 %) |
| RAM free at link (B) | 15,080 | **60,760** | 61,544 |
| warnings | 0 | 0 | 0 |
| static stack check (13 entries) | all ok | all ok | all ok |
| `.bin` SHA-256 | `8e43ead2…85d85` | `d684363c…af0700` | `d66e63a6…3c868f` |
| rebuilt elsewhere | identical | identical | identical |

The minimal build saves **320,924 B of flash (−41 %)** and **45,680 B of RAM (−23 %)**, while every function asked for
is still in the image. Doc 08 gives the per-section numbers, and doc 10 has the full hashes and the reproducibility record.

## 5. Status

| Item | Status |
|---|---|
| Minimal image builds, 0 warnings, static stack check passes | VERIFIED (local, 2026-12-03) |
| Same `.bin` and stripped ELF from a fresh clone at another path | VERIFIED |
| Full image unchanged by this work (`8e43ead2…`, as in doc 02) | VERIFIED |
| Tier II and Tier III host tests pass (they build the same `core/` sources) | VERIFIED (doc 10). The host tests use their own switch sets, not `dmr-minimal.cfg` |
| The minimal image boots and receives DMR on a radio | **UNKNOWN** (no device access in this phase) |
| CI builds the variants | IMPLEMENTED_NOT_TESTED (firmware job added; workflow dispatch was refused with HTTP 403 in phase 2) |

## 6. Notes for later phases

- Switching off a group with `CONFIG_*=n` is upstream's supported way and needs no patch. A new feature can be
  removed the same way, so later pin moves cost little.
- The minimal set keeps Tier III TX, FM TX tones and DTMF, because the request listed only the groups above. The lab
  image switches them off (doc 09).
- If more RAM is needed later, zone share (4.8 KB RAM) is the next candidate that does not touch DMR. Doc 08 §5
  lists the other candidates.
