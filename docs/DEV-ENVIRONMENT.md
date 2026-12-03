# Development environment

Everything builds and runs in Linux. On Windows that means **WSL2** (recommended) or **Docker Desktop**. Native
Windows builds are not supported: upstream's tools are POSIX shell, make and Python, and the firmware compiler
(csky-elf GCC 14.2.0) has no maintained Windows build.

| Need | Linux / WSL2 | Container |
|---|---|---|
| Host tests, simulation (`make test`) | `build-essential zlib1g-dev python3 git` | `docker/Dockerfile` |
| DM-32UV firmware compile check | upstream's image `ghcr.io/radiofoundry/rfoundry-csky-gcc14:20261011b` via Docker, or build the toolchain with `upstream/RadioFoundry/tools/build-csky-toolchain.sh` (about 45 min) | same image |
| Editor | VS Code + WSL extension, or Dev Containers | `.devcontainer/devcontainer.json` |

## 1. Windows with WSL2 (recommended)

In PowerShell as administrator, once:

```powershell
wsl --install -d Ubuntu-24.04
```

In the Ubuntu shell:

```bash
sudo apt update && sudo apt install -y build-essential zlib1g-dev python3 python3-venv git make
```

```bash
git config --global core.autocrlf false
```

Clone **inside the WSL file system** (`~/src`), not under `/mnt/c`. On `/mnt/c` builds run several times slower, and
Linux file modes and symlinks don't survive.

```bash
mkdir -p ~/src && cd ~/src && git clone --recurse-submodules -b claude/wizardly-meitner-1e2y20 https://github.com/Shahar373/DM32-Trunking.git
```

```bash
cd ~/src/DM32-Trunking && make env check test
```

Open it from Windows with `code .` (VS Code's WSL extension), or browse it at `\\wsl$\Ubuntu-24.04\home\<user>\src`.

## 2. Windows with Docker Desktop

Enable the WSL2 back end in Docker Desktop. Clone with Git for Windows using the settings below, so line endings and
long paths are right:

```powershell
git config --global core.autocrlf false
```

```powershell
git config --global core.longpaths true
```

```powershell
git clone -b claude/wizardly-meitner-1e2y20 https://github.com/Shahar373/DM32-Trunking.git
```

Then, in the clone, fetch the submodule and run the tests in the container:

```powershell
docker compose -f docker/compose.yaml run --rm dev tools/bootstrap.sh
```

```powershell
docker compose -f docker/compose.yaml run --rm dev make check test
```

Why `tools/bootstrap.sh` and not `--recurse-submodules`: upstream RadioFoundry has no `.gitattributes`. With Git for
Windows' default `core.autocrlf=true`, its 2,011 text files would be checked out with CRLF. Its shell scripts then fail
in Linux, and the submodule looks modified. `tools/bootstrap.sh` checks the submodule out with LF and sets
`core.autocrlf=false` inside it. It also repairs a submodule that was already checked out with CRLF.
`tools/check-upstream-pin.sh` fails on any CRLF file in upstream. Our own files are safe either way, because
`.gitattributes` forces LF.

## 3. Firmware compile check (no flashing)

```bash
tools/bootstrap.sh --firmware
```

```bash
make upstream-fw-check
```

This uses `csky-elf-gcc` from `PATH` if there is one, otherwise upstream's container
(`upstream/RadioFoundry/tools/docker/csky-toolchain/run.sh`, which needs Docker). It builds the **unmodified** upstream
`dm32` image with `CONFIG_DMR_TRUNK_TX=n` into `upstream/RadioFoundry/build/dm32/`. Upstream's `.gitignore` covers that
directory, so the pin check stays clean. Without a codec file the image is FM and DMR signalling only, with no voice,
and it is a compile check: **it is not flashed**.

`make upstream-config` prints the trunking switches of that configuration without compiling.

## 4. Cloning checks (Windows safety)

`tools/check-repo.sh` (run by `make check` and CI) rejects file names Windows can't check out, names that differ only
in case, paths over 180 characters, and tracked binaries. The pinned upstream tree was checked on 2026-12-03: 3,104
files, no symlinks, no reserved characters, no case clashes, longest path 77 characters.

Tested on 2026-12-03 against GitHub: a fresh `git clone --recurse-submodules` of the branch passes `make check test`.
A clone with `core.autocrlf=true` (Git for Windows' default) produced CRLF in upstream, and the pin check caught it.
`tools/bootstrap.sh` restored LF and the check passed. Not tested: an actual Windows machine, WSL2 and Docker Desktop.

## 5. CI

`.github/workflows/ci.yml` runs `make check test` on every push and pull request, in Ubuntu with the submodule checked
out. The firmware compile job runs only by hand (`workflow_dispatch`), in upstream's csky container.
