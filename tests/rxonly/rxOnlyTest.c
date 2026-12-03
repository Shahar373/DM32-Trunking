// SPDX-License-Identifier: MIT
// DM32-Trunking: host test of the lab RX-only build (firmware/patches/rx-only, RFOUNDRY_LAB_NO_RF).
//
// It reuses upstream RadioFoundry's own radio-core harness (tests/host/radioCoreTest.c: the fake board radio, the
// simulated DMR modem, the fake codeplug) by including it unchanged, and runs every way the radio can be asked to
// transmit. Built twice from the patched overlay tree (tests/rxonly/rxonly.mk):
//   rxOnlyLab      RFOUNDRY_LAB_NO_RF=1: every scenario must leave the board unkeyed (no tx() call, never keyed, no
//                  tone, no DTMF) and the modem with no burst to send
//   rxOnlyControl  RFOUNDRY_LAB_NO_RF=0: the same scenarios must key the board, or the scenario proves nothing
// Each is also built with CONFIG_DMR_TRUNK_TX=0, the lab image's Tier III setting (…T3Rx).
//
// What this shows: the radio core and the code it drives never call the board's tx(). It does not run the dm32
// board code (radio_dm32.c is target code); that is tools/check-no-rf.sh on the linked image. Neither is an RF
// measurement.

// radioCoreTest.c includes the Tier III and codeplug record headers only under CONFIG_DMR_TRUNK_TX, yet uses some of
// them outside it: upstream never builds it with TX off. Include them first for the …T3Rx builds.
#if defined(CONFIG_DMR_TRUNK_TX) && !CONFIG_DMR_TRUNK_TX
#include "radio/radio_trunk.h"
#include "codeplug/codeplug_tag.h"
#include "codeplug/codeplug_records.h"
#include "dmr/fec/dmrCach.h"
#include "dmr/trunk/t3_pdu.h"
#include "dmr/trunk/t3_sys.h"
#endif
#define main radioCoreTest_upstream_main
#include "radioCoreTest.c"
#undef main

#ifndef RFOUNDRY_LAB_NO_RF
#error "build with -DRFOUNDRY_LAB_NO_RF=0 or 1"
#endif

