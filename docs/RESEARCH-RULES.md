# Research rules

These rules hold until the owner changes them in writing, in this file.

## 1. Phase 0: what is not done

- No change to `upstream/RadioFoundry`. It stays at its pin and clean, and `tools/check-upstream-pin.sh` enforces this.
- Nothing is written to the radio: no firmware, no codeplug, no bootloader action. The repository has no flash
  target.
- No device operation at all without the owner's explicit go-ahead for that step. This includes read-only ones:
  bootloader probe, ROM stub, CPS read, `SYSINFO`.
- No new protocol implementation.

## 2. Radio frequency

- Testing order: **host simulation**, then **recordings**, then an **authorised lab**.
- Lab work is **receive only** (RX Only). Transmitting needs a licence for the frequency or a shielded or conducted
  set-up (dummy load and attenuators), and it is a separate, later decision.
- Receive-only builds use upstream's switch `CONFIG_DMR_TRUNK_TX=n` (a listen-only trunking receiver). The access
  side, registration and call requests, stays compiled out.
- Monitor only systems you own, or have written permission to test. Observing a third party's commercial system can be
  illegal where you are, even receive-only, and its content is never published.

## 3. Clean room and sources

- Allowed inputs: public standards (ETSI TS 102 361-1/-2/-3/-4, the DMR Association interoperability documents), public
  vendor marketing and planning documents, our own lab observations, and permissively licensed code.
- Not allowed: Motorola, Hytera or other vendor firmware or CPS code, decompiled or disassembled vendor code, leaked
  documents, and documents under NDA. Keep to upstream's `docs/CLEANROOM.md`: GPL decoders (DSD-FME, SDRTrunk, OP25)
  may be *run* as tools, but their code is not copied and not read to write ours.
- Every protocol fact in `protocols/` carries its source: a document and section, or a capture id and date.

## 4. Data

- Captures, dumps, codeplugs, keys and vendor files stay out of Git (`.gitignore`, `tools/check-repo.sh`).
- Captures of real systems may hold radio IDs and traffic. Store them privately, and publish only synthetic or
  owner-system recordings.
