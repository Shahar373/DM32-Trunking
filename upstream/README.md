# Upstream: RadioFoundry

`upstream/RadioFoundry` is a Git submodule pinned to one exact commit. During the research phase it is **read-only**.
Nothing in this project edits it, and `tools/check-upstream-pin.sh` fails if it has local changes or sits at another
commit.

## Pin

| Item | Value |
|---|---|
| Repository | https://github.com/RadioFoundry/RadioFoundry |
| Branch followed | `main` (upstream's default) |
| Commit | `a8941a69a2bf0f6846bae4a0739b6e55ff9772f4` |
| Commit date | 2026-12-02 13:07:54 -0600 |
| Commit subject | `DM-32UV: power levels in watts, PA ramps (#1049)` |
| Release tag | none. Upstream has no tags in Git; `git describe` gives `a8941a69` |
| Commits in history | 1377 |
| Pinned on | 2026-12-03 |
| License | MIT (see [../THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)) |

`upstream/RadioFoundry.pin` holds the same hash as plain text, so scripts and CI can check it.

## Nested submodules (pinned by upstream)

| Path in upstream | Commit | Needed for |
|---|---|---|
| `third_party/FreeRTOS-Kernel` | `3a22924e0a9ddbbc8b0758881c33b3422a5cc20d` | every firmware image, the DM-32UV's included |
| `third_party/tinyusb` | `1a0e4020ecbf439b75b6b6fd7e8f4127c873d070` | STM32F4 radios (not linked into a DM-32UV image) |
| `third_party/stm32f4xx-hal-driver` | `b6f0ed3829f3829eb358a2e7417d80bba1a42db7` | STM32F4 radios only |
| `third_party/cmsis-device-f4` | `0fa0e489e053fa1ca7790bb40b4d76458f64c55d` | STM32F4 radios only |
| `third_party/cmsis-core` | `b7487de1303e2eb77c402432e368691e9dcfb5f0` | STM32F4 radios only |

The host tests need none of them. Only FreeRTOS is linked into a DM-32UV (HR_C7000) image, but upstream's Makefile
refuses any board build until **all five** are checked out (`Makefile:59`): `tools/bootstrap.sh --firmware` fetches them.

## Moving the pin

Only as a deliberate change, in a commit of its own:

```bash
git -C upstream/RadioFoundry fetch origin main
git -C upstream/RadioFoundry checkout <new-commit>
git rev-parse HEAD:upstream/RadioFoundry   # old pin, for the notes
git -C upstream/RadioFoundry rev-parse HEAD > upstream/RadioFoundry.pin
make check test
git add upstream/RadioFoundry upstream/RadioFoundry.pin upstream/README.md
```

Update the table above, record the reason in the commit message, and re-run the baseline in
[../research/notes/0001-upstream-baseline.md](../research/notes/0001-upstream-baseline.md).
