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
//   simCore... MANIFEST [--min-recall R] [--min-voice V] [--min-late N]
//
// Built from the RX-only overlay tree (tests/simcore/simcore.mk) as:
//   simCoreLab       RFOUNDRY_LAB_NO_RF=1, CONFIG_DMR_TRUNK_TX=0: the lab RX-only image's settings
//   simCoreDefault   the patch switched off and Tier III transmit built in: the upstream default
// Checks (exit 1 if any fails): camped on the TSCC; recall of the calls the radio should follow >= --min-recall
// (default 1.0); no follow of a call it may not follow; and nothing transmitted: no board tx() call, never keyed, no
// burst handed to the modem, no modem TX start, no CSBK the engine sent.
// The end-to-end phases (Phase 8): the receiver's tuning is followed as a timeline of visits away from the TSCC. Each
// call followed must have a visit to its own channel (the retune) and an end back on the TSCC (the return), and every
// visit must end on the TSCC. A call on the channel the site recorded must also have voice frames decoded during its
// visit (the fake codec counts them: voice delivered through the call layer and the voice stream to the vocoder, not
// sound), and the frames decoded over all of them at least --min-voice (default 0.85) of a frame per 20 ms of call:
// what is short of 1 is the late entry, the retune, the stream's priming and the bursts the impairments took. The
// latencies of the retune (from the call's start) and of the return (from its end) are reported.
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

// A visit of the receiver away from the TSCC: from the retune to the return
#define VISIT_MAX	65536
typedef struct {
	uint32_t from, to;	// ms from the first record; to 0: not back by the end
	uint32_t hz;
	uint32_t frames;	// voice frames the vocoder decoded meanwhile
} visit_t;
static visit_t visits[VISIT_MAX];
static int nvisits;
static uint32_t decoded;	// every voice frame the fake vocoder was given
static void count_frame(const uint8_t *bits) { (void)bits; decoded++; }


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

// The call's voice LC comes over the simulated air (Phase 9, research/28 §6): t3gen writes the voice LC headers (VLC),
// the embedded LC fragments of voice B-E with their LCSS, and the terminator (TLC), and nothing of the ground truth
// reaches the radio. This stands in for the modem (the HR_C7000 reports a header or terminator with its 12 info
// octets, and the embedded LC complete, checked, on voice F: docs/spec/dmr-modem.md): the fragments are reassembled
// here with core's own dmr_emb_rx_push, per slot, and the LC given with the next burst F. A lost fragment loses that
// superframe's LC, as on air.
static dmr_emb_rx_t emb_rx[3];
static uint8_t emb_lc[3][DMR_LC_BYTES];
static bool emb_ready[3];
static unsigned lc_headers, lc_terms, lc_embedded;	// what the radio was given of each

