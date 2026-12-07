// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// Appended to a temporary copy of tests/rxpath/rxPathTest.c by verify_driver_path.py.
#include "capplus_rest.h"

static unsigned capplus_seen;
static unsigned capplus_accepted;
static unsigned capplus_slots;
static uint8_t capplus_last;
static unsigned capplus_software_bad;
static unsigned capplus_chip_bad;
static unsigned capplus_tail;
static uint32_t capplus_next_ms;

static bool capplus_probe_tap(const dmr_burst_t *b, uint32_t now_ms, void *ctx)
{
	(void)now_ms;
	(void)ctx;
	capplus_seen++;
	if (b->kind != DMR_BURST_CSBK || b->sync != DMR_SYNC_BS || b->cc != 2 || b->ts < 0 || b->ts > 2) {
		return false;
	}
	if (!b->crc_ok) {
		capplus_chip_bad++;
		return false;
	}
	capplus_rest_t status;
	capplus_rest_result_t result = capplus_rest_decode(b->payload, b->len, &status);
	if (result == CAPPLUS_REST_OK) {
		capplus_accepted++;
		capplus_slots |= 1u << (unsigned)b->ts;
		capplus_last = status.lsn;
	} else if (result == CAPPLUS_REST_BAD_CRC) {
		capplus_software_bad++;
	} else if (result == CAPPLUS_REST_CONTINUATION) {
		capplus_tail++;
	}
	return false;
}

static void capplus_inject(uint8_t slot, uint8_t cc, bool chip_crc, uint8_t header, bool invalid_crc)
{
	uint8_t pdu[12] = { 0xBE, 0x10, header };
	dmr_crc16_append(pdu, 0xA5A5);
	pdu[11] ^= invalid_crc ? 1u : 0u;
	advance(capplus_next_ms - now);
	capplus_next_ms += 30;
	fx_set_time_us(now * 1000u);
	fx_deframe((uint8_t)(slot - 1u), DMR_BURST_CSBK, cc, (uint8_t)(slot - 1u), chip_crc, pdu, 1);
	dmr_task();
	dmr_call_poll(now); // Drain the call queue at the existing radio-task boundary.
}

int main(void)
{
	dmr_start(false);
	sim.repeater = true;
	fx_init();
	sim.stalled = true;
	integ_lifecycle();
	advance(120);
	CHECK(sim.started && sim.cc_filter == 2 && sm.view.dmr.ts == 1);
	CHECK(!sm.t3_on);
	dmr_call_set_rx_tap(capplus_probe_tap, NULL);
	int tx0 = hw.tx_calls;
	unsigned starts0 = sim.tx_begins, air0 = sim.air_count;

	capplus_next_ms = ((now / 30) + 1) * 30 + 20;
	capplus_inject(1, 2, true, 0xC3, false);
	CHECK(capplus_accepted == 1 && capplus_last == 3 && capplus_slots == 1); // Slot not locked yet.

	// Adjacent bursts with alternating BS TC establish the HR_C7000 slot timing.
	for (unsigned i = 0; i < 16; i++) {
		uint8_t s = (uint8_t)(2u - i % 2u);
		capplus_inject(s, 2, true, 0x42, false);
	}
	capplus_tail = 0;

	capplus_inject(2, 2, true, 0xC1, false);
	CHECK(capplus_accepted == 2 && capplus_last == 1);
	capplus_inject(1, 2, true, 0xC4, false);
	CHECK(capplus_accepted == 3 && capplus_last == 4 && capplus_slots == 7);
	capplus_inject(1, 3, true, 0xC2, false);
	capplus_inject(1, 2, true, 0xC2, true);
	capplus_inject(1, 2, false, 0xC2, false);
	capplus_inject(2, 2, true, 0x42, false);
	CHECK(capplus_accepted == 3 && capplus_last == 4);
	CHECK(capplus_software_bad == 1 && capplus_chip_bad == 1 && capplus_tail == 1);
	CHECK(hw.tx_calls == tx0 && sim.tx_begins == starts0 && sim.air_count == air0);
	dmr_call_set_rx_tap(NULL, NULL);
	capplus_inject(1, 2, true, 0xC2, false);
	CHECK(capplus_accepted == 3 && capplus_last == 4);
	printf("seen=%u accepted=%u accepted_slot_mask=0x%X sw_crc_bad=%u chip_bad=%u continuation=%u, tx=%u, failures=%d\n",
	       capplus_seen, capplus_accepted, capplus_slots, capplus_software_bad, capplus_chip_bad, capplus_tail,
	       sim.air_count - air0, failures);
	return failures != 0;
}
