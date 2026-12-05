// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// DM32-Trunking Phase 10.13: the production HR_C7000 DMR driver (drivers/modem/hrc7000/hrc7000_dmr.c, overlay tree)
// on plain arrays standing in for the modem's registers and RAM (research/29l, the integrated receive harness).
// Its own translation unit, so the driver's and the radio-core harness's static names never meet.
//
// Injection boundary: what the chip leaves for the CPU after deframing one burst (RX_TYPE_INFO, the RX RAM octets,
// the system interrupt). The chip's demodulator, sync search, slot-type and BPTC decoding are NOT modeled: the octets
// and the flags are those an independent reference receiver (tools/dmr-rx-corpus.py) says the chip would report.
#ifndef DM32_HRC_FIX_H
#define DM32_HRC_FIX_H

#include <stdbool.h>
#include <stdint.h>
#include "hal_dmr_modem.h"

typedef struct {
	uint32_t rx_framed, rx_crc_err, rx_unusable, rx_csbk, rx_data, ev_full, ticks, restarts;
} fx_stats_t;

void fx_init(void);
void fx_set_time_us(uint32_t us);	// the driver's clock (ops->now_us): set by the harness, never advanced here
void fx_run(void);
void fx_halt(void);
void fx_configure(const dmr_config_t *cfg);
void fx_rx_restart(void);
void fx_tick(void);			// the timeslot interrupt
// One deframed burst: chip slot, data type, color code, TC bit of its CACH, the chip's CRC verdict, 12 octets.
// isr_count: how many times the system interrupt reports it (1 normal; 2 models a duplicate notification)
void fx_deframe(uint8_t chip_slot, uint8_t dt, uint8_t cc, uint8_t tc, bool chip_crc_ok, const uint8_t *octets,
		int isr_count);
bool fx_pop(dmr_event_t *ev, dmr_burst_t *burst);	// hrc7000_dmr_pop, as the glue's task loop calls it
bool fx_short_lc(dmr_event_t *ev);
void fx_stats(fx_stats_t *st);
int fx_lock_depth(void);		// the IRQ lock's depth now (0 outside the driver)

#endif