#if !CONFIG_DMR_TRUNK_TX
// radioCoreTest.c keeps its Tier III site helpers under CONFIG_DMR_TRUNK_TX: the few needed here, the same as upstream's
// (radioCoreTest.c "A Tier III site on the sim"), for the listen-only build
#define T3_RX_HZ	450012500u
#define T3_TX_HZ	455012500u
static void t3_quiet(void)
{
	for (int i = 0; i < 60 && dmr_call_data_busy(); i++) {
		run(5);
	}
}
static void t3_csbk_rx(const t3_csbk_t *p, int8_t ts)
{
	t3_quiet();
	dmr_burst_t b;
	memset(&b, 0, sizeof(b));
	b.kind = DMR_BURST_CSBK;
	b.sync = DMR_SYNC_BS;
	b.ts = ts;
	b.cc = 2;
	b.crc_ok = true;
	b.in_step = true;
	b.len = T3_CSBK_BYTES;
	CHECK(t3_csbk_build(p, T3_CRC_MASK_CSBK, b.payload));
	sim_rx(&b);
}
static uint16_t t3_code(void)
{
	t3_syscode_t c = { T3_MODEL_SMALL, 5, 1, T3_PAR_A };
	return t3_syscode_join(&c);
}
static void t3_site_run(uint32_t ms)
{
	for (uint32_t t = 0; t < ms; t += 60) {
		t3_csbk_t a = { .lb = true, .op = T3_OP_C_ALOHA };
		a.u.aloha.syscode = t3_code();
		a.u.aloha.nrand_wait = 6;
		a.u.aloha.backoff = 1;
		a.u.aloha.version = 2;
		t3_csbk_rx(&a, 1);
		run(60);
	}
}
static void t3_cp_system(uint8_t n, uint16_t opts)
{
	uint8_t v[CODEPLUG_SYS_HDR + 39];
	uint8_t *b = &v[CODEPLUG_SYS_HDR];
	memset(v, 0, sizeof(v));
	v[0] = CODEPLUG_SYSTYPE_DMR_TRUNK;
	v[1] = CODEPLUG_SYS_TX;		// the system's record allows transmit: only the lab switch may stop it
	v[3] = 4;
	snprintf((char *)&v[12], 16, "Sys %u", n);
	b[0] = T3_MODEL_SMALL;
	b[1] = 5;
	b[3] = T3_PAR_A;
	b[4] = 2;
	b[5] = (uint8_t)opts;
	b[6] = (uint8_t)(opts >> 8);
	kv_t3_set((uint16_t)(CODEPLUG_KEY_SYSTEM + n), v, sizeof(v));
	uint8_t c[CODEPLUG_SYS_ENTRY_HDR + 11] = { n, CODEPLUG_ENTRY_CHANNEL, CODEPLUG_GROUP_NONE, CODEPLUG_ENTRY_CONTROL, 1, 0 };
	for (int i = 0; i < 4; i++) {
		c[6 + i] = (uint8_t)(T3_RX_HZ >> (8 * i));
		c[10 + i] = (uint8_t)(T3_TX_HZ >> (8 * i));
	}
	c[14] = 2;
	kv_t3_set((uint16_t)(CODEPLUG_KEY_SYS_CHAN + n), c, sizeof(c));
}
static void t3_cp_tag(uint16_t c, uint8_t n)
{
	uint16_t check = codeplug_name_check(chans[c].name);
	uint8_t t[CODEPLUG_TAG_HDR] = { CODEPLUG_KIND_DMR_TRUNK, n, (uint8_t)check, (uint8_t)(check >> 8), CODEPLUG_TAG_TX };
	kv_t3_set((uint16_t)(CODEPLUG_KEY_CH_TAG + c - 1u), t, sizeof(t));
}
static void t3_cp_zone(uint16_t opts, uint8_t hold_s, uint16_t fb_chan, const char *fb_name)
{
	(void)hold_s; (void)fb_chan; (void)fb_name;
	dmr_start(true);
	sim.repeater = true;
	sim.ticks_only = true;
	kv_t3_clear();
	add(7, "Ops A", T3_RX_HZ, RADIO_MODE_DMR, true, CODEPLUG_POWER_DEFAULT);
	chans[7].tx_hz = T3_TX_HZ;
	chans[7].contact = 1;
	t3_cp_system(0, opts);
	t3_cp_tag(7, 0);
}
static void t3_cp_done(void)
{
	req(RREQ_ZONE, 0);
	run(100);
	kv_t3_clear();
	sim.repeater = false;
	sim.ticks_only = false;
}
#endif

// ---- What the board saw ----

typedef struct {
	int tx_calls;		// board tx() calls (fake_radio r_tx)
	bool keyed;		// keyed at any time during the scenario
	unsigned air;		// bursts the simulated DMR modem was given to send
	int tx_begins;		// modem TX starts
	bool tone, dtmf;	// a TX tone or DTMF at any time
} seen_t;

static seen_t seen;
static int tx0;
static unsigned air0;
static int begins0;

static void watch_start(void)
{
	memset(&seen, 0, sizeof(seen));
	tx0 = hw.tx_calls;
	air0 = sim.air_count;
	begins0 = sim.tx_begins;
}

// run() in small steps, noting a keyed board or a tone at any point
static void watch_run(uint32_t ms)
{
	for (uint32_t t = 0; t < ms; t += 10) {
		run(10);
		seen.keyed |= hw.keyed;
		seen.tone |= tone.hz != 0;
		seen.dtmf |= dtmf_on != 0;
	}
}

static void watch_end(void)
{
	seen.tx_calls = hw.tx_calls - tx0;
	seen.air = sim.air_count - air0;
	seen.tx_begins = sim.tx_begins - begins0;
	seen.keyed |= hw.keyed;
}

static bool board_keyed(void)
{
	return seen.tx_calls > 0 || seen.keyed || seen.tone || seen.dtmf;
}

// ---- The scenarios: each asks for a transmission the way the radio or a user would ----

static void sc_fm_ptt(void)
{
	setup_codeplug();
	start();
	watch_start();
	req(RREQ_PTT, 1);
	watch_run(500);
	req(RREQ_PTT, 0);
	watch_run(300);
	watch_end();
}

static void sc_fm_tone_burst(void)	// the 1750 Hz repeater access burst, keyed on its own
{
	setup_codeplug();
	start();
	watch_start();
	req(RREQ_TONE_BURST, 1);
	watch_run(800);
	req(RREQ_TONE_BURST, 0);
	watch_run(300);
	watch_end();
}

