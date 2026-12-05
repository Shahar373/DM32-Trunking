// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// DM32-Trunking Phase 10.12: the receive corpus (tools/dmr-rx-corpus.py, research/29k) replayed into the real radio
// core and Tier III engine on the host, from the modem driver's boundary (dmr_burst_t, layer L5) on.
//
// It reuses upstream RadioFoundry's radio-core harness (tests/host/radioCoreTest.c: the fake board, the simulated
// DMR modem) by including it unchanged, as tests/rxonly does. Each scenario starts the staged system listen-only,
// feeds its bursts in time order and compares the engine's state and counters with what the corpus says the
// engine's written rules require (overlay docs/spec/dmr-trunking.md 6.1, 6.2). The expectations are not taken from
// running this code.
//
// Built with CONFIG_T3_MGR=1 (the t3_rx_diag counts at the tap) and twice: CONFIG_DMR_TRUNK_TX on (upstream's host
// default) and off (the RX-only images). What it does not cover: the chip (sync, slot type, BPTC and the chip CRC
// are the corpus's reference receiver, L1-L4), and the HR_C7000 driver's own counters (hrcCountTest.c).
//
//   rxPathTest CORPUS.txt [-v]
#if defined(CONFIG_DMR_TRUNK_TX) && !CONFIG_DMR_TRUNK_TX
#include "radio/radio_trunk.h"
#include "codeplug/codeplug_tag.h"
#include "codeplug/codeplug_records.h"
#include "dmr/fec/dmrCach.h"
#include "dmr/trunk/t3_pdu.h"
#include "dmr/trunk/t3_sys.h"
// radioCoreTest.c defines t3_cp_done under CONFIG_DMR_TRUNK_TX but its System Manager tests (CONFIG_T3_MGR) call it
// in either build: declared here, defined after the include as upstream's
static void t3_cp_done(void);
#endif
#define main radioCoreTest_upstream_main
#include "radioCoreTest.c"
#undef main

#if !CONFIG_DMR_TRUNK_TX
static void t3_cp_done(void)
{
	req(RREQ_ZONE, 0);
	run(100);
	kv_t3_clear();
	sim.repeater = false;
	sim.ticks_only = false;
	setup_codeplug();
}
#endif

#if !CONFIG_T3_MGR
#error "build with -DCONFIG_T3_MGR=1: the scenarios read the t3_rx_diag counts"
#endif

#define RP_RX_HZ	450012500u
#define RP_TX_HZ	455012500u
#define RP_OWN		2345679u

static struct {
	uint8_t model, par, cc;
	uint16_t net, site;
} sys_cfg;

static bool verbose;
static int sc_fail, sc_run;

// The engine's counters and the tap's, as numbers by name
typedef struct {
	const char *name;
	uint32_t (*get)(void);
} key_t3;

#define KEY(n, expr) static uint32_t k_##n(void) { return (uint32_t)(expr); }
KEY(csbk, radio_t3v.csbk)
KEY(crc_bad, radio_t3v.crc_bad)
KEY(crc_taken, radio_t3v.crc_taken)
KEY(hunts, radio_t3v.hunts)
KEY(foreign, radio_t3v.foreign)
KEY(other_fid, radio_t3v.other_fid)
KEY(rxd_bursts, radio_t3v.rxd.bursts)
KEY(rxd_csbk, radio_t3v.rxd.csbk)
KEY(rxd_data_hdr, radio_t3v.rxd.data_hdr)
KEY(rxd_short, radio_t3v.rxd.short_len)
KEY(rxd_chip_ok, radio_t3v.rxd.chip_ok)
KEY(rxd_chip_bad, radio_t3v.rxd.chip_bad)
KEY(rxd_crc_ok, radio_t3v.rxd.crc_ok)
KEY(rxd_crc_bad, radio_t3v.rxd.crc_bad)
KEY(rxd_chip_ok_crc_bad, radio_t3v.rxd.chip_ok_crc_bad)
KEY(rxd_chip_bad_crc_ok, radio_t3v.rxd.chip_bad_crc_ok)
KEY(rxd_res_same, radio_t3v.rxd.res_same)
KEY(rxd_rep_bad, radio_t3v.rxd.rep_bad)
KEY(rxd_res_no_mask, radio_t3v.rxd.res[RADIO_T3_RES_NO_MASK])
KEY(rxd_res_not_inverted, radio_t3v.rxd.res[RADIO_T3_RES_NOT_INVERTED])
KEY(rxd_res_swapped, radio_t3v.rxd.res[RADIO_T3_RES_SWAPPED])
KEY(rxd_res_other_mask, radio_t3v.rxd.res[RADIO_T3_RES_OTHER_MASK])
KEY(rxd_res_other, radio_t3v.rxd.res[RADIO_T3_RES_OTHER])

