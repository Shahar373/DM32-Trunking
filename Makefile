# DM32-Trunking: research phase. Every target here is host-side; none writes to a radio, and there is deliberately
# no flash target.
.DEFAULT_GOAL := help
UP := upstream/RadioFoundry
# A receive-only Tier III build: upstream's switch for a listen-only trunking receiver
RX_ONLY := CONFIG_DMR_TRUNK_TX=n

.PHONY: help bootstrap env check test test-all test-tier2 test-rxonly test-rxpath test-capplus test-simcore test-sysmgr test-tools install-package sysmgr-package sim sim-soak upstream-config upstream-fw-check upstream-fw-repro fw-variants fw-variants-repro fw-capplus fw-sweep toolchain docker-build docker-test docker-shell

help:
	@echo "make bootstrap         fetch the pinned RadioFoundry submodule"
	@echo "make env               list the tools this machine has"
	@echo "make check             pin check + repository hygiene"
	@echo "make test              upstream DMR Tier III host tests (seconds)"
	@echo "make test-all          upstream's whole host test suite (minutes)"
	@echo "make test-tier2        the DMR Tier II regression set, one test at a time (research/10)"
	@echo "make test-rxonly       the lab RX-only image's transmit-attempt tests, patched tree (research/09)"
	@echo "make test-rxpath       the Phase 10.12 receive corpus replayed through the radio core and Tier III engine (research/29k)"
	@echo "make test-capplus      the Capacity Plus rest channel pilot (receive only): research kit, overlay tests, production path, switch off (research/30)"
	@echo "make test-tools         unit tests of the offline tools: backup verifier, flash probe, cal decoder, install prep, stubtool front end, Tier III lab, watcher and records, codec check and install prep, PowerShell kit static checks, codec run-time and RF verdicts, baseline lock, offline System Manager, interop traceability, replay converter, on-radio System Manager records"
	@echo "make install-package    zip the reproducible lab RX-only image for the Windows install kit (after fw-variants-repro)"
	@echo "make sysmgr-package     zip the Phase 10 System Manager update image (SYSMGR_UPDATE_MANIFEST.txt), layout check (after fw-variants-repro)"
	@echo "make test-simcore      the Tier III receive path through the radio core end to end (camp, retune, voice, return), lab and default builds (research/12, 27)"
	@echo "make test-sysmgr       the on-radio System Manager overlay: its screens, records, the RX-only tests, upstream's suite (research/27)"
	@echo "make sim               ETSI vectors, upstream's replay test and the scenario suite (research/11, 12)"
	@echo "make sim-soak          24 simulated hours with every impairment, under ASan and UBSan (research/12)"
	@echo "make upstream-config   the DM-32UV feature switches of a receive-only trunking build"
	@echo "make toolchain         fetch upstream's pinned csky-elf GCC 14.2.0 (prints the dir to add to PATH)"
	@echo "make upstream-fw-check build the unmodified DM-32UV image, default and receive-only, with reports (never flashed)"
	@echo "make upstream-fw-repro the same, plus a rebuild from a fresh clone and a SHA-256 comparison"
	@echo "make fw-variants       full, DMR-minimal, lab RX-only and lab RX-only + System Manager images (research/07, 27); -repro: twice"
	@echo "make fw-capplus        profile B, and profile B + the Capacity Plus pilot with its switch off and on (research/30); never flashed"
	@echo "make fw-sweep          one image per removed feature, for the size table (research/07)"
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
test-tier2:
	tools/tier2-regression.sh
test-rxonly:
	tests/rxonly/run.sh
test-rxpath:
	tests/rxpath/run.sh
test-capplus:
	tests/capplus/run.sh
test-simcore:
	tests/simcore/run.sh
test-sysmgr:
	tests/sysmgr/run.sh
test-tools:
	python3 -m unittest discover -s tests/tools -v
sim:
	$(MAKE) -C simulation
sim-soak:
	$(MAKE) -C simulation soak
upstream-config:
	@$(MAKE) --no-print-directory -C $(UP) BOARD=dm32 $(RX_ONLY) print-config | grep -E '^(DMR|DMR_TRUNK[A-Z_]*)='

# Needs tools/bootstrap.sh --firmware and csky-elf-gcc on PATH (tools/fetch-csky-toolchain.sh). Builds the unmodified
# upstream dm32 image, default and receive-only, into build/fw-baseline with sizes, map, stack check and SHA-256.
# A compile check only: never flashed.
upstream-fw-check:
	tools/fw-baseline.sh
upstream-fw-repro:
	tools/fw-baseline.sh --repro
fw-variants:
	tools/fw-variants.sh
fw-variants-repro:
	tools/fw-variants.sh --repro
fw-capplus:
	tools/fw-variants.sh --out build/fw-capplus --repro rx-only-diag rx-only-capplus-off rx-only-capplus
install-package:
	tools/make-install-package.sh
sysmgr-package:
	tools/make-sysmgr-package.sh --update
fw-sweep:
	tools/fw-sweep.sh
toolchain:
	@tools/fetch-csky-toolchain.sh

docker-build:
	docker compose -f docker/compose.yaml build
docker-test:
	docker compose -f docker/compose.yaml run --rm dev make check test
docker-shell:
	docker compose -f docker/compose.yaml run --rm dev bash