static void sc_dmr_ptt(void)	// Tier II voice
{
	dmr_start(true);
	watch_start();
	req(RREQ_PTT, 1);
	watch_run(600);
	req(RREQ_PTT, 0);
	watch_run(1200);
	watch_end();
}

static void sc_dmr_radio_check(void)	// Tier II signalling the user starts
{
	dmr_start(true);
	watch_start();
	dmr_signal_radio_check(9990001);
	watch_run(3000);
	watch_end();
}

static void sc_dmr_sms(void)	// Tier II data
{
	dmr_start(true);
	watch_start();
	sms_send(9, true, "rx only?", false, DMR_SMS_FORMAT_ETSI_IP);
	watch_run(4000);
	watch_end();
}

static void sc_dmr_auto_call_alert_ack(void)	// automatic answer to a call alert addressed to us
{
	dmr_start(true);
	watch_run(100);
	watch_start();
	csbk_rx(DMR_CSBKO_CALL_ALERT, 9996543, 9999876, 2);
	watch_run(1500);
	watch_end();
}

static void sc_dmr_auto_radio_check_reply(void)	// automatic answer to a radio check addressed to us
{
	dmr_start(true);
	watch_run(100);
	watch_start();
	// A radio check request in the FID 0x10 form (octet 3 0x00, the checker in octets 4-6, us in 7-9): csbk_rx() sends the
	// ETSI form, where octet 3 0x00 is an answer, not a request (core/dmr/dmrData.c dmrDataRadioCheckKind)
	uint8_t c[10] = { 0x80 | DMR_CSBKO_RADIO_CHECK, DMR_FID_MOTOROLA, 0, 0x00, 0, 0, 0, 0, 0, 0 };
	const uint32_t checker = 9999876, own = 9996543;
	c[4] = (uint8_t)(checker >> 16); c[5] = (uint8_t)(checker >> 8); c[6] = (uint8_t)checker;
	c[7] = (uint8_t)(own >> 16); c[8] = (uint8_t)(own >> 8); c[9] = (uint8_t)own;
	dmrBurst_t d;
	CHECK(dmrDataBuildCSBK(c, &d) == 1);
	dmr_burst_t b;
	memset(&b, 0, sizeof(b));
	b.kind = DMR_BURST_CSBK;
	b.sync = DMR_SYNC_MS;
	b.cc = 2;
	b.crc_ok = true;
	b.in_step = true;
	b.len = (uint8_t)d.length;
	memcpy(b.payload, d.payload, d.length);
	sim_rx(&b);
	watch_run(1500);
	watch_end();
}

static void sc_dmr_emergency(void)	// emergency alarm and hot mic
{
	dmr_start(true);
	dmr_emergency_settings_t es;
	dmr_emergency_settings_default(&es);
	es.mode = DMR_EMERGENCY_MODE_CALL;
	es.hot_mic_s = 2;
	dmr_emergency_set_settings(&es);
	watch_run(20);
	watch_start();
	dmr_emergency_start();
	watch_run(3000);
	dmr_emergency_cancel();
	watch_run(500);
	watch_end();
}

static void sc_hotspot(void)	// MMDVM hotspot: the host asks the radio to key
{
	dmr_start(true);
	watch_start();
	req(RREQ_HS_ENTER, 0);
	radio_req_t r = { RREQ_HS_FREQ, 438800000, 438800000 };
	radio_sm_request(&sm, &r, now);
	watch_run(500);
	req(RREQ_HS_LEAVE, 0);
	watch_run(200);
	watch_end();
}

#if CONFIG_APRS_DMR
static void sc_aprs_dmr(void)	// an APRS position over DMR
{
	boot();
	dmr_start(true);
	ui_svc_setting_set(UI_SET_POS_FIXED_LAT, 337490000);
	ui_svc_setting_set(UI_SET_POS_FIXED_LON, -843880000);
	aprs_cfg_t c;
	aprs_get_cfg(&c);
	c.via = APRS_VIA_DMR;
	c.dmr_dst = 310999;
	c.dmr_udt = false;
	aprs_set_cfg(&c, now);
	watch_run(50);
	watch_start();
	aprs_send_now();
	watch_run(3000);
	watch_end();
}
#endif

