# Hardware

- [DEVICE_PROFILE.md](DEVICE_PROFILE.md): the project's radio, with verified and expected facts kept apart.
- [BACKUP_RESTORE_GUIDE.md](BACKUP_RESTORE_GUIDE.md): read-only identification, backups, calibration, verification and restore preparation on Windows (written, not run).
- [RF_REVISION_IDENTIFICATION.md](RF_REVISION_IDENTIFICATION.md): how to tell RF section A from B, and why the firmware version does not.
- `tools/verify-dm32-backup.py`: offline check of backup files; never opens a port.
- [windows-kit/](windows-kit/README.md): the Windows lab kit (read-only scripts, Go/No-Go before any flash, the lab
  RX-only test guide with run-time measurements, the data-flash restore limit, the NRF-049 codec). Written, not run.
- Upstream's hardware reference: `upstream/RadioFoundry/docs/spec/hardware-dm32.md`, `modem-hrc7000.md`,
  `codec-dm32.md`, and the bring-up checklist `docs/testing/dm32-bringup.md`.

## Lab (phase 3, planned)

| Item | Purpose |
|---|---|
| K1 programming cable, FTDI FT232R | upstream measured the ROM and bootloader paths with one; some CH340 cables fail the ROM load |
| SDR receiver | capture and verify **no RF output** during receive-only tests |
| Dummy load and attenuators | for any later, separately approved transmit tests |
| Separate machine or VM for vendor tools | keep vendor CPS away from the project tree |
