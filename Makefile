# DM32-Trunking: research phase. Every target here is host-side; none writes to a radio, and there is deliberately
# no flash target.
.DEFAULT_GOAL := help
UP := upstream/RadioFoundry
# A receive-only Tier III build: upstream's switch for a listen-only trunking receiver
RX_ONLY := CONFIG_DMR_TRUNK_TX=n

.PHONY: help bootstrap env check test test-all upstream-config upstream-fw-check upstream-fw-repro toolchain docker-build docker-test docker-shell

help:
	@echo "make bootstrap         fetch the pinned RadioFoundry submodule"
	@echo "make env               list the tools this machine has"
	@echo "make check             pin check + repository hygiene"
	@echo "make test              upstream DMR Tier III host tests (seconds)"
	@echo "make test-all          upstream's whole host test suite (minutes)"
	@echo "make upstream-config   the DM-32UV feature switches of a receive-only trunking build"
	@echo "make toolchain         fetch upstream's pinned csky-elf GCC 14.2.0 (prints the dir to add to PATH)"
	@echo "make upstream-fw-check build the unmodified DM-32UV image, default and receive-only, with reports (never flashed)"
	@echo "make upstream-fw-repro the same, plus a rebuild from a fresh clone and a SHA-256 comparison"
	@echo "make docker-build | docker-test | docker-shell   the same, in the project's container"

bootstrap:
	tools/bootstrap.sh
env:
	tools/check-env.sh
check:
	tools/check-upstream-pin.sh
	tools/check-repo.sh
test:
	tools/upstream-host-tests.sh t3
test-all:
	tools/upstream-host-tests.sh all
upstream-config:
	@$(MAKE) --no-print-directory -C $(UP) BOARD=dm32 $(RX_ONLY) print-config | grep -E '^(DMR|DMR_TRUNK[A-Z_]*)='

# Needs tools/bootstrap.sh --firmware and csky-elf-gcc on PATH (tools/fetch-csky-toolchain.sh). Builds the unmodified
# upstream dm32 image, default and receive-only, into build/fw-baseline with sizes, map, stack check and SHA-256.
# A compile check only: never flashed.
upstream-fw-check:
	tools/fw-baseline.sh
upstream-fw-repro:
	tools/fw-baseline.sh --repro
toolchain:
	@tools/fetch-csky-toolchain.sh

docker-build:
	docker compose -f docker/compose.yaml build
docker-test:
	docker compose -f docker/compose.yaml run --rm dev make check test
docker-shell:
	docker compose -f docker/compose.yaml run --rm dev bash
