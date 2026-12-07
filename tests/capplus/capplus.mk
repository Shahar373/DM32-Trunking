# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The DM32-Trunking Authors
# DM32-Trunking: the Capacity Plus pilot's integrated tests, built inside the patched overlay tree's tests/host with
# upstream's own source lists and flags (make -f Makefile -f ../rxpath/rxpath.mk -f ../rxonly/rxonly.mk -f capplus.mk). tests/capplus/run.sh
# drives it. Every build here has the pilot on and the no-RF guard on.
CPDIR ?= $(error CPDIR: this project's tests/capplus)
CPSRC := $(CORE)/dmr/capplus/capplus_rest.c $(CORE)/dmr/capplus/capplus_obs.c $(CORE)/debuglink/debuglink_view_capplus.c
CPDEP := $(RPDEP) $(CPSRC) $(wildcard $(CORE)/dmr/capplus/*.h) $(CPDIR)/capplusRxTest.c $(RPDIR)/rxPathTest.c
CPFLAGS := $(RPFLAGS) -I$(RPDIR) -DCONFIG_CAPPLUS_REST=1 -DRFOUNDRY_LAB_NO_RF=1
# capplusRxTest.c includes rxPathTest.c in place of it
CPRP := $(filter-out $(RPDIR)/rxPathTest.c,$(RPSRC)) $(CPDIR)/capplusRxTest.c $(CPSRC)

capplusRxTest: $(CPDEP)
	$(CC) $(CPFLAGS) -o $@ $(CPRP) -lm
capplusRxTestT3Rx: $(CPDEP)
	$(CC) $(CPFLAGS) -DCONFIG_DMR_TRUNK_TX=0 -o $@ $(CPRP) -lm
capplusRxTestInteg: $(CPDEP) $(RPDIR)/hrcFix.c $(RPDIR)/hrcFix.h $(HRC7)/hrc7000_dmr.c
	$(CC) $(CPFLAGS) -I$(ROOT)/hal -DRX_INTEG=1 -o $@ $(CPRP) $(RPDIR)/hrcFix.c $(HRC7)/hrc7000_dmr.c \
		$(HRC7)/hrc7000_cach.c $(HRC7)/hrc7000.c -lm
capplusRxTestIntegT3Rx: $(CPDEP) $(RPDIR)/hrcFix.c $(RPDIR)/hrcFix.h $(HRC7)/hrc7000_dmr.c
	$(CC) $(CPFLAGS) -I$(ROOT)/hal -DRX_INTEG=1 -DCONFIG_DMR_TRUNK_TX=0 -o $@ $(CPRP) $(RPDIR)/hrcFix.c \
		$(HRC7)/hrc7000_dmr.c $(HRC7)/hrc7000_cach.c $(HRC7)/hrc7000.c -lm
# The register boundary under ASan and UBSan
capplusRxTestIntegSan: $(CPDEP) $(RPDIR)/hrcFix.c $(RPDIR)/hrcFix.h $(HRC7)/hrc7000_dmr.c
	$(CC) $(CPFLAGS) -fsanitize=address,undefined -fno-sanitize-recover=all -I$(ROOT)/hal -DRX_INTEG=1 \
		-DCONFIG_DMR_TRUNK_TX=0 -o $@ $(CPRP) $(RPDIR)/hrcFix.c $(HRC7)/hrc7000_dmr.c $(HRC7)/hrc7000_cach.c \
		$(HRC7)/hrc7000.c -lm
# The RX-only transmit-attempt tests with the pilot built in (its observer off: every keying path as in rxOnlyLab)
CPRXSRC := $(filter-out radioCoreTest.c,$(RCAPRS)) $(RXDIR)/rxOnlyTest.c $(CPSRC)
rxOnlyLabCapplus: $(RCAPRS) $(RXDIR)/rxOnlyTest.c $(CPSRC) $(wildcard $(CORE)/radio/*.h)
	$(CC) $(CFLAGS) $(CORE_HAL) -I. -DDMR_RX_TRACE=0 -DCONFIG_DMR_IP_GATEWAY=0 -DCONFIG_SFR=1 -DRFOUNDRY_LAB_NO_RF=1 \
		-DCONFIG_CAPPLUS_REST=1 -DCONFIG_DMR_TRUNK_TX=0 -o $@ $(CPRXSRC) -lm
capplus-all: capplusRxTest capplusRxTestT3Rx capplusRxTestInteg capplusRxTestIntegT3Rx capplusRxTestIntegSan rxOnlyLabCapplus
.PHONY: capplus-all
