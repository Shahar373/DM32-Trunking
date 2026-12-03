# Stable baseline: the working DM-32UV image set (2026-12-03)

The state the owner's radio runs and the project keeps as its working baseline (research/18 §6, §8). Any change to an
image, a manifest or the upstream pin is a **new** baseline: it needs its own build, offline checks, approval and
physical validation, and this file updated in the same commit. `tests/tools/test_baseline.py` fails if MANIFEST.txt,
CODEC_MANIFEST.txt or the upstream pin drift from the lines below. Nothing proprietary is here: hashes only.

```
upstream-pin: a8941a69a2bf0f6846bae4a0739b6e55ff9772f4
lab-image-sha256: d66e63a6e986a276be690c563fe36a6a960fb95d634a0bc7d090fa87fb3c868f
codec-image-sha256: 658c180f9d202866fa79b770952d4b52bcbe8c7f783f5b7d6589fb5dd43377b1
recovery-sha256: b6a585670305f7589f0b76627ec314a424c0bbe27f689bbfcfd5b3abad8e3701
codec-id: dm32-049
keep-below: 0x77000
```

| Image | What | Status on the radio |
|---|---|---|
| lab RX-only, `d66e63a6…` (MANIFEST.txt) | RadioFoundry at the pin + the RX-only patch (research/09); reproducible from source | installed 2026-12-03; runs |
| codec-merged, `658c180f…` (CODEC_MANIFEST.txt) | the lab image byte-identical + the owner's NRF-049 codec slot; made on the owner's PC, **never in Git** | **installed and running: the current baseline**; DMR audio VERIFIED (owner) |
| RX-only recovery, `b6a58567…` | the lab image + 0xFF to the end: erases the slot, keeps the application | the way back to the lab image without codec |
| stock | the owner's backup (`app_from_dump.bin`), never in Git | the way back to stock (`Restore-Dm32Stock.ps1`) |

Open on this baseline: external RF measurement of the codec image (both bands), endurance with the codec, Tier III on
an authorised system. RX-only by construction (`check-no-rf`, `test-rxonly`) is unchanged.
