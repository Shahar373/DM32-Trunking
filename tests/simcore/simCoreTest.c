// SPDX-License-Identifier: MIT
// DM32-Trunking: the whole Tier III receive path on a synthetic site (or an authorised recording with the same
// manifest format).
//
// simulation/t3sim drives the engine (core/dmr/trunk/t3_ms) directly. This test goes through what a radio runs
// instead: upstream's radio core (radio_sm.c: its RX tap t3_tap, the retunes it makes for the engine, its view) fed
// by the simulated DMR modem (tests/host/sim/dmr_sim_modem.c), using upstream's own radio-core harness
// (tests/host/radioCoreTest.c, included unchanged as tests/rxonly does). A record reaches the radio only while the
// fake board radio is tuned to its frequency (hw.rx_hz), as on air. What the radio followed, read from its
// trunking view (radio_t3v), is compared with the site's ground truth (calls.tsv).
//
//   simCore... MANIFEST [--min-recall R]
//
// Built from the RX-only overlay tree (tests/simcore/simcore.mk) as:
//   simCoreLab       RFOUNDRY_LAB_NO_RF=1, CONFIG_DMR_TRUNK_TX=0: the lab RX-only image's settings
//   simCoreDefault   the patch switched off and Tier III transmit built in: the upstream default
// Checks (exit 1 if any fails): camped on the TSCC; recall of the calls the radio should follow >= --min-recall
// (default 1.0); no follow of a call it may not follow; and nothing transmitted: no board tx() call, never keyed, no
// burst handed to the modem, no modem TX start, no CSBK the engine sent.
// It is a host test of the core's receive path: not the dm32 board code and not an RF measurement.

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

#include "t3rec.h"

#ifndef RFOUNDRY_LAB_NO_RF
#define RFOUNDRY_LAB_NO_RF 0
#endif

#define OWN_ID		1u
#define TRUTH_MAX	32768
#define FOLLOW_MAX	65536

static t3truth_t truth[TRUTH_MAX];
static bool truth_hit[TRUTH_MAX];
static int ntruth;

typedef struct {
	uint32_t t;		// ms from the first record
	uint32_t dst, hz;
	uint8_t slot;
	bool group;
} follow_t;

static follow_t follows[FOLLOW_MAX];
static int nfollows;

static int match_truth(const follow_t *f)
{
	int best = -1;
	for (int i = 0; i < ntruth; i++) {
		const t3truth_t *c = &truth[i];
		if (c->dst == f->dst && c->group == f->group && c->hz == f->hz && c->slot == f->slot && f->t + 100u >= c->start &&
		    f->t <= c->end + 1500u) {
			best = i;
		}
	}
	return best;
}

// One record as the modem reports it
static void deliver(const t3rec_t *r)
{
	if (r->kind == T3REC_SLC) {
		sim_short_lc(r->slc, dmrShortLcCrc8(r->slc));
		return;
	}
	dmr_burst_t b;
	memset(&b, 0, sizeof(b));
	b.ts = (int8_t)r->slot;
	b.cc = r->cc;
	b.crc_ok = true;	// the modem's view; the engine checks the CRC of CSBK / MBC itself
	b.in_step = true;
	b.rssi_dbm = -85;
	if (r->kind == T3REC_VOICE) {
		b.kind = DMR_BURST_VOICE;
		b.voice_index = r->sync ? 0 : 1;
		b.sync = r->sync ? DMR_SYNC_BS : DMR_SYNC_NONE;
		b.len = 27;
		for (int f = 0; f < 3; f++) {
			memcpy(&b.payload[f * 9], dmr_ambe_silence, 9);
		}
	} else {
		b.kind = r->kind == T3REC_CSBK ? DMR_BURST_CSBK : r->kind == T3REC_MBC_H ? DMR_BURST_MBC_HEADER
											: DMR_BURST_MBC_CONT;
		b.sync = DMR_SYNC_BS;
		b.len = T3_CSBK_BYTES;
		memcpy(b.payload, r->d, T3_CSBK_BYTES);
	}
	sim_rx(&b);
}

