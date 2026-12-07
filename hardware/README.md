# Hardware

- [DEVICE_PROFILE.md](DEVICE_PROFILE.md): the project's radio, with verified and expected facts kept apart.
- [BACKUP_RESTORE_GUIDE.md](BACKUP_RESTORE_GUIDE.md): read-only identification, backups, calibration, verification and restore preparation on Windows (written, not run).
- [RF_REVISION_IDENTIFICATION.md](RF_REVISION_IDENTIFICATION.md): how to tell RF section A from B, and why the firmware version does not.
- `tools/verify-dm32-backup.py`: offline check of backup files; never opens a port.
- [install-kit/](install-kit/README.md): the Windows install kit for the lab RX-only image (writes the program flash;
  route A, stop rules, restore, approval file). Written, not run.
- [FIRST_HARDWARE_EXPERIMENT.md](FIRST_HARDWARE_EXPERIMENT.md): the staged first experiment, stage 0 without writing.
- [windows-kit/](windows-kit/README.md): the Windows lab kit (read-only scripts, Go/No-Go before any flash, the lab
  RX-only test guide with run-time measurements, the data-flash restore limit, the NRF-049 codec). Written, not run.
- [lab-kit/](lab-kit/README.md): the Tier III receive lab kit (Phase 10.7): synthetic signals, offline verification,
  read-only counter collection and comparison, the test matrix, the bench approval. Hebrew guide
  [LAB_GUIDE_HE.md](lab-kit/LAB_GUIDE_HE.md). Offline parts run; the bench needs approval.
- [capplus-kit/](capplus-kit/README.md): the Capacity Plus pilot install (research/30): manifest and offline
  preparation only, PROPOSED and PENDING VERIFICATION; no script writes a radio.
- Upstream's hardware reference: `upstream/RadioFoundry/docs/spec/hardware-dm32.md`, `modem-hrc7000.md`,
  `codec-dm32.md`, and the bring-up checklist `docs/testing/dm32-bringup.md`.

## Lab (phase 3, planned)

| Item | Purpose |
|---|---|
| K1 programming cable, FTDI FT232R | upstream measured the ROM and bootloader paths with one; some CH340 cables fail the ROM load |
| SDR receiver | capture and verify **no RF output** during receive-only tests |
| Dummy load and attenuators | for any later, separately approved transmit tests |
| Separate machine or VM for vendor tools | keep vendor CPS away from the project tree |