static const key_t3 keys[] = {
	{ "csbk", k_csbk }, { "crc_bad", k_crc_bad }, { "crc_taken", k_crc_taken }, { "hunts", k_hunts },
	{ "foreign", k_foreign }, { "other_fid", k_other_fid }, { "rxd_bursts", k_rxd_bursts },
	{ "rxd_csbk", k_rxd_csbk }, { "rxd_data_hdr", k_rxd_data_hdr }, { "rxd_short", k_rxd_short },
	{ "rxd_chip_ok", k_rxd_chip_ok }, { "rxd_chip_bad", k_rxd_chip_bad }, { "rxd_crc_ok", k_rxd_crc_ok },
	{ "rxd_crc_bad", k_rxd_crc_bad }, { "rxd_chip_ok_crc_bad", k_rxd_chip_ok_crc_bad },
	{ "rxd_chip_bad_crc_ok", k_rxd_chip_bad_crc_ok }, { "rxd_res_same", k_rxd_res_same },
	{ "rxd_rep_bad", k_rxd_rep_bad }, { "rxd_res_no_mask", k_rxd_res_no_mask },
	{ "rxd_res_not_inverted", k_rxd_res_not_inverted }, { "rxd_res_swapped", k_rxd_res_swapped },
	{ "rxd_res_other_mask", k_rxd_res_other_mask }, { "rxd_res_other", k_rxd_res_other },
};
#define NKEYS (sizeof(keys) / sizeof(keys[0]))

// other_fid is a value, not a count: compared as read; every other key as the change over the scenario
static bool is_value(const char *k) { return strcmp(k, "other_fid") == 0; }

static uint32_t base[NKEYS];
static char sc_name[64];
static bool sc_ok;

static const key_t3 *find_key(const char *k)
{
	for (size_t i = 0; i < NKEYS; i++) {
		if (strcmp(keys[i].name, k) == 0) {
			return &keys[i];
		}
	}
	return NULL;
}

static void stage(void)
{
	radio_t3_setup_t *s = radio_t3_staged();
	radio_t3_reset(s);
	s->cfg.own_id = RP_OWN;
	s->cfg.auth.model = sys_cfg.model;
	s->cfg.auth.net = sys_cfg.net;
	s->cfg.auth.category = sys_cfg.par;
	s->cfg.opts = T3_OPT_LISTEN_ONLY;	// the RX-only lab images: Accept invalid CRC stays off
	s->cc = sys_cfg.cc;
	s->cfg.ctrl[0] = (t3_chan_t){ .lcn = 1, .rx_hz = RP_RX_HZ, .tx_hz = RP_TX_HZ, .cc = sys_cfg.cc };
	s->cfg.nctrl = 1;
	s->chans[0] = s->cfg.ctrl[0];
	s->nchans = 1;
	s->cfg.tg[0] = (t3_tg_t){ 1u, T3_TG_LISTEN };
	s->cfg.ntg = 1;
	radio_t3_fix(s);
}

static void scenario_begin(const char *name)
{
	snprintf(sc_name, sizeof(sc_name), "%s", name);
	sc_ok = true;
	req(RREQ_T3, RADIO_T3_STOP);
	run(200);
	stage();
	req(RREQ_T3, RADIO_T3_START);
	run(200);		// past the settle time after the engine's first tune
	for (size_t i = 0; i < NKEYS; i++) {
		base[i] = keys[i].get();
	}
}

static void fail(const char *what, uint32_t got, const char *op, uint32_t want)
{
	printf("FAIL %-26s %s=%u, expected %s %u\n", sc_name, what, (unsigned)got, op, (unsigned)want);
	sc_ok = false;
}

static void expect(const char *key, const char *val)
{
	if (strcmp(key, "state") == 0) {
		uint8_t want = strcmp(val, "camped") == 0 ? T3_CAMPED : T3_HUNT;
		if (radio_t3v.state != want) {
			printf("FAIL %-26s state=%u, expected %s\n", sc_name, radio_t3v.state, val);
			sc_ok = false;
		}
		return;
	}
	char k[48];
	snprintf(k, sizeof(k), "%s", key);
	int mode = 0;		// 0 exact, 1 at least, 2 at most
	size_t n = strlen(k);
	if (n > 4 && strcmp(k + n - 4, "_min") == 0) {
		k[n - 4] = '\0';
		mode = 1;
	} else if (n > 4 && strcmp(k + n - 4, "_max") == 0) {
		k[n - 4] = '\0';
		mode = 2;
	}
	const key_t3 *kk = find_key(k);
	if (kk == NULL) {
		printf("FAIL %-26s unknown key %s\n", sc_name, key);
		sc_ok = false;
		return;
	}
	uint32_t want = (uint32_t)strtoul(val, NULL, 0);
	uint32_t got = kk->get() - (is_value(k) ? 0u : base[kk - keys]);
	if (mode == 0 && got != want) {
		fail(k, got, "=", want);
	} else if (mode == 1 && got < want) {
		fail(k, got, ">=", want);
	} else if (mode == 2 && got > want) {
		fail(k, got, "<=", want);
	}
}