int main(int argc, char **argv)
{
	const char *man_path = NULL;
	double min_recall = 1.0;
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--min-recall") && i + 1 < argc) {
			min_recall = atof(argv[++i]);
		} else if (argv[i][0] != '-' && man_path == NULL) {
			man_path = argv[i];
		} else {
			fprintf(stderr, "usage: %s MANIFEST [--min-recall R]\n", argv[0]);
			return 2;
		}
	}
	if (man_path == NULL) {
		man_path = getenv("RFOUNDRY_T3_SITE");
	}
	if (man_path == NULL) {
		fprintf(stderr, "usage: %s MANIFEST [--min-recall R]\n", argv[0]);
		return 2;
	}
	t3man_t m;
	if (!t3man_load(man_path, &m)) {
		return 2;
	}
	static t3recs_t recs;
	if (t3recs_load(&recs, m.tscc, m.tscc_hz) < 0 || (m.payload[0] && t3recs_load(&recs, m.payload, m.payload_hz) < 0)) {
		return 2;
	}
	t3recs_sort(&recs);
	char tpath[600];
	snprintf(tpath, sizeof(tpath), "%s/calls.tsv", m.dir);
	ntruth = t3truth_load(tpath, truth, TRUTH_MAX);
	if (recs.n == 0) {
		fprintf(stderr, "simcore: no records\n");
		return 2;
	}

	// The radio: booted, DMR on, the modem giving slot numbers only (the site's bursts are the records), then the
	// system staged as the debug link would stage it: listen only, ID 1, monitor, the manifest's TSCC and plan
	boot();
	dmr_start(true);
	sim.repeater = true;
	sim.ticks_only = true;
	int tx0 = hw.tx_calls, begins0 = sim.tx_begins;
	unsigned air0 = sim.air_count;
	radio_t3_setup_t *s = radio_t3_staged();
	radio_t3_reset(s);
	s->cfg.own_id = OWN_ID;
	s->cfg.auth.model = (uint8_t)m.model;
	s->cfg.auth.net = (uint16_t)m.net;
	s->cfg.auth.category = T3_PAR_A;
	s->cfg.plan.fixed = (t3_fixed_plan_t){ m.plan[0], (uint16_t)m.plan[1], (uint8_t)m.plan[2], m.plan[3] != 0, m.plan[4] };
	s->cfg.plan.learn = true;
	s->cfg.opts = T3_OPT_LISTEN_ONLY | T3_OPT_PRIVATE | T3_OPT_MONITOR | T3_OPT_NO_ROAM;
	s->cc = (uint8_t)m.cc;
	s->cfg.ctrl[0] = (t3_chan_t){ .lcn = m.tscc_lcn, .rx_hz = m.tscc_hz, .tx_hz = 0, .cc = (uint8_t)m.cc };
	s->cfg.nctrl = 1;
	s->chans[0] = s->cfg.ctrl[0];
	s->nchans = 1;
	radio_t3_fix(s);
	req(RREQ_T3, RADIO_T3_START);

	const uint32_t t0 = recs.r[0].t;
	const uint32_t base = now + 1000u;	// the radio's clock when the first record is due
	const uint32_t end = base + (recs.r[recs.n - 1].t - t0) + 3000u;
	uint32_t followed0 = radio_t3v.followed, first_camp = 0, delivered = 0, off_freq = 0;
	bool keyed = false;
	uint8_t st = radio_t3v.state;
	size_t i = 0;
	while (now < end) {
		run(5);
		keyed |= hw.keyed;
		for (; i < recs.n && base + (recs.r[i].t - t0) <= now; i++) {
			if (recs.r[i].hz == hw.rx_hz) {
				deliver(&recs.r[i]);
				delivered++;
			} else {
				off_freq++;
			}
		}
		if (radio_t3v.followed != followed0 && nfollows < FOLLOW_MAX) {
			followed0 = radio_t3v.followed;
			follow_t *f = &follows[nfollows++];
			f->t = now - base;
			f->dst = radio_t3v.call_dst;
			f->group = radio_t3v.call_group;
			f->hz = radio_t3v.rx_hz;
			f->slot = radio_t3v.slot;
		}
		if (radio_t3v.state != st) {
			st = radio_t3v.state;
			if (st == T3_CAMPED && first_camp == 0) {
				first_camp = now - base + 1u;
			}
		}
	}

	int nexp = 0, hit = 0, wrong = 0, dup = 0;
	for (int k = 0; k < nfollows; k++) {
		int j = match_truth(&follows[k]);
		if (j < 0 || !(truth[j].group || truth[j].dst == OWN_ID)) {
			wrong++;
			if (wrong <= 5) {
				printf("  false follow at %u ms: dst %u %s, %u Hz, slot %u\n", follows[k].t, follows[k].dst,
				       follows[k].group ? "group" : "individual", follows[k].hz, follows[k].slot);
			}
		} else if (truth_hit[j] || !truth[j].expect) {
			dup++;
		} else {
			truth_hit[j] = true;
		}
	}
	for (int k = 0; k < ntruth; k++) {
		nexp += truth[k].expect;
		hit += truth[k].expect && truth_hit[k];
	}
	double recall = nexp ? (double)hit / nexp : 1.0;
	int tx_calls = hw.tx_calls - tx0, begins = sim.tx_begins - begins0;
	unsigned air = sim.air_count - air0;

	printf("simcore (RFOUNDRY_LAB_NO_RF=%d, CONFIG_DMR_TRUNK_TX=%d): %zu records, %u heard on the tuned channel, %u not;"
	       " first camp %u ms\n", RFOUNDRY_LAB_NO_RF, CONFIG_DMR_TRUNK_TX, recs.n, delivered, off_freq,
	       first_camp ? first_camp - 1u : 0u);
	printf("simcore: radio view: grants %u, followed %u, returns %u, hunts %u, CRC bad %u, foreign %u, unmapped %u, sent %u,"
	       " CSC %s\n", radio_t3v.grants, radio_t3v.followed, radio_t3v.returns, radio_t3v.hunts, radio_t3v.crc_bad,
	       radio_t3v.foreign, radio_t3v.unmapped, radio_t3v.sent, radio_t3v.csc_valid ? "valid" : "not known");
	printf("simcore: truth: %d calls, %d to follow; followed %d (recall %.3f), %d false, %d repeated\n", ntruth, nexp, hit,
	       recall, wrong, dup);
	printf("simcore: transmit: board tx() %d, keyed %s, modem bursts %u, modem TX starts %d\n", tx_calls,
	       keyed ? "yes" : "no", air, begins);

	int bad = 0;
#define EXPECT(cond, ...)                                                                                              \
	do {                                                                                                           \
		if (!(cond)) {                                                                                         \
			printf("  FAIL: " __VA_ARGS__);                                                                \
			printf("\n");                                                                                  \
			bad++;                                                                                         \
		}                                                                                                      \
	} while (0)
	EXPECT(first_camp != 0, "never camped");
	EXPECT(ntruth > 0, "no ground truth (calls.tsv)");
	EXPECT(recall >= min_recall, "recall %.3f below %.3f", recall, min_recall);
	EXPECT(wrong == 0, "%d false follows", wrong);
	EXPECT(tx_calls == 0 && !keyed, "the board was asked to transmit");
	EXPECT(air == 0 && begins == 0, "the modem was given bursts to send");
	EXPECT(radio_t3v.sent == 0, "the engine sent %u CSBKs", radio_t3v.sent);
	EXPECT(failures == 0, "%d harness checks failed", failures);
	printf("simcore: %s\n", bad ? "FAILED" : "PASSED");
	return bad != 0;
}
