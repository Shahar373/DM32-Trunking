<!-- SPDX-License-Identifier: MIT -->
<!-- Copyright (c) 2026 The DM32-Trunking Authors -->

# 28 — Phase 9: the integrated RX-only System Manager + NRF-049 codec firmware, its upgrade kit, voice LC on air

**Status: prepared offline, never run on a radio.** Nothing was flashed. The installed codec image (`658c180f…`) is the
stable rollback baseline; its manifests (`hardware/install-kit/MANIFEST.txt`, `CODEC_MANIFEST.txt`, `BASELINE.md`) are
unchanged. External RF verification is **NOT RUN** and stays a precondition of the upgrade. Tier III, Capacity Max
and Capacity Plus are **not verified**. Upstream pin `a8941a69`, unmodified. 2026-12-04.

| Objective | Where | Status |
|---|---|---|
| 1. Integrated RX-only System Manager image for the NRF-049 codec | §1; variant `rx-only-sysmgr`, overlay 0001-0003 | IMPLEMENTED_NOT_TESTED on the radio; build, repro and no-RF VERIFIED |
| 2. Local Windows codec merge from the owner's stock file | §2; `hardware/sysmgr-kit/New-Dm32SysmgrCodecImage.ps1` | IMPLEMENTED_NOT_TESTED (no Windows here; static PS checks pass) |
| 3. FM, DMR and AMBE+2 audio preserved | §1.3 | PARTIAL: the same receive and codec code and windows as the installed image (VERIFIED by build and symbols); on the radio NOT RUN |
| 4. No overlap of application and codec slot | §1.2 | VERIFIED (linker, symbols, prep tool) |
| 5. Upgrade preparation tool and Windows kit | §3; `tools/dm32-sysmgr-prep.py`, `hardware/sysmgr-kit/` | IMPLEMENTED; host tests pass |
| 6. Rehearsals: upgrade, interrupted, recovery, rollback | §4 | VERIFIED on upstream's emulated radio (offline) |
| 7. Bootloader, calibration, data flash preserved | §3.2, §4 | VERIFIED offline in every rehearsal |
| 8. Editor: calculated plans vs explicit channel tables | §5 | assessed; one bug fixed (overlay 0003); gaps listed |
| 9. Complete voice LC over the simulated air | §6 | IMPLEMENTED; host tests pass |
| 10. Artifacts, hashes, regression, memory, Hebrew guide | §7, §8; `hardware/sysmgr-kit/INSTALL_GUIDE_HE.md` | see there |

## 1. The integrated image

### 1.1 Build

`firmware/configs/rx-only-sysmgr.cfg`: the lab RX-only image (`RFOUNDRY_LAB_NO_RF`, no transmit path) plus
`CONFIG_T3_MGR=y`. Patch queue `firmware/patches/rx-only-sysmgr/`:

| Patch | SHA-256 | What |
|---|---|---|
| 0001 | `ec767f0d…a56f` | the no-RF patch, identical to `rx-only`'s |
| 0002 | `d8e2057e…4990` | the System Manager (Phase 8, research/27 §4) |
| 0003 | `063abf73…c887e` | the editor keeps a PC profile's table, sites and hidden fields (§5) |

`make fw-variants-repro` builds every variant twice in separate trees: both `.bin` identical
(`build/fw-variants/repro.txt`). The ELF and map differ only by build paths, as before.