static void scenario_end(void)
{
	if (sc_name[0] == '\0') {
		return;
	}
	sc_run++;
	if (!sc_ok) {
		sc_fail++;
	}
	if (verbose || !sc_ok) {
		printf("%-4s %-26s state=%u csbk=%u crc_bad=%u taken=%u hunts=%u | rxd bursts=%u chip_ok=%u chip_bad=%u "
		       "crc_ok=%u crc_bad=%u chip_ok_crc_bad=%u short=%u res_same=%u rep_bad=%u\n",
		       sc_ok ? "ok" : "FAIL", sc_name, radio_t3v.state, k_csbk() - base[0], k_crc_bad() - base[1],
		       k_crc_taken() - base[2], k_hunts() - base[3], k_rxd_bursts() - base[6],
		       k_rxd_chip_ok() - base[10], k_rxd_chip_bad() - base[11], k_rxd_crc_ok() - base[12],
		       k_rxd_crc_bad() - base[13], k_rxd_chip_ok_crc_bad() - base[14], k_rxd_short() - base[9],
		       k_rxd_res_same() - base[16], k_rxd_rep_bad() - base[17]);
	}
	// Integrity, whatever the scenario: nothing failed was taken, nothing was sent
	CHECK(radio_t3v.crc_taken == 0);
	sc_name[0] = '\0';
}

static int hexbytes(const char *s, uint8_t *out, int n)
{
	for (int i = 0; i < n; i++) {
		unsigned v;
		if (sscanf(s + 2 * i, "%2x", &v) != 1) {
			return -1;
		}
		out[i] = (uint8_t)v;
	}
	return 0;
}

static void burst(int ts, int cc, int dt, int chip_crc, int len, const char *hex)
{
	dmr_burst_t b;
	memset(&b, 0, sizeof(b));
	b.kind = (uint8_t)dt;
	b.sync = DMR_SYNC_BS;
	b.ts = (int8_t)ts;
	b.cc = (uint8_t)cc;
	b.crc_ok = chip_crc != 0;
	b.in_step = true;
	b.len = (uint8_t)len;
	if (len > 0 && hexbytes(hex, b.payload, len) != 0) {
		printf("FAIL %s: bad hex\n", sc_name);
		sc_ok = false;
		return;
	}
	sim_rx(&b);
	run(1);
}

int main(int argc, char **argv)
{
	if (argc < 2) {
		fprintf(stderr, "usage: rxPathTest CORPUS.txt [-v]\n");
		return 2;
	}
	verbose = argc > 2 && strcmp(argv[2], "-v") == 0;
	FILE *f = fopen(argv[1], "r");
	if (f == NULL) {
		perror(argv[1]);
		return 2;
	}
	dmr_start(false);	// upstream's DMR channel (CC 2, TS 1): the radio in DMR mode before Tier III starts
	sim.repeater = true;
	unsigned air0 = sim.air_count;
	int tx0 = hw.tx_calls;
	char line[256];
	while (fgets(line, sizeof(line), f) != NULL) {
		char a[64], b[64];
		int ts, cc, dt, chip, len, ms, m, net, site, par;
		char hex[64];
		if (line[0] == '#' || line[0] == '\n') {
			continue;
		}
		if (sscanf(line, "C %d %d %d %d %d", &m, &net, &site, &par, &cc) == 5) {
			sys_cfg.model = (uint8_t)m;
			sys_cfg.net = (uint16_t)net;
			sys_cfg.site = (uint16_t)site;
			sys_cfg.par = (uint8_t)par;
			sys_cfg.cc = (uint8_t)cc;
		} else if (sscanf(line, "S %63s", a) == 1) {
			scenario_end();
			scenario_begin(a);
		} else if (sscanf(line, "B %d %d %d %d %d %63s", &ts, &cc, &dt, &chip, &len, hex) == 6) {
			burst(ts, cc, dt, chip, len, hex);
		} else if (sscanf(line, "T %d", &ms) == 1) {
			run((uint32_t)ms);
		} else if (sscanf(line, "X %47s %63s", a, b) == 2) {
			expect(a, b);
		} else {
			printf("FAIL corpus line: %s", line);
			failures++;
		}
	}
	scenario_end();
	fclose(f);
	// Listen-only and RX-only: not one burst handed to the modem to send, the board never asked to transmit
	CHECK(sim.air_count == air0);
	CHECK(hw.tx_calls == tx0);
	printf("rxPathTest: %d scenarios, %d failed; %d checks, %d failures\n", sc_run, sc_fail, checks, failures);
	return (sc_fail || failures) ? 1 : 0;
}
