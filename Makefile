# DM32-Trunking: research phase. Every target here is host-side; none writes to a radio, and there is deliberately
# no flash target.
.DEFAULT_GOAL := help
UP := upstream/RadioFoundry
# The container that holds the pinned csky-elf GCC, named by upstream (platform/hrc7000/platform.toml)
CSKY_RUN := $(UP)/tools/docker/csky-toolchain/run.sh
# A receive-only Tier III build: upstream's switch for a listen-only trunking receiver
RX_ONLY := CONFIG_DMR_TRUNK_TX=n

.PHONY: help bootstrap env check test test-all upstream-config upstream-fw-check docker-build docker-test docker-shell

help:
	@echo "make bootstrap         fetch the pinned RadioFoundry submodule"
	@echo "make env               list the tools this machine has"
	@echo "make check             pin check + repository hygiene"
	@echo "make test              upstream DMR Tier III host tests (seconds)"
	@echo "make test-all          upstream's whole host test suite (minutes)"
	@echo "make upstream-config   the DM-32UV feature switches of a receive-only trunking build"
	@echo "make upstream-fw-check compile the unmodified DM-32UV image, receive-only (build check; never flashed)"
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

# Needs tools/bootstrap.sh --firmware. Uses csky-elf-gcc from PATH when there is one, else upstream's Docker image.
# The output lands in upstream/RadioFoundry/build/dm32 (ignored by upstream) and is a compile check only.
upstream-fw-check:
	tools/check-upstream-pin.sh
	@if command -v csky-elf-gcc > /dev/null 2>&1; then \
		$(MAKE) -C $(UP) BOARD=dm32 $(RX_ONLY); \
	else \
		$(CSKY_RUN) make BOARD=dm32 $(RX_ONLY); \
	fi

docker-build:
	docker compose -f docker/compose.yaml build
docker-test:
	docker compose -f docker/compose.yaml run --rm dev make check test
docker-shell:
	docker compose -f docker/compose.yaml run --rm dev bash
