// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// The Capacity Plus rest channel pilot through the production receive path (docs: the overlay's
// docs/spec/capplus-rest.md, research/30). The observer is asked for the way the lab asks for it, RADIO op 44 through the
// debug link's handler, and read the way the lab reads it, the capplus view section. Between them: the radio core
// (radio_sm.c: rx_tap_sync, the context, the request), the DMR call stack's queue and RX tap, and, built with
// RX_INTEG=1, the production HR_C7000 driver deframing mocked RX_TYPE_INFO and RX RAM (tests/rxpath/hrcFix.c).
//
// It reuses tests/rxpath/rxPathTest.c (upstream's radio-core harness, the integrated driver fixture) unchanged but for
// its main. Built four ways (capplus.mk): the dmr_burst_t boundary and the register boundary, each with Tier III TX on
// (upstream's host default) and off (the RX-only images). Always CONFIG_CAPPLUS_REST=1 and RFOUNDRY_LAB_NO_RF=1.
//
// Covered: an unknown slot, TS1 and TS2 accepted; every rejection leaves the observation as it was (LSN, carrier,
// slot, time); separate chip and software CRC counts; the stack still handles every burst; a retune and a profile
// change clear the observation; a burst queued before either is not counted in the new context; Tier III entry and
// exit with the observer on and off leave the expected tap owner; ending the observer leaves Tier III's tap alone;
// nothing is transmitted, keyed or queued to send.
#define RXPATH_NO_MAIN 1
#include "rxPathTest.c"
#include "dmr/capplus/capplus_obs.h"
#include "debuglink/dl_frame.h"

#if !CONFIG_CAPPLUS_REST || !RFOUNDRY_LAB_NO_RF
#error "build with -DCONFIG_CAPPLUS_REST=1 -DRFOUNDRY_LAB_NO_RF=1 (capplus.mk)"
#endif

#define CP_CH2_HZ	439012500u	// a second DMR channel for the retune (channel 3 of the test codeplug)

static uint32_t cp_next_ms;	// the next burst's time on the TDMA grid (register boundary)

static capplus_obs_t snap(void)
{
	capplus_obs_t o;
	capplus_obs_snapshot(&o);
	return o;
}

static const char *view_text(void)
{
	static char text[DL_REPLY_MAX];
	dl_text_t t;
	dl_text_init(&t, text, sizeof(text) - 1u);
	debuglink_view_capplus(&t, now);
	text[t.len] = '\0';
	return text;
}

static bool view_has(const char *key)
{
	return strstr(view_text(), key) != NULL;
}

static uint8_t op(uint8_t on)
{
	return debuglink_radio_feature_op(DL_OP_CAPPLUS, &on, 1);
}

// One Site Status burst into the queue, not handed on yet: octet 2 = b2, the CRC good unless bad_crc
static void cp_queue(int8_t slot, uint8_t cc, bool chip_ok, uint8_t b2, bool bad_crc)
{
	uint8_t pdu[12] = { 0xBE, 0x10, b2 };
	dmr_crc16_append(pdu, 0xA5A5);
	pdu[11] ^= bad_crc ? 1u : 0u;
#if RX_INTEG
	if ((int32_t)(cp_next_ms - now) < 0) {
		cp_next_ms = ((now / 30u) + 1u) * 30u + 20u;	// time went on since the last burst: the next grid point
	}
	advance(cp_next_ms - now);	// the burst on the TDMA grid, 30 ms after the last
	cp_next_ms = now + 30u;
	fx_set_time_us(now * 1000u);
	uint8_t s = (uint8_t)((slot == 2 ? 2 : 1) - 1);
	fx_deframe(s, DMR_BURST_CSBK, cc, s, chip_ok, pdu, 1);
	dmr_task();			// the glue's task: the driver's event into the call stack's queue
#else
	dmr_burst_t b;
	memset(&b, 0, sizeof(b));
	b.kind = DMR_BURST_CSBK;
	b.sync = DMR_SYNC_BS;
	b.ts = slot;
	b.cc = cc;
	b.crc_ok = chip_ok;
	b.in_step = true;
	b.len = 12;
	memcpy(b.payload, pdu, sizeof(pdu));
	sim_rx(&b);
#endif
}

