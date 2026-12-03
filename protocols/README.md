# Protocol targets

One folder per target. Each README holds what is known **with its source**, what is open, and how it would be tested.
Phase 0 states the position only. Every claim below about a vendor system is to be confirmed in phase 1.4 against
the vendor's public documentation, and is marked *(to confirm)* until then.

| Target | Standard or proprietary | Upstream at `a8941a69` | Folder |
|---|---|---|---|
| DMR Tier II | ETSI TS 102 361-1/-2/-3 | implemented, checked on air on the DM-32UV | [dmr-tier2](dmr-tier2/README.md) |
| DMR Tier III | ETSI TS 102 361-4 | mobile station implemented (`core/dmr/trunk`), host-tested, SDR bench test in `tests/hil/test_t3_site.py`; listen-only build switch | [dmr-tier3](dmr-tier3/README.md) |
| Capacity Plus | Motorola proprietary *(to confirm)* | none | [capacity-plus](capacity-plus/README.md) |
| Linked Capacity Plus | Motorola proprietary *(to confirm)* | none | [linked-capacity-plus](linked-capacity-plus/README.md) |
| Capacity Max (Interoperability, Advantage) | Tier III-based, with vendor extensions *(to confirm)* | the standard Tier III part only | [capacity-max](capacity-max/README.md) |

## A constraint from upstream

Upstream's Tier III engine accepts only the standard feature set (FID 0) and the standard CRC and framing. "A CSBK
with another FID is counted and ignored", and a control channel with other framing "is never confirmed as a TSCC"
(upstream `docs/spec/dmr-trunking.md` 1). Any vendor system needs a new, separate engine or an extension. That is
phase 4 work, and it is not started.
