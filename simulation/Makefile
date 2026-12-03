# Host simulation of the DMR Tier III mobile station engine (upstream core/dmr/trunk, unmodified) on synthetic sites.
# Nothing here touches a radio. research/11_SIMULATION_ARCHITECTURE.md.
#   make -C simulation              generate the synthetic site and replay it through upstream's own replay test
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

.PHONY: all site replay clean
all: replay

$(OUT)/t3gen: t3gen.c $(T3SRC) $(wildcard $(CORE)/dmr/trunk/*.h)
	@mkdir -p $(OUT)
	$(CC) $(CFLAGS) -o $@ t3gen.c $(T3SRC) -lm

site: $(OUT)/t3gen
	@mkdir -p $(SITE)
	$(OUT)/t3gen $(SITE) $(SEED) $(SECONDS)

# upstream's replay test, built in its own folder (its .gitignore covers the binary); our manifest unless one is given
replay: site
	$(MAKE) -C $(UP)/tests/host t3ReplayTest
	cd $(UP)/tests/host && RFOUNDRY_T3_RECORDINGS=$${RFOUNDRY_T3_RECORDINGS:-$(abspath $(SITE))/manifest.txt} ./t3ReplayTest

clean:
	rm -rf $(OUT)