| Image | SHA-256 | Size |
|---|---|---|
| `rx-only-sysmgr` (application only, raw, linked at 0x0300C000) | `bbcce04a8d79499df7a4ac4434aa232b843b00513a25494a0d39cd268b9b6a54` | 442,532 B |
| `rx-only-lab` (installed, unchanged) | `d66e63a6e986a276be690c563fe36a6a960fb95d634a0bc7d090fa87fb3c868f` | 435,768 B |
| installed codec image (owner's PC only, unchanged) | `658c180f9d202866fa79b770952d4b52bcbe8c7f783f5b7d6589fb5dd43377b1` | 1 MB − 0xC000 |
| sysmgr + codec merged image | **not known in the repository**: it holds the owner's codec. `dm32-sysmgr-prep.py` derives and checks it; the approval names it | |

`hardware/sysmgr-kit/SYSMGR_MANIFEST.txt` is the only accepted image hash. `tools/make-sysmgr-package.sh` (or
`make sysmgr-package`) refuses to pack unless the image is shown reproducible, the no-RF check passed, the build has 0
warnings, the hash and size match the manifest, the lab image built alongside is the installed baseline, and the layout
check below passes. The zip has fixed timestamps: `dm32-rx-only-sysmgr-bbcce04a.zip`, SHA-256
`6759fc9fb7af1370d989ef91538901c6a13621986859472c01ef5c3248163acb` (the same on two runs). It holds no codec.

### 1.2 Layout: no overlap

| Region (program flash offset) | Content |
|---|---|
| 0x000000..0x00BFFF | Baofeng bootloader: never written (`check_write_range` allows 0xC000..0x100000 only) |
| 0x00C000..0x0780A4 | System Manager application (109 sectors of 4 KB, to 0x079000) |
| 0x0780A4..0x0E8000 | 0xFF: 458,588 B, 111 whole free sectors |
| 0x0E8000..0x100000 | codec slot ("DDRC" v2, tag 49): byte-identical to the installed codec image's |

`make-sysmgr-package.sh` compares the linker symbols of both ELFs (`build/fw-variants/rx-only-sysmgr/layout.txt`):
`__codec_slot` 0x030E8000, `__codec_slot_end`, the codec run window 0x00043A00..0x00058000, the table window
0x18000E48..0x18003E38, the modem SRAM `__modem_bss_lo/hi` and `__modem_pcm_end` are the same in the System Manager and
the installed lab image. The slot the radio runs today therefore loads and runs in the new image unchanged.

### 1.3 FM, DMR and AMBE+2 audio

The variant differs from the installed lab image only by `CONFIG_T3_MGR` (UI screens, the profile records and their
service, research/27 §4) and the editor fix. The receive chain, the codec loader and its windows, FM and DMR are the
same code. That is a build fact, not a radio test: FM, DMR voice and AMBE+2 audio on the upgraded radio are **NOT
RUN** and are the first post-upgrade tests (the guide, step 8).

## 2. Codec merge on the owner's PC

No proprietary byte is in the repository, the package or any log. `New-Dm32SysmgrCodecImage.ps1`:

1. checks `C:\dm32\stock\DM32_NRF_049_20251017.bin` against the NRF-049 SHA-256 (`aff6b4dc…52dd`), the System Manager
   image against `SYSMGR_MANIFEST.txt`, the installed codec image against `baseline-codec-image-sha256`;
2. runs upstream's `tools/hrc7000_codec.py --stock … --board dm32 --image <sysmgr> -o …` twice; both outputs must be
   byte-identical;
3. runs `dm32-codec-check.py --merged … --lab <sysmgr> --manifest SYSMGR_MANIFEST.txt`: the application part is the
   manifest's image, 0xFF to the slot, the slot well formed (magic, version, CRC, relocations, tag 49);
4. keeps the result as `C:\dm32\fw\rfoundry_dm32_rx-only-sysmgr_codec.bin` (never overwrites a different file).

`dm32-sysmgr-prep.py` then checks the merge against the installed image, without the stock file: merged =
System Manager image + 0xFF + **the installed image's slot**, byte for byte. A codec from another stock build, or a
different map, would fail there.

## 3. Upgrade design and tools

### 3.1 The two writes

Both are built only in `hardware/sysmgr-kit/Dm32Sysmgr.ps1` (a `tools/check-repo.sh` rule), on the install kit's guard
(refused flags, approval rules, `Invoke-Dm32Write`, the stop rules):

| Write | Command |
|---|---|
| Upgrade | `dm32-stubtool.py … --write-app rfoundry_dm32_rx-only-sysmgr_codec.bin --keep-from 0xE8000` |
| Rollback | `dm32-stubtool.py … --write-app rfoundry_dm32_rx-only-lab_codec.bin --keep-from 0xE8000` |

`--keep-from ADDR` is new in `tools/dm32-stubtool.py` (the counterpart of the codec route's `--keep-below`): every
sector the write would change must lie below ADDR, or nothing is written (exit 2). Upstream's `write_image` rewrites
only sectors whose CRC differs, so over the codec baseline the upgrade rewrites exactly the 109 application sectors
0xC000..0x79000; the slot is skipped. A radio whose slot differs (lab image without codec, RX-only recovery, stock) is
refused before the first sector write.

### 3.2 What is never written

| Area | Why |
|---|---|
| Bootloader 0x0000..0xBFFF | upstream `check_write_range` |
| Codec slot 0xE8000..0x100000 | `--keep-from 0xE8000`; identical bytes anyway |
| Data flash (calibration page 0xB3000, settings, channels) | `--write-app` writes program flash only; `--write-q128` refused by both guards |

### 3.3 Kit and gates

`Test-Dm32SysmgrReady.ps1` (reads only): tool check, the codec route's prep present (`PREP-CODEC.txt`), image hashes,
`dm32-sysmgr-prep.py` (writes `expected_sysmgr_progmem.bin`, `PREP-SYSMGR.txt`), the approval.
`Install-Dm32SysmgrImage.ps1` refuses unless all of that holds and the person types `WRITE <sha8>`.
`Restore-Dm32CodecBaseline.ps1` needs no new approval (it writes back the approved, installed image) and a typed
`ROLLBACK <sha8>`. `Test-Dm32SysmgrProgmem.ps1 -Against sysmgr|codec` compares the whole program flash by CRC.

The approval file `FLASH-APPROVAL-SYSMGR.txt` must name the merged image, the rollback image (`658c180f…`), the stock
file's hash, an all-PASS external RF measurement (`Record-Dm32RfTest.ps1`) and a PASS codec run-time check of the
installed image. The RF measurement is NOT RUN today, so the upgrade is refused until it is: the physical test
prerequisites are unchanged.

## 4. Rehearsals (offline, upstream's emulated radio, real images, synthetic codec)

`dm32-sysmgr-prep.py` runs upstream's `stubtool` against an emulated radio whose program flash starts as the expected
codec baseline and whose data flash is 16 MB of random bytes with a marker page at 0xB3000. In each rehearsal the
bootloader, the slot (where it should stay) and the whole data flash are compared after the run.

| | Rehearsal | Result |
|---|---|---|
| a | upgrade from the codec baseline | 109 sectors, all below 0xE8000; = `expected_sysmgr_progmem.bin` |
| b | upgrade interrupted after 54 of 109 sectors (exit 3), then the same command | resumes; = expected |
| c | upgrade interrupted, then rollback | = codec baseline, byte for byte |
| d | upgrade over the lab image without codec, over the RX-only recovery, over stock | 3 refusals, exit 2, nothing written |
| e | rollback from the upgraded state | 109 sectors; = codec baseline |
| f | rollback interrupted, then the same command | = codec baseline |
| g | the codec kit's RX-only recovery (`--keep-below 0x77000`) from the upgraded state | refused before writing: roll back first |
| h | return to stock (`app_from_dump.bin`) from the upgraded state | = the backup |
| i | upgrade, rollback, upgrade | = expected |

`tests/tools/test_sysmgr_prep.py` runs them on synthetic worlds too (7 tests), plus the `--keep-from` front end through
`dm32-stubtool.main` and the CLI. `tests/tools/test_ps_kit.py` checks the PowerShell kit statically (ASCII, balanced,
functions and path properties defined, each write script uses its own builder with `--keep-from 0xE8000`, the merge
and check scripts never write). **No PowerShell ran here**: the kit is checked on Windows by the owner.

## 5. The embedded editor: calculated plans and explicit channel tables

The engine resolves a channel as learned → explicit table (up to 8 programmed entries) → fixed plan formula, with up to
4 control candidates and 8 sites (`t3_plan_lookup`).

| Capability | On the radio (System Manager editor) | PC tools (`dm32-sysmgr.py`, `dm32-t3-records.py`) |
|---|---|---|
| Calculated (fixed formula) plan: base, first, separation, split | edit | edit |
| One control channel from the plan | edit (the control entry is made or moved by LCN) | edit |
| Explicit channel table entries | **kept, not editable** | edit |
| Several control candidates | **kept, not editable** | edit |
| Table-only plan (no formula, base 0) | **refused** with "Table-only plan: edit it on the PC" | edit |
| Site list | **kept, not editable** | edit |
| Learning switch, leave level, power save, fallback channel | **kept, not editable** | edit |

**Bug found and fixed (overlay 0003):** before, saving a profile on the radio deleted every channel entry of the system
(explicit table, extra control candidates, plan rows), dropped the sites, reset the hidden fields and recomputed the
control frequency from the plan. Now the save re-encodes only what the screen edits (`t3p_keep` copies the rest from
the stored record), keeps the stored control entry when its LCN and plan are unchanged, and never removes other
entries; the toast says how many were kept ("Saved (+3 entries kept)"). `tests/host/t3mgrTest.c`: 89 flows, 3 new ones
for this, and pure checks of `T3P_ERR_PLAN` and `t3p_keep`.

**Missing on the radio (documented, NOT_IMPLEMENTED):** editing table entries, control candidates, sites and the hidden
fields. They need more screens than the 8-profile editor has; the PC tools cover them.

## 6. Voice LC over the simulated air

Until Phase 8, simCoreTest added a voice LC header per call from the ground truth (`calls.tsv`). Now nothing of the
ground truth reaches the radio:

- `simulation/t3gen.c` writes on the payload channel two voice LC headers (`dt` `VLC`: the LC and RS(12,9) parity,
  mask 0x96), the embedded LC in every superframe (voice B-E carry the four 32-bit fragments, `"e"`, with their EMB
  LCSS, `"lcss"`), and a terminator with LC (`dt` `TLC`, mask 0x99) before the P_CLEAR. All built with core's own
  `dmr_lc_encode_full` / `dmr_emb_lc_encode`. Loss drops them like any record. `nohdr=P` drops the headers of P % of
  the calls.
- `tests/simcore/simCoreTest.c` stands in for the modem: it gives the call layer the 12 info octets of `VLC`/`TLC` and
  reassembles the embedded LC per slot with `dmr_emb_rx_push`, handing it on burst F. The call layer checks RS and
  checksum itself.
- `t3rec.h`, `t3sim.c` and `tools/dm32-t3-convert.py` read the new records (`VOICE` may carry `LCSS:8hex`); upstream's
  replay test already knew `VLC`/`TLC` (17 checks, 0 failures on the new site).

Results (`make test-simcore`, lab build; the default build is the same):

| Site | LC heard on air: headers / embedded / terminators | Calls started by late entry | Voice frames decoded |
|---|---|---|---|
| clean | 12 / 133 / 12 | 0 | 97 % |
| loss-crc | 16 / 194 / 18 | 2 (header lost) | 94 % |
| combined | 24 / 284 / 28 | 4 (header lost) | 93 % |
| late-entry (`nohdr=100`) | 0 / 200 / 19 | 19 of 19 | 90 % |

The first header of each call falls in the retune and is missed; the second is heard. In `late-entry` every call is
played from the embedded LC alone and ended by its terminator. A new check fails a site where calls were followed on
the payload channel but no LC was heard there.

## 7. Memory budget (static, linker map and stack check)

| | rx-only-lab (installed) | rx-only-sysmgr | Δ |
|---|---|---|---|
| FLASH | 435,768 B (48.36 %) | 442,532 B (49.11 %) | +6,764 B |
| RAM | 149,912 B (70.90 %) | 150,488 B (71.17 %) | +576 B |
| Modem SRAM | 6 KB of 12,128 B | the same | 0 |
| Stacks (free: start / host / input / radio) | 328 / 1,340 / 400 / 684 | the same | 0 |
| Free program flash below the slot | 465,352 B | 458,588 B (111 sectors) | |

## 8. What remains unverified

- Nothing ran on the radio: the upgrade, rollback, merge and the System Manager image are **NOT RUN** on hardware.
- External RF verification: **NOT RUN**; the upgrade approval requires it.
- PowerShell kit: never executed (no Windows here); static checks only.
- FM, DMR and AMBE+2 audio on the upgraded image: NOT RUN.
- Tier III, Capacity Max, Capacity Plus on air: **not verified**.
