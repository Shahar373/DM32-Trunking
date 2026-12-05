// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// See hrcFix.h. The register array and RAM mirror tests/host/hrc7000DmrTest.c's fixture (the same layout, written
// again here); the driver code is the production file, unchanged.
#include <string.h>
#include "modem/hrc7000/hrc7000_dmr.h"
#include "hrcFix.h"

static uint32_t regs[0x600 / 4];
static uint8_t buf[0xA00];
static hrc7000_t dev;
static hrc7000_dmr_t eng;
static uint32_t now_us;
static int lock_depth;

#define REG(off)	regs[(off) / 4]

static void op_rf(void *ctx, bool tx) { (void)ctx; (void)tx; }
static void op_pa_arm(void *ctx) { (void)ctx; }
static uint32_t op_now(void *ctx) { (void)ctx; return now_us; }
static void op_lock(void *ctx) { (void)ctx; lock_depth++; }
static void op_unlock(void *ctx) { (void)ctx; lock_depth--; }
// The chip clears SYS_INTERP_LIST when the CPU writes the bits back; an array can't, so the event hook does it
static void op_notify(void *ctx) { (void)ctx; REG(C7_SYS_INTERP_LIST) = 0; }

static const hrc7000_dmr_ops_t ops = {
	.rf = op_rf, .pa_arm = op_pa_arm, .now_us = op_now, .lock = op_lock, .unlock = op_unlock, .notify = op_notify,
};

void fx_init(void)
{
	memset(regs, 0, sizeof regs);
	memset(buf, 0, sizeof buf);
	now_us = 0;
	lock_depth = 0;
	hrc7000_attach(&dev, regs, buf);
	hrc7000_dmr_init(&eng, &dev, &ops);
}

void fx_set_time_us(uint32_t us) { now_us = us; }
void fx_run(void) { hrc7000_dmr_run(&eng); }
void fx_halt(void) { hrc7000_dmr_halt(&eng); }
void fx_rx_restart(void) { hrc7000_dmr_rx_restart(&eng); }
void fx_tick(void) { hrc7000_dmr_isr_timeslot(&eng, false); }
bool fx_pop(dmr_event_t *ev, dmr_burst_t *burst) { return hrc7000_dmr_pop(&eng, ev, burst); }
bool fx_short_lc(dmr_event_t *ev) { return hrc7000_dmr_short_lc(&eng, ev); }
int fx_lock_depth(void) { return lock_depth; }

void fx_configure(const dmr_config_t *cfg)
{
	hrc7000_dmr_configure(&eng, cfg);
	hrc7000_dmr_set_cc_filter(&eng, (int8_t)cfg->cc);
}

void fx_deframe(uint8_t chip_slot, uint8_t dt, uint8_t cc, uint8_t tc, bool chip_crc_ok, const uint8_t *octets,
		int isr_count)
{
	memcpy(&buf[C7_RX_RAM], octets, 12);
	// RX_TYPE_INFO (modem-hrc7000.md 5.2): data type b11:8, CC b7:4, sync family BS (1) b3:2, data sync (2) b1:0, chip
	// slot b19, TC b22; b26 the CRC-16 error
	uint32_t rti = (uint32_t)dt << 8 | (uint32_t)(cc & 0xF) << 4 | 1u << 2 | 2u | (uint32_t)(chip_slot & 1) << 19 |
		       (uint32_t)(tc & 1) << 22 | (chip_crc_ok ? 0u : 1u << 26);
	REG(C7_RX_TYPE_INFO) = rti;
	for (int i = 0; i < isr_count; i++) {
		REG(C7_SYS_INTERP_LIST) = 1u << 3;
		hrc7000_dmr_isr_sys(&eng);
	}
	REG(C7_SYS_INTERP_LIST) = 0;
}

void fx_stats(fx_stats_t *st)
{
	memset(st, 0, sizeof *st);
	st->rx_crc_err = eng.st.rx_crc_err;
	st->rx_unusable = eng.st.rx_unusable;
	st->rx_csbk = eng.st.rx_csbk;
	st->rx_data = eng.st.rx_data;
	st->ev_full = eng.st.ev_overflow;
	st->ticks = eng.st.ticks;
	st->restarts = eng.st.rx_restarts;
	st->rx_framed = eng.st.sys_ints;
}