// One record as the modem reports it; t: ms from the first record
static void deliver(const t3rec_t *r, uint32_t t)
{
	(void)t;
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
		// A to F in turn from the superframe's first burst (the record only marks that one), per slot
		static uint8_t idx[3];
		uint8_t sl = r->slot <= 2 ? r->slot : 0;
		idx[sl] = r->sync ? 0 : (uint8_t)(idx[sl] < 5 ? idx[sl] + 1 : 5);
		b.voice_index = idx[sl];
		b.sync = r->sync ? DMR_SYNC_BS : DMR_SYNC_NONE;
		if (r->sync) {
			dmr_emb_rx_reset(&emb_rx[sl]);	// burst A: no EMB; a superframe starts
			emb_ready[sl] = false;
		} else if (r->emb) {
			emb_ready[sl] = dmr_emb_rx_push(&emb_rx[sl], r->e, r->lcss, emb_lc[sl]);
		} else if (emb_ready[sl] && b.voice_index == 5) {
			b.lc_valid = true;	// F: the superframe's embedded LC, complete and checked
			memcpy(b.lc, emb_lc[sl], DMR_LC_BYTES);
			emb_ready[sl] = false;
			lc_embedded++;
		}
		b.len = 27;
		for (int f = 0; f < 3; f++) {
			memcpy(&b.payload[f * 9], dmr_ambe_silence, 9);
		}
	} else if (r->kind == T3REC_VLC || r->kind == T3REC_TLC) {
		// the 12 info octets as the modem reports them; the call layer checks the RS parity itself
		b.kind = r->kind == T3REC_VLC ? DMR_BURST_VOICE_LC_HEADER : DMR_BURST_TERMINATOR_LC;
		b.sync = DMR_SYNC_BS;
		b.len = DMR_LC_FULL_BYTES;
		memcpy(b.payload, r->d, DMR_LC_FULL_BYTES);
		r->kind == T3REC_VLC ? lc_headers++ : lc_terms++;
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
	double min_recall = 1.0, min_voice = 0.85;
	unsigned min_late = 0;	// calls the DMR call layer must have started from the embedded LC (no header heard)
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--min-recall") && i + 1 < argc) {
			min_recall = atof(argv[++i]);
		} else if (!strcmp(argv[i], "--min-voice") && i + 1 < argc) {
			min_voice = atof(argv[++i]);
		} else if (!strcmp(argv[i], "--min-late") && i + 1 < argc) {
			min_late = (unsigned)atoi(argv[++i]);
		} else if (argv[i][0] != '-' && man_path == NULL) {
			man_path = argv[i];
		} else {
			fprintf(stderr, "usage: %s MANIFEST [--min-recall R] [--min-voice V] [--min-late N]\n", argv[0]);
			return 2;
		}
	}
	if (man_path == NULL) {
		man_path = getenv("RFOUNDRY_T3_SITE");
	}
	if (man_path == NULL) {
		fprintf(stderr, "usage: %s MANIFEST [--min-recall R] [--min-voice V] [--min-late N]\n", argv[0]);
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
	dmr_start(true);		// with the codec (the codec-enabled image): voice goes to the vocoder
	v_decode_hook = count_frame;
	aud.feed = true;		// the audio driver's 20 ms blocks drive the decoder, as on the radio (after the start,
					// which clears the fake audio)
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
	uint32_t tuned = hw.rx_hz;
	visit_t *cur = NULL;
	size_t i = 0;
	while (now < end) {
		run(5);
		keyed |= hw.keyed;
		for (; i < recs.n && base + (recs.r[i].t - t0) <= now; i++) {
			if (recs.r[i].hz == hw.rx_hz) {
				deliver(&recs.r[i], recs.r[i].t - t0);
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
		if (hw.rx_hz != tuned) {
			tuned = hw.rx_hz;
			if (cur != NULL && tuned != cur->hz) {
				cur->to = now - base;	// back on the TSCC, or straight on to another channel
				cur->frames = decoded - cur->frames;
				cur = NULL;
			}
			if (first_camp != 0 && tuned != m.tscc_hz && tuned != 0 && nvisits < VISIT_MAX) {
				cur = &visits[nvisits++];
				cur->from = now - base;
				cur->to = 0;
				cur->hz = tuned;
				cur->frames = decoded;
			}
		}
		if (radio_t3v.state != st) {
			st = radio_t3v.state;
			if (st == T3_CAMPED && first_camp == 0) {
				first_camp = now - base + 1u;
			}
		}
	}

	if (cur != NULL) {
		cur->frames = decoded - cur->frames;	// still away at the end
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

	// The phases of each call followed: its visit, voice in it, the return
	int no_visit = 0, no_voice = 0, no_return = 0, stuck = 0, phased = 0, recorded = 0;
	uint64_t want_frames = 0, got_frames = 0;
	uint64_t tune_sum = 0, back_sum = 0;
	uint32_t tune_max = 0, back_max = 0;
	int nback = 0;
	for (int k = 0; k < ntruth; k++) {
		if (!truth_hit[k]) {
			continue;
		}
		const t3truth_t *c = &truth[k];
		const visit_t *v = NULL;
		for (int j = 0; j < nvisits && v == NULL; j++) {
			if (visits[j].hz == c->hz && visits[j].from + 100u >= c->start && visits[j].from <= c->end + 1500u) {
				v = &visits[j];
			}
		}
		if (v == NULL) {
			no_visit++;
			continue;
		}
		uint32_t tune = v->from > c->start ? v->from - c->start : 0;
		tune_sum += tune;
		tune_max = tune > tune_max ? tune : tune_max;
		// Voice can reach the vocoder only on a channel the site recorded (the manifest's payload channel)
		bool rec = m.payload[0] && c->hz == m.payload_hz;
		recorded += rec;
		if (rec) {
			want_frames += (c->end - c->start) / 20u;	// a frame each 20 ms of the call
			got_frames += v->frames;
		}
		if (rec && v->frames == 0) {
			no_voice++;
		}
		if (v->to == 0) {
			no_return++;
			continue;
		}
		uint32_t back = v->to > c->end ? v->to - c->end : 0;
		back_sum += back;
		back_max = back > back_max ? back : back_max;
		nback++;
		phased += rec && v->frames != 0;
	}
	if (getenv("SIMCORE_VISITS") != NULL) {
		for (int j = 0; j < nvisits; j++) {
			printf("  visit %u-%u ms on %u Hz: %u frames\n", visits[j].from, visits[j].to, visits[j].hz, visits[j].frames);
		}
	}
	const uint32_t last_t = recs.r[recs.n - 1].t - t0;
	for (int j = 0; j < nvisits; j++) {
		// a visit that never came back, other than one still running when the records ran out
		stuck += visits[j].to == 0 && visits[j].from + 8000u < last_t;
	}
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
	printf("simcore: phases: %d visits away from the TSCC; of the %d calls followed, %d on the recorded payload channel,"
	       " %d of them retuned, voice and back (%d no visit, %d no voice frames, %d not back); retune mean %u max %u ms"
	       " after the call's start, return mean %u max %u ms after its end; %u voice frames decoded (LC over the air:"
	       " %u headers, %u embedded, %u terminators heard; none injected), %.0f%% of the recorded calls' length; %d visits never back\n", nvisits, hit, recorded, phased,
	       no_visit, no_voice, no_return, hit - no_visit ? (unsigned)(tune_sum / (unsigned)(hit - no_visit)) : 0u,
	       tune_max, nback ? (unsigned)(back_sum / (unsigned)nback) : 0u, back_max, decoded, lc_headers,
	       lc_embedded, lc_terms,
	       want_frames ? 100.0 * (double)got_frames / (double)want_frames : 0.0, stuck);
	dmr_call_stats_t cs;
	dmr_call_get_stats(&cs);
	printf("simcore: DMR call layer: %u calls heard (%u by late entry from the embedded LC), %u played, %u ended by a"
	       " terminator, %u voice bursts to the vocoder; audio starts %d\n", (unsigned)cs.rx_calls,
	       (unsigned)cs.rx_late_entries, (unsigned)cs.rx_calls_played, (unsigned)cs.rx_end_term,
	       (unsigned)cs.rx_voice_bursts, aud.starts);
	ambe_voice_stats_t vs;
	ambeVoiceGetStats(&vs);
	printf("simcore: voice stream: %u frames in, %u bad, %u overflows; %u calls played, %u frames decoded, %u concealed, audio %s (%d stops)\n", (unsigned)vs.rx_in, (unsigned)vs.rx_bad, (unsigned)vs.rx_overflows,
	       (unsigned)vs.rx_calls, (unsigned)vs.rx_frames, (unsigned)vs.rx_concealed, aud.started ? "on" : "off", aud.stops);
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
	EXPECT(no_visit == 0, "%d calls followed with no retune to their channel", no_visit);
	EXPECT(no_return == 0 && stuck == 0, "%d calls not back on the TSCC, %d visits stuck", no_return, stuck);
	EXPECT(no_voice == 0 && phased == recorded, "%d of %d recorded calls with retune, voice and return", phased, recorded);
	EXPECT(!m.payload[0] || recorded > 0, "no call followed on the recorded payload channel");
	EXPECT(cs.rx_late_entries >= min_late, "%u calls started by late entry, fewer than %u", (unsigned)cs.rx_late_entries,
	       min_late);
	EXPECT(!m.payload[0] || recorded == 0 || lc_headers + lc_embedded > 0,
	       "calls followed on the payload channel, but no voice LC heard there (a site without VLC or embedded LC)");
	EXPECT(want_frames == 0 || (double)got_frames / (double)want_frames >= min_voice, "voice frames %.3f of the"
	       " recorded calls' length, below %.3f", want_frames ? (double)got_frames / (double)want_frames : 0.0, min_voice);
	EXPECT(tx_calls == 0 && !keyed, "the board was asked to transmit");
	EXPECT(air == 0 && begins == 0, "the modem was given bursts to send");
	EXPECT(radio_t3v.sent == 0, "the engine sent %u CSBKs", radio_t3v.sent);
	EXPECT(failures == 0, "%d harness checks failed", failures);
	printf("simcore: %s\n", bad ? "FAILED" : "PASSED");
	return bad != 0;
}