// ... and handed on: the radio task's next ticks poll the stack, which hands it to the tap
static void cp_inject(int8_t slot, uint8_t cc, bool chip_ok, uint8_t b2, bool bad_crc)
{
	cp_queue(slot, cc, chip_ok, b2, bad_crc);
	advance(10);
}

#if !RX_INTEG
// A burst the driver can't make (another sync, a short payload): the dmr_burst_t boundary only
static void cp_inject_raw(const dmr_burst_t *b)
{
	sim_rx(b);
	advance(10);
}
#endif

// The observation: this LSN, heard on this slot and carrier, taken after t0 (the radio task's tick that polled it)
static bool obs_is(uint8_t lsn, int8_t ts, uint32_t hz, uint32_t t0)
{
	capplus_obs_t o = snap();
	return o.valid && o.lsn == lsn && o.rx_ts == ts && o.rx_hz == hz && o.at_ms > t0 && o.at_ms <= now;
}

// ... exactly as it was: nothing changed or refreshed it
static bool obs_same(const capplus_obs_t *was)
{
	capplus_obs_t o = snap();
	return o.valid && was->valid && o.lsn == was->lsn && o.rx_ts == was->rx_ts && o.rx_hz == was->rx_hz &&
	       o.at_ms == was->at_ms && o.single_block == was->single_block;
}

// The driver numbers slots once it has their timing: before, a burst comes with slot 0
static void lock_slots(void)
{
#if RX_INTEG
	for (unsigned i = 0; i < 16; i++) {
		cp_inject((int8_t)(2 - i % 2u), 2, true, 0x42, false);	// continuations: they change nothing
	}
#endif
}

