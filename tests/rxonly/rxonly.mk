# DM32-Trunking: the RX-only host tests, built inside a patched overlay tree's tests/host with upstream's own source
# lists and flags (read with its Makefile: make -f Makefile -f rxonly.mk). tests/rxonly/run.sh drives it.
RXDIR ?= $(error RXDIR: this project's tests/rxonly)
RXSRC := $(filter-out radioCoreTest.c,$(RCAPRS)) $(RXDIR)/rxOnlyTest.c
RXDEP := $(RCAPRS) $(RXDIR)/rxOnlyTest.c $(wildcard $(CORE)/radio/*.h) $(wildcard $(CORE)/dmr/call/*.h) \
         $(CORE)/dmr/dmrDataService.h $(CORE)/ui/ui_svc.h $(wildcard $(CORE)/aprs/*.h)
RXFLAGS := $(CFLAGS) $(CORE_HAL) -I. -DDMR_RX_TRACE=0 -DCONFIG_DMR_IP_GATEWAY=0 -DCONFIG_SFR=1

rxOnlyLab: $(RXDEP)
	$(CC) $(RXFLAGS) -DRFOUNDRY_LAB_NO_RF=1 -o $@ $(RXSRC) -lm
rxOnlyControl: $(RXDEP)
	$(CC) $(RXFLAGS) -DRFOUNDRY_LAB_NO_RF=0 -o $@ $(RXSRC) -lm
rxOnlyLabT3Rx: $(RXDEP)
	$(CC) $(RXFLAGS) -DRFOUNDRY_LAB_NO_RF=1 -DCONFIG_DMR_TRUNK_TX=0 -o $@ $(RXSRC) -lm
rxOnlyControlT3Rx: $(RXDEP)
	$(CC) $(RXFLAGS) -DRFOUNDRY_LAB_NO_RF=0 -DCONFIG_DMR_TRUNK_TX=0 -o $@ $(RXSRC) -lm
rxonly-all: rxOnlyLab rxOnlyControl rxOnlyLabT3Rx rxOnlyControlT3Rx
.PHONY: rxonly-all
