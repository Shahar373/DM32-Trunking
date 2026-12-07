# Firmware

Our own firmware work, kept as an overlay on the pinned upstream. Upstream is never edited in place. Any file copied
from upstream keeps its SPDX and copyright lines (THIRD_PARTY_NOTICES.md 3). No new protocol code
(docs/RESEARCH-RULES.md).

| Path | What |
|---|---|
| `configs/dmr-minimal.cfg` | upstream `CONFIG_` switches for the DMR-minimal image (research/07) |
| `configs/rx-only-lab.cfg` | the lab image that cannot transmit: minimal + TX-side switches (research/09) |
| `configs/feature-sweep.txt` | one group per line, for `tools/fw-sweep.sh` |
| `patches/rx-only/` | `RFOUNDRY_LAB_NO_RF`: the patch queue `tools/overlay.sh rx-only` applies to a copy of the pinned tree |
| `patches/rx-only-sysmgr/` | the same no-RF patch, then the on-radio System Manager and the Phase 10 fixes (0002-0014; research/27-29) |
| `patches/rx-only-capplus/` | `BASE` names `rx-only-sysmgr`, applied first; then 0015, the Capacity Plus rest channel pilot, `CONFIG_CAPPLUS_REST` (research/30). A queue of its own, so the 0001-0014 images keep their hashes |
| `configs/rx-only-capplus.cfg` | profile B (`rx-only-diag.cfg`) plus `CONFIG_CAPPLUS_REST=y`; profile A plus the pilot is over the update window |

`make fw-variants` builds full, minimal and rx-only-lab side by side (`fw-variants-repro`: twice, hashes compared).
`make fw-capplus` builds profile B, and the Capacity Plus tree with profile B and the switch off and on (twice, hashes
compared, each image checked against the 111-sector window). None of these images is flashed by any target here.

`make upstream-fw-check` compiles the **unmodified** upstream `dm32` image, receive-only, as a toolchain check. There
is no flash target.
