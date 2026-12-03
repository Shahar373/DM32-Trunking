# DM32-Trunking: the Tier III receive path through the radio core on a synthetic site, built inside the RX-only
# overlay tree's tests/host with upstream's own source lists and flags (make -f Makefile -f simcore.mk).
# tests/simcore/run.sh drives it.
SCDIR ?= $(error SCDIR: this project's tests/simcore)
SIMDIR ?= $(error SIMDIR: this project's simulation)
SCSRC := $(filter-out radioCoreTest.c,$(RCAPRS)) $(SCDIR)/simCoreTest.c
SCDEP := $(RCAPRS) $(SCDIR)/simCoreTest.c $(SIMDIR)/t3rec.h $(wildcard $(CORE)/radio/*.h) $(wildcard $(CORE)/dmr/call/*.h) \
         $(wildcard $(CORE)/dmr/trunk/*.h) $(CORE)/dmr/dmrDataService.h $(CORE)/ui/ui_svc.h
SCFLAGS := $(CFLAGS) $(CORE_HAL) -I. -I$(SIMDIR) -DDMR_RX_TRACE=0 -DCONFIG_DMR_IP_GATEWAY=0 -DCONFIG_SFR=1

# the lab RX-only image's settings
simCoreLab: $(SCDEP)
	$(CC) $(SCFLAGS) -DRFOUNDRY_LAB_NO_RF=1 -DCONFIG_DMR_TRUNK_TX=0 -o $@ $(SCSRC) -lm
# the patch's switch off and Tier III transmit built in: upstream's default
simCoreDefault: $(SCDEP)
	$(CC) $(SCFLAGS) -DRFOUNDRY_LAB_NO_RF=0 -o $@ $(SCSRC) -lm
simcore-all: simCoreLab simCoreDefault
.PHONY: simcore-all
