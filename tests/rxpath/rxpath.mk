# SPDX-License-Identifier: MIT
# DM32-Trunking Phase 10.12: the receive-corpus replay test, built inside a patched overlay tree's tests/host with
# upstream's own source lists and flags (make -f Makefile -f rxpath.mk). tests/rxpath/run.sh drives it.
RPDIR ?= $(error RPDIR: this project's tests/rxpath)
RPSRC := $(filter-out radioCoreTest.c,$(RCORE)) $(CORE)/ui/ui_svc_t3m.c $(CORE)/radio/t3_profile.c $(RPDIR)/rxPathTest.c
RPDEP := $(RCORE) $(RPDIR)/rxPathTest.c $(CORE)/ui/ui_svc_t3m.c $(CORE)/radio/t3_profile.c $(wildcard $(CORE)/radio/*.h) \
         $(wildcard $(CORE)/dmr/call/*.h) $(wildcard $(CORE)/dmr/trunk/*.h) $(CORE)/dmr/dmrDataService.h $(CORE)/ui/ui_svc.h
RPFLAGS := $(CFLAGS) $(CORE_HAL) -I. -DDMR_RX_TRACE=0 -DCONFIG_DMR_IP_GATEWAY=0 -DCONFIG_SFR=1 -DCONFIG_APRS=0 \
           -DCONFIG_SATELLITE_TLE=1 -DCONFIG_T3_MGR=1

rxPathTest: $(RPDEP)
	$(CC) $(RPFLAGS) -o $@ $(RPSRC) -lm
rxPathTestT3Rx: $(RPDEP)
	$(CC) $(RPFLAGS) -DCONFIG_DMR_TRUNK_TX=0 -o $@ $(RPSRC) -lm
# Phase 10.13: the same corpus from the register boundary, through the production HR_C7000 driver (hrcFix.c)
RPINTEG := $(RPSRC) $(RPDIR)/hrcFix.c $(HRC7)/hrc7000_dmr.c $(HRC7)/hrc7000_cach.c $(HRC7)/hrc7000.c
rxPathTestInteg: $(RPDEP) $(RPDIR)/hrcFix.c $(RPDIR)/hrcFix.h $(HRC7)/hrc7000_dmr.c
	$(CC) $(RPFLAGS) -I$(ROOT)/hal -I$(RPDIR) -DRX_INTEG=1 -o $@ $(RPINTEG) -lm
rxPathTestIntegT3Rx: $(RPDEP) $(RPDIR)/hrcFix.c $(RPDIR)/hrcFix.h $(HRC7)/hrc7000_dmr.c
	$(CC) $(RPFLAGS) -I$(ROOT)/hal -I$(RPDIR) -DRX_INTEG=1 -DCONFIG_DMR_TRUNK_TX=0 -o $@ $(RPINTEG) -lm
rxpath-all: rxPathTest rxPathTestT3Rx rxPathTestInteg rxPathTestIntegT3Rx
.PHONY: rxpath-all