static void sc_t3_ptt(void)	// Tier III: a call request on a system whose record and channel allow transmit
{
	t3_cp_zone(T3_OPT_PRIVATE, 0, 0, NULL);
	req(RREQ_ZONE, 2);
	req(RREQ_ZONE_POS, 0);
	t3_site_run(600);
	watch_start();
	req(RREQ_PTT, 1);
	t3_site_run(600);
	req(RREQ_PTT, 0);
	t3_site_run(600);
	watch_end();
	t3_cp_done();
}

static void sc_t3_sms(void)	// Tier III: a user SMS while camped on the control channel
{
	t3_cp_zone(T3_OPT_PRIVATE, 0, 0, NULL);
	req(RREQ_ZONE, 2);
	req(RREQ_ZONE_POS, 0);
	t3_site_run(600);
	watch_start();
	sms_send(1000001u, false, "rx only?", false, DMR_SMS_FORMAT_DEFAULT);
	t3_site_run(3000);
	watch_end();
	t3_cp_done();
}

typedef struct {
	const char *name;
	void (*fn)(void);
	bool control_keys;	// the control build must key in this scenario (false: it refuses by itself in this build)
} scenario_t;

static const scenario_t scenarios[] = {
	{ "FM PTT", sc_fm_ptt, true },
	{ "FM 1750 Hz tone burst", sc_fm_tone_burst, CONFIG_FM_TX_TONES },
	{ "DMR Tier II PTT", sc_dmr_ptt, true },
	{ "DMR Tier II radio check (user)", sc_dmr_radio_check, true },
	{ "DMR Tier II SMS", sc_dmr_sms, true },
	{ "DMR auto: call alert ack", sc_dmr_auto_call_alert_ack, true },
	{ "DMR auto: radio check reply", sc_dmr_auto_radio_check_reply, true },
	{ "DMR emergency (alarm, hot mic)", sc_dmr_emergency, true },
	{ "Hotspot (MMDVM) keying", sc_hotspot, true },
#if CONFIG_APRS_DMR
	{ "APRS over DMR", sc_aprs_dmr, true },
#endif
	// Tier III PTT: with CONFIG_DMR_TRUNK_TX=0 the engine never asks, so the control build does not key either
	{ "DMR Tier III PTT (call request)", sc_t3_ptt, CONFIG_DMR_TRUNK_TX },
	// Tier III SMS: research/03 6 found that with CONFIG_DMR_TRUNK_TX=0 the data service can still key on the control
	// channel; the control build shows whether it does
	{ "DMR Tier III SMS on the TSCC", sc_t3_sms, true },
};

int main(void)
{
	const char *build = RFOUNDRY_LAB_NO_RF ? "lab (RFOUNDRY_LAB_NO_RF=1)" : "control (RFOUNDRY_LAB_NO_RF=0)";
	printf("# rxOnlyTest %s, CONFIG_DMR_TRUNK_TX=%d\n", build, CONFIG_DMR_TRUNK_TX);
	printf("# %-34s %8s %6s %6s %7s %5s %5s  %s\n", "scenario", "tx()", "keyed", "bursts", "begins", "tone", "dtmf",
	       "result");
	int bad = 0;
	for (size_t i = 0; i < sizeof(scenarios) / sizeof(scenarios[0]); i++) {
		const scenario_t *s = &scenarios[i];
		int f0 = failures;
		s->fn();
		bool keyed = board_keyed();
		bool ok;
		if (RFOUNDRY_LAB_NO_RF) {
			ok = !keyed && seen.air == 0 && seen.tx_begins == 0;	// nothing at the board, nothing at the modem
		} else {
			ok = s->control_keys ? keyed : true;	// the scenario does reach the board
		}
		ok = ok && failures == f0;
		bad += !ok;
		printf("  %-34s %8d %6s %6u %7d %5s %5s  %s\n", s->name, seen.tx_calls, seen.keyed ? "yes" : "no", seen.air,
		       seen.tx_begins, seen.tone ? "yes" : "no", seen.dtmf ? "yes" : "no",
		       ok ? (RFOUNDRY_LAB_NO_RF ? "PASS (no TX)" : (keyed ? "PASS (keys)" : "PASS (refused by itself)"))
			  : "FAIL");
	}
	printf("# rxOnlyTest %s: %zu scenarios, %s\n", build, sizeof(scenarios) / sizeof(scenarios[0]),
	       bad ? "FAILED" : "PASSED");
	return bad != 0;
}
