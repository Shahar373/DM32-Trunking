# Independent ETSI test vectors

| File | What |
|---|---|
| `ETSI_LAYOUTS.md` | clean-room extraction of the PDU bit layouts from the ETSI text (TS 102 361-4 V1.12.1, TS 102 361-1 V2.7.1); no implementation code consulted |
| `etsi_vectors.py` | builds vectors from those tables only: bit writer, CRC-CCITT and CRC-8 by polynomial division (B.3.8, B.3.7), cross-checked with Python's `binascii.crc_hqx`. Imports nothing from RadioFoundry. Deterministic |
| `etsi_vectors.txt` | its output, committed; `make sim` checks it is byte-identical to a fresh run |
| `vectorcheck.c` | parses and re-encodes each vector with the unmodified engine (`t3_pdu`, `t3_sys`, `dmrShortLcCrc8`) and reports every disagreement |

Line format: `kind hex key=value ...`.

| Kind | Hex | Keys |
|---|---|---|
| `csbk` | 12 octets (with CRC) | `op`, `crcmask`, optional `lb`; C_ALOHA: `tsccas sitesync version offset active mask svc nrand reg backoff syscode ms`; grants: `lpcn slot bit29 emerg bit31 dst src` (ETSI bit values: `slot` 0 = TS1); C_BCAST: `type p1 reg backoff syscode p2`; P_CLEAR: `lpcn gi dst src`; C_MOVE: `mask reg backoff pcn ms` |
| `cgap` | 12 octets, unmasked CRC | `op cc chan txmhz txkhz rxmhz rxkhz` (kHz fields in 125 Hz steps) |
| `slc` | 28 bits | `crc8 slco model netsite reg csc` |
| `syscode` | 16 bits | `model net site par` |
| `bad` | 12 octets | `crcmask flipped`: must fail the CRC check |
| `badslc` | 28 bits | `crc8`: wrong, must not match |

```sh
make -C simulation vectors
```

Results and what is not covered: [research/12](../../research/12_TIER3_VALIDATION.md) section 2.