int main(int argc, char **argv)
{
	// --drop-bursts (register boundary): the negative control, the glue's task drops every burst; the run must fail
	for (int i = 1; i < argc; i++) {
#if RX_INTEG
		drop_bursts = drop_bursts || strcmp(argv[i], "--drop-bursts") == 0;
#else
		(void)argv[i];
#endif
	}
	// rxPathTest.c's corpus replay, unused here (its main is out)
	(void)burst;
	(void)scenario_end;
	(void)expect;
	(void)scenario_begin;
	(void)trace;
	dmr_start(false);	// upstream's DMR channel: CC 2, TS 1, 438.5 MHz
	sim.repeater = true;
#if RX_INTEG
	fx_init();
	sim.stalled = true;
	integ_lifecycle();
#endif
	advance(120);
	CHECK(sim.started && sim.cc_filter == 2 && sm.view.dmr.ts == 1 && !sm.t3_on);
	int tx0 = hw.tx_calls;
	unsigned starts0 = sim.tx_begins, air0 = sim.air_count;
	const uint32_t hz1 = sm.view.ch.rx_hz;
	cp_next_ms = ((now / 30u) + 1u) * 30u + 20u;

	// --- Off by default: nothing observed, no tap ---
	CHECK(view_has("cp.built=1\ncp.state=off\ncp.tap=none\ncp.valid=0\ncp.rest_lsn=none\n"));
	cp_inject(1, 2, true, 0xC3, false);
	CHECK(!snap().valid && snap().n.candidates == 0);
	CHECK(op(2) == DL_ST_BAD_ARG && snap().state == CAPPLUS_OBS_OFF);

	// --- RADIO op 44: observing the carrier ---
	CHECK(op(1) == DL_ST_OK);
	capplus_obs_t o = snap();
	CHECK(o.state == CAPPLUS_OBS_ON && o.tap == CAPPLUS_TAP_CAPPLUS && o.ctx_set && o.ctx.rx_hz == hz1 && o.ctx.cc == 2);
	CHECK(view_has("\ncp.state=on\ncp.tap=capplus\ncp.valid=0\ncp.rest_lsn=none\n"));

	// An unknown slot (the register boundary: before the driver has the slot timing; the other: ts 0), TS2, TS1
	uint32_t t0 = now;
	cp_queue(0, 2, true, 0xC3, false);
	t0 = now;
	advance(10);
	CHECK(obs_is(3, 0, hz1, t0));
	CHECK(view_has("\ncp.rest_lsn=3\ncp.single_block=1\n") && view_has("\ncp.src_ts=unknown\n"));
	lock_slots();
	t0 = now;
	cp_inject(2, 2, true, 0xC1, false);
	CHECK(obs_is(1, 2, hz1, t0));
	CHECK(view_has("\ncp.src_ts=2\n"));
	t0 = now;
	cp_inject(1, 2, true, 0x84, false);	// F-: first fragment only, LSN 4
	CHECK(obs_is(4, 1, hz1, t0) && !snap().single_block);
	const capplus_obs_t was = snap();
	CHECK(snap().n.observations == 3);

	// --- Rejections: none changes or refreshes it ---
	capplus_obs_counts_t n0 = snap().n;
	cp_inject(1, 3, true, 0xC2, false);	// another color code (the stack or the observer drops it)
	cp_inject(1, 2, true, 0xC2, true);	// the software CRC fails
	cp_inject(1, 2, false, 0xC2, false);	// the chip's CRC flag
	cp_inject(1, 2, false, 0xC2, true);	// both: both counted
	cp_inject(2, 2, true, 0x42, false);	// a continuation
	cp_inject(1, 2, true, 0xC5, false);	// LSN 5: outside the profile
#if !RX_INTEG
	dmr_burst_t raw;
	memset(&raw, 0, sizeof(raw));
	raw.kind = DMR_BURST_CSBK;
	raw.sync = DMR_SYNC_MS;		// a mobile's burst
	raw.ts = 1;
	raw.cc = 2;
	raw.crc_ok = true;
	raw.len = 12;
	raw.payload[0] = 0xBE;
	raw.payload[1] = 0x10;
	raw.payload[2] = 0xC2;
	dmr_crc16_append(raw.payload, 0xA5A5);
	cp_inject_raw(&raw);
	raw.sync = DMR_SYNC_BS;
	raw.len = 11;			// a wrong length
	cp_inject_raw(&raw);
	raw.len = 12;
	raw.payload[0] = 0xFE;		// PF set
	dmr_crc16_append(raw.payload, 0xA5A5);
	cp_inject_raw(&raw);
#endif
	o = snap();
	CHECK(obs_same(&was));
	CHECK(o.n.observations == n0.observations);
	CHECK(o.n.sw_crc_bad == n0.sw_crc_bad + 2 && o.n.chip_crc_bad == n0.chip_crc_bad + 2);
	CHECK(o.n.continuations == n0.continuations + 1 && o.n.unsupported == n0.unsupported + 1);
#if !RX_INTEG
	CHECK(o.n.foreign >= n0.foreign + 1);	// the MS sync burst; another CC may already go in the stack
#endif
	// The age grows; the observation stays
	advance(990);
	CHECK(obs_same(&was) && capplus_obs_age(&was, now) == now - was.at_ms && now - was.at_ms > 990u);
	char age[40];
	snprintf(age, sizeof(age), "\ncp.age_ms=%u\n", (unsigned)(now - was.at_ms));
	CHECK(view_has(age));
	cp_next_ms = ((now / 30u) + 1u) * 30u + 20u;

#if !RX_INTEG
	// The stack still takes every burst: a call heard while observing plays as before (the tap returns false)
	hear_call(true, 201, 9991234, 2, 1, true);
	CHECK(sm.view.dmr.last.src == 9991234);
	CHECK(obs_same(&was));
#endif

	// --- A retune: the observation goes; a burst queued before it is not counted on the new carrier ---
	add(3, "DMR two", CP_CH2_HZ, RADIO_MODE_DMR, false, 2);
	chans[3].color_code = 2;
	chans[3].timeslot = 1;
	uint32_t stale0 = snap().n.stale, resets0 = snap().n.resets;
	cp_queue(1, 2, true, 0xC2, false);	// heard on 438.5 MHz, still in the queue
	req(RREQ_ZONE_POS, 2);			// channel 3, 439.0125 MHz
	CHECK(sm.view.ch.rx_hz == CP_CH2_HZ);
	advance(10);
	o = snap();
	CHECK(o.state == CAPPLUS_OBS_ON && o.tap == CAPPLUS_TAP_CAPPLUS && o.ctx.rx_hz == CP_CH2_HZ);
	CHECK(!o.valid && o.n.resets == resets0 + 1);
	CHECK(o.n.stale == stale0 + 1);		// the queued burst reached the tap and was not taken
	CHECK(view_has("\ncp.valid=0\ncp.rest_lsn=none\ncp.ctx_hz=439012500\n"));
#if RX_INTEG
	integ_lifecycle();
	cp_next_ms = ((now / 30u) + 1u) * 30u + 20u;
#endif
	cp_inject(0, 2, true, 0xC2, false);
	lock_slots();
	t0 = now;
	cp_inject(1, 2, true, 0xC2, false);
	CHECK(obs_is(2, 1, CP_CH2_HZ, t0));
	CHECK(view_has("\ncp.rest_lsn=2\n") && view_has("\ncp.src_hz=439012500\n"));

	// --- A profile change on the same carrier (the slot, then the color code): cleared each time; a burst queued
	// before the slot change, which the new profile would otherwise take, is stale ---
	stale0 = snap().n.stale;
	cp_queue(1, 2, true, 0xC3, false);
	req(RREQ_DMR_TS, 2);
	CHECK(sm.view.dmr.ts == 2);
	advance(10);
	o = snap();
	CHECK(!o.valid && o.n.stale == stale0 + 1 && o.ctx.rx_hz == CP_CH2_HZ);
	t0 = now;
	cp_inject(2, 2, true, 0xC4, false);
	CHECK(obs_is(4, 2, CP_CH2_HZ, t0));
	req(RREQ_DMR_CC, 5);
	advance(10);
	o = snap();
	CHECK(!o.valid && o.ctx.cc == 5);
	cp_inject(2, 2, true, 0xC1, false);	// CC 2 is another color code now
	CHECK(!snap().valid);
	req(RREQ_CLEAR_TEMP, 0);
	advance(10);
	CHECK(snap().ctx.cc == 2 && !snap().valid);
	// Back to the first channel: cleared, the context is the first carrier's again
	req(RREQ_ZONE_POS, 3);
	advance(10);
	CHECK(sm.view.ch.rx_hz == hz1 && snap().ctx.rx_hz == hz1 && !snap().valid);
#if RX_INTEG
	integ_lifecycle();
	cp_next_ms = ((now / 30u) + 1u) * 30u + 20u;
	lock_slots();
#endif
	t0 = now;
	cp_inject(1, 2, true, 0xC3, false);
	CHECK(obs_is(3, 1, hz1, t0));

	o = snap();
	printf("# observing session: candidates %u, observations %u, chip_crc_bad %u, sw_crc_bad %u, continuations %u, "
	       "unsupported %u, foreign %u, stale %u, resets %u\n", (unsigned)o.n.candidates, (unsigned)o.n.observations,
	       (unsigned)o.n.chip_crc_bad, (unsigned)o.n.sw_crc_bad, (unsigned)o.n.continuations, (unsigned)o.n.unsupported,
	       (unsigned)o.n.foreign, (unsigned)o.n.stale, (unsigned)o.n.resets);

	// --- Tier III takes the tap; ending the observer leaves it Tier III's; Tier III's exit gives it back ---
	sys_cfg.cc = 1;
	stage();
	req(RREQ_T3, RADIO_T3_START);
	advance(200);
	CHECK(sm.t3_on);
	o = snap();
	CHECK(o.state == CAPPLUS_OBS_TIER3 && o.tap == CAPPLUS_TAP_TIER3 && !o.valid);
	CHECK(view_has("\ncp.state=tier3\ncp.tap=tier3\ncp.valid=0\n"));
	uint32_t t3b = radio_t3v.rxd.bursts, cand = snap().n.candidates;
#if RX_INTEG
	integ_lifecycle();
	cp_next_ms = ((now / 30u) + 1u) * 30u + 20u;
#endif
	cp_inject(1, 1, true, 0xC1, false);	// on the Tier III channel's color code
	CHECK(radio_t3v.rxd.bursts > t3b);	// the engine's tap had it
	CHECK(snap().n.candidates == cand && !snap().valid);
	CHECK(op(0) == DL_ST_OK);		// the observer ends while Tier III runs
	o = snap();
	CHECK(o.state == CAPPLUS_OBS_OFF && o.tap == CAPPLUS_TAP_TIER3);
	t3b = radio_t3v.rxd.bursts;
	cp_inject(2, 1, true, 0xC1, false);
	CHECK(radio_t3v.rxd.bursts > t3b);	// Tier III's tap was not taken away
	CHECK(op(1) == DL_ST_OK && snap().state == CAPPLUS_OBS_TIER3 && snap().tap == CAPPLUS_TAP_TIER3);
	req(RREQ_T3, RADIO_T3_STOP);
	advance(200);
	CHECK(!sm.t3_on);
	o = snap();
	CHECK(o.tap != CAPPLUS_TAP_TIER3);	// no Tier III callback left behind
	CHECK(o.state == CAPPLUS_OBS_ON ? o.tap == CAPPLUS_TAP_CAPPLUS : o.tap == CAPPLUS_TAP_NONE);
	printf("# after Tier III: state %u tap %u on %u Hz (mode %u, stack %u)\n", o.state, o.tap,
	       (unsigned)sm.view.ch.rx_hz, sm.view.ch.mode, sm.dmr_running);
	if (o.state != CAPPLUS_OBS_ON) {
		req(RREQ_ZONE_POS, 3);		// the DMR channel again, if the stop left another
		advance(50);
		o = snap();
	}
	CHECK(o.state == CAPPLUS_OBS_ON && o.tap == CAPPLUS_TAP_CAPPLUS && !o.valid);
#if RX_INTEG
	integ_lifecycle();
	cp_next_ms = ((now / 30u) + 1u) * 30u + 20u;
	lock_slots();
#endif
	cp_inject(1, (uint8_t)snap().ctx.cc, true, 0xC2, false);
	CHECK(snap().valid && snap().lsn == 2);
	// Tier III with the observer off from the start: it has the tap alone, and none is left after it
	CHECK(op(0) == DL_ST_OK && snap().tap == CAPPLUS_TAP_NONE && !snap().valid);
	stage();
	req(RREQ_T3, RADIO_T3_START);
	advance(200);
	CHECK(sm.t3_on && snap().tap == CAPPLUS_TAP_TIER3 && snap().state == CAPPLUS_OBS_OFF);
	req(RREQ_T3, RADIO_T3_STOP);
	advance(200);
	CHECK(!sm.t3_on && snap().tap == CAPPLUS_TAP_NONE);

	// --- Ended: nothing is observed, the counters stay for the host to read ---
	req(RREQ_ZONE_POS, 3);
	advance(50);
	CHECK(op(1) == DL_ST_OK && snap().state == CAPPLUS_OBS_ON);
	uint32_t obs_n = snap().n.observations;
	CHECK(op(0) == DL_ST_OK);
	cp_inject(1, 2, true, 0xC1, false);
	o = snap();
	CHECK(o.state == CAPPLUS_OBS_OFF && o.tap == CAPPLUS_TAP_NONE && !o.valid && o.n.observations == obs_n);

	// --- Receive only: a PTT press while observing is refused; nothing keyed, sent or queued to send ---
	CHECK(op(1) == DL_ST_OK);
	req(RREQ_PTT, 1);
	advance(100);
	req(RREQ_PTT, 0);
	advance(50);
	CHECK(hw.tx_calls == tx0 && sim.tx_begins == starts0 && sim.air_count == air0);
	CHECK(!hw.keyed);
#if RX_INTEG
	CHECK(fx_lock_depth() == 0);
#endif
	printf("# transmit: %u bursts queued to send, %u modem TX starts, %u board tx() calls\n", sim.air_count - air0,
	       sim.tx_begins - starts0, (unsigned)(hw.tx_calls - tx0));
	printf("capplusRxTest (%s, Tier III TX %s): %d checks, %d failures\n",
	       RX_INTEG ? "registers, production HR_C7000 driver" : "dmr_burst_t", CONFIG_DMR_TRUNK_TX ? "on" : "off",
	       checks, failures);
	return failures != 0;
}
