# Firmware

Our own firmware work. **Empty in phase 0**: no changes to upstream and no new protocol code (docs/RESEARCH-RULES.md).

When work starts, it lives here as an overlay on the pinned upstream: new modules and board or feature configuration.
Upstream is never edited in place. Any file copied from upstream keeps its SPDX and copyright lines
(THIRD_PARTY_NOTICES.md 3).

`make upstream-fw-check` compiles the **unmodified** upstream `dm32` image, receive-only, as a toolchain check. There
is no flash target.
