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

`make fw-variants` builds full, minimal and rx-only-lab side by side (`fw-variants-repro`: twice, hashes compared).
None of these images is flashed by any target here.

`make upstream-fw-check` compiles the **unmodified** upstream `dm32` image, receive-only, as a toolchain check. There
is no flash target.
