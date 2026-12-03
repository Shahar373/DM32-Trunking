# Host simulation of the DMR Tier III mobile station engine (upstream core/dmr/trunk, unmodified) on synthetic sites.
# Nothing here touches a radio. research/11_SIMULATION_ARCHITECTURE.md.
#   make -C simulation              the ETSI vectors, the synthetic site through upstream's own replay test, the suite
#   make -C simulation soak         24 simulated hours with every impairment, under AddressSanitizer and UBSan
#   make -C simulation SEED=7 SECONDS=600
# Authorized off-air recordings (never committed) run the same way: RFOUNDRY_T3_RECORDINGS=<manifest> make replay
ROOT    := ..
UP      := $(ROOT)/upstream/RadioFoundry
CORE    := $(UP)/core
OUT     ?= $(ROOT)/build/sim
SEED    ?= 1
SECONDS ?= 180
CC      ?= cc
CFLAGS  := -std=gnu99 -Wall -Wextra -Werror -Wno-unused-parameter -O0 -g -I$(CORE) -I$(UP)/drivers '-D__attribute__(x)='
T3SRC   := $(CORE)/dmr/trunk/t3_pdu.c $(CORE)/dmr/trunk/t3_sys.c $(CORE)/dmr/trunk/t3_plan.c $(CORE)/dmr/call/dmr_lc.c \
           $(CORE)/dmr/fec/dmrCach.c $(CORE)/dmr/fec/dmrFec.c $(CORE)/dmr/fec/dmrSoftComb.c $(CORE)/fec/rx_seen.c
SITE    := $(OUT)/synthetic-$(SEED)
SAN     ?=

.PHONY: all site replay suite soak vectors clean
all: vectors replay suite

$(OUT)/t3gen: t3gen.c $(T3SRC) $(wildcard $(CORE)/dmr/trunk/*.h)
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -o $@ t3gen.c $(T3SRC) -lm

$(OUT)/t3sim: t3sim.c t3rec.h $(T3SRC) $(CORE)/dmr/trunk/t3_ms.c $(wildcard $(CORE)/dmr/trunk/*.h)
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(SAN) -o $@ t3sim.c $(T3SRC) $(CORE)/dmr/trunk/t3_ms.c -lm

$(OUT)/vectorcheck: vectors/vectorcheck.c $(T3SRC) $(wildcard $(CORE)/dmr/trunk/*.h)
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) $(SAN) -o $@ vectors/vectorcheck.c $(T3SRC) -lm

# Independent vectors from the ETSI field tables (vectors/etsi_vectors.py, no RadioFoundry code) against the engine.
# The committed vectors must be what the generator writes now, so a change to either shows in review
vectors: $(OUT)/vectorcheck
	python3 -I vectors/etsi_vectors.py > $(OUT)/etsi_vectors.txt
	cmp $(OUT)/etsi_vectors.txt vectors/etsi_vectors.txt
	$(OUT)/vectorcheck vectors/etsi_vectors.txt

site: $(OUT)/t3gen
	@mkdir -p $(SITE)
	$(OUT)/t3gen $(SITE) $(SEED) $(SECONDS)

# upstream's replay test, built in its own folder (its .gitignore covers the binary); our manifest unless one is given
replay: site
	$(MAKE) -C $(UP)/tests/host t3ReplayTest
	cd $(UP)/tests/host && RFOUNDRY_T3_RECORDINGS=$${RFOUNDRY_T3_RECORDINGS:-$(abspath $(SITE))/manifest.txt} ./t3ReplayTest

# The scenario suite: impairments and edge cases against the ground truth (simulation/scenarios.txt)
suite: $(OUT)/t3gen $(OUT)/t3sim
	./suite.sh $(OUT) $(OUT)/suite

# Stability: 24 simulated hours of a site with every impairment, the engine built with AddressSanitizer and UBSan
SOAK_SECONDS ?= 86400
soak: $(OUT)/t3gen
	$(MAKE) OUT=$(OUT)/asan SAN="-fsanitize=address,undefined -fno-sanitize-recover=undefined" $(OUT)/asan/t3sim
	@mkdir -p $(OUT)/soak
	$(OUT)/t3gen $(OUT)/soak 11 $(SOAK_SECONDS) loss=10 crc=20 private=20 emerg=10 absolute=10 foreign=50 gap=43200:12 reg=1 bcast=50 late=10 noclear=10 altmask=5
	$(OUT)/asan/t3sim $(OUT)/soak/manifest.txt --min-recall 0.98 --trace $(OUT)/soak/trace.jsonl

clean:
	rm -rf $(OUT)
