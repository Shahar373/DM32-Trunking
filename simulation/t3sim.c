// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// Runs RadioFoundry's Tier III mobile-station engine (upstream core/dmr/trunk/t3_ms, unmodified) on a site written by
// t3gen (or on an authorised recording with the same manifest format), as a listen-only radio with ID 1 following
// every talkgroup (monitor) and its own individual calls. Writes an event trace and compares what the engine followed
// with the site's ground truth (calls.tsv).
//
//   t3sim MANIFEST [--trace FILE] [--min-recall R] [--max-false N] [--max-hunts N] [--other-net] [--slice MS]
//
// The engine hears a channel's records only while it is tuned there, as a radio would. Between records the clock
// advances in --slice ms steps (default 20) so its timers run as on a radio.
// Checks (exit 1 if any fails):
//   - the engine never asks to send (listen-only): no SEND action at all
//   - recall: of the calls it should follow (calls.tsv expect=1), the share it followed (dst, channel and slot right,
//     started while the call was on) >= --min-recall (default 1.0)
//   - false follows: follows matching no call the radio may follow (a group call, or an individual call to ID 1)
//     <= --max-false (default 0)
//   - hunts <= --max-hunts (default: 1 + the number of TSCC silences longer than T_Nosig in the recording)
//   - --other-net: the radio is set for another network, so it must never camp and never follow
// Without calls.tsv next to the manifest (a real recording), only the send and hunt checks run.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dmr/trunk/t3_ms.h"
#include "t3rec.h"

#define OWN_ID		1u
#define TRUTH_MAX	32768
#define FOLLOW_MAX	65536

static t3truth_t truth[TRUTH_MAX];
static int ntruth;
static bool truth_hit[TRUTH_MAX];

typedef struct {
	uint32_t t, end;
	uint32_t dst, hz;
	uint8_t slot;
	bool group, emergency;
	int match;		// index into truth[], -1 none
} follow_t;

static follow_t follows[FOLLOW_MAX];
static int nfollows;
static FILE *trace;
static uint32_t sends, tunes, transitions[4][4];

static const char *state_name(t3_state_t s)
{
	return t3_state_name(s);
}

static void ev_state(uint32_t now, t3_state_t from, t3_state_t to)
{
	if (from < 4 && to < 4) {
		transitions[from][to]++;
	}
	if (trace) {
		fprintf(trace, "{\"t\": %u, \"ev\": \"state\", \"from\": \"%s\", \"to\": \"%s\"}\n", now, state_name(from),
			state_name(to));
	}
}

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

int main(int argc, char **argv)
{
	const char *man_path = NULL, *trace_path = NULL;
	double min_recall = 1.0;
	int max_false = 0, max_hunts = -1;
	bool other_net = false;
	uint32_t slice = 20;
	for (int i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "--trace") && i + 1 < argc) {
			trace_path = argv[++i];
		} else if (!strcmp(argv[i], "--min-recall") && i + 1 < argc) {
			min_recall = atof(argv[++i]);
		} else if (!strcmp(argv[i], "--max-false") && i + 1 < argc) {
			max_false = atoi(argv[++i]);
		} else if (!strcmp(argv[i], "--max-hunts") && i + 1 < argc) {
			max_hunts = atoi(argv[++i]);
		} else if (!strcmp(argv[i], "--slice") && i + 1 < argc) {
			slice = (uint32_t)atoi(argv[++i]);
		} else if (!strcmp(argv[i], "--other-net")) {
			other_net = true;
		} else if (argv[i][0] != '-' && man_path == NULL) {
			man_path = argv[i];
		} else {
			fprintf(stderr, "usage: %s MANIFEST [--trace FILE] [--min-recall R] [--max-false N] [--max-hunts N] "
					"[--other-net] [--slice MS]\n", argv[0]);
			return 2;
		}
	}
	if (man_path == NULL || slice == 0) {
		fprintf(stderr, "t3sim: a manifest is needed\n");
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
	if (recs.n == 0) {
		fprintf(stderr, "t3sim: no records\n");
		return 2;
	}
	t3recs_sort(&recs);
	char tp[600];
	snprintf(tp, sizeof(tp), "%s/calls.tsv", m.dir);
	ntruth = t3truth_load(tp, truth, TRUTH_MAX);
	if (trace_path != NULL && (trace = fopen(trace_path, "w")) == NULL) {
		perror(trace_path);
		return 2;
	}

	// TSCC silences longer than T_Nosig in the recording: each may cost a hunt
	uint32_t gaps = 0, last_c = 0;
	for (size_t i = 0; i < recs.n; i++) {
		if (recs.r[i].hz == m.tscc_hz) {
			gaps += last_c != 0 && recs.r[i].t - last_c > T3_NOSIG_MS;
			last_c = recs.r[i].t;
		}
	}
	if (max_hunts < 0) {
		max_hunts = (int)(1u + gaps);
	}

	static t3_ms_t ms;
	t3_cfg_t cfg;
	memset(&cfg, 0, sizeof(cfg));
	cfg.own_id = OWN_ID;
	cfg.auth.model = (uint8_t)m.model;
	cfg.auth.net = (uint16_t)(m.net + (other_net ? 1u : 0u));
	cfg.auth.category = T3_PAR_A;
	cfg.plan.fixed = (t3_fixed_plan_t){ m.plan[0], (uint16_t)m.plan[1], (uint8_t)m.plan[2], m.plan[3] != 0, m.plan[4] };
	cfg.plan.learn = true;
	cfg.ctrl[0] = (t3_chan_t){ .lcn = m.tscc_lcn, .rx_hz = m.tscc_hz, .tx_hz = 0, .cc = T3_CC_ANY };
	cfg.nctrl = 1;
	cfg.opts = T3_OPT_LISTEN_ONLY | T3_OPT_PRIVATE | T3_OPT_MONITOR | T3_OPT_NO_ROAM;

	uint32_t t0 = recs.r[0].t, now = 1000;
	uint32_t tuned = 0, camped_ms = 0, first_camp = 0;
	t3_ms_start(&ms, &cfg, now);
	t3_state_t st = ms.state;
	size_t i = 0;
	uint32_t end = 1000u + (recs.r[recs.n - 1].t - t0) + 3000u;
	while (now <= end) {
		// Records due by now, then the engine's actions
		for (; i < recs.n && 1000u + (recs.r[i].t - t0) <= now; i++) {
			const t3rec_t *r = &recs.r[i];
			if (r->hz != tuned) {
				continue;
			}
			switch (r->kind) {
			case T3REC_SLC:
				t3_ms_slc(&ms, now, r->slc);
				break;
			case T3REC_VOICE:
			case T3REC_VLC:
			case T3REC_TLC:		// the call's LC header and terminator: traffic on the slot, as voice
				t3_ms_activity(&ms, now, r->slot);
				t3_ms_call_burst(&ms, now, r->slot, r->cc);
				break;
			default:
				t3_ms_rx(&ms, now, r->slot, r->kind == T3REC_CSBK ? T3_DT_CSBK :
					 r->kind == T3REC_MBC_H ? T3_DT_MBC_HDR : T3_DT_MBC_CONT, r->cc, r->d);
				break;
			}
		}
		t3_act_t a;
		while (t3_ms_poll(&ms, now, &a)) {
			if (a.type == T3_ACT_TUNE) {
				tuned = a.chan.rx_hz;
				tunes++;
				if (trace) {
					fprintf(trace, "{\"t\": %u, \"ev\": \"tune\", \"hz\": %u, \"slot\": %u, \"payload\": %s}\n", now,
						a.chan.rx_hz, a.slot, a.payload ? "true" : "false");
				}
			} else if (a.type == T3_ACT_SEND) {
				sends++;
				if (trace) {
					fprintf(trace, "{\"t\": %u, \"ev\": \"SEND\", \"op\": %u}\n", now, a.burst[0] & 0x3Fu);
				}
			}
		}
		if (ms.state != st) {
			ev_state(now, st, ms.state);
			if (st == T3_FOLLOW && nfollows > 0) {
				follows[nfollows - 1].end = now;
			}
			if (ms.state == T3_FOLLOW && nfollows < FOLLOW_MAX) {
				follow_t *f = &follows[nfollows++];
				memset(f, 0, sizeof(*f));
				f->t = now - 1000u;	// ms from the first record: calls.tsv's clock (t3gen starts at 0)
				f->dst = ms.call.dst;
				f->hz = ms.call.chan.rx_hz;
				f->slot = ms.call.slot;
				f->group = ms.call.group;
				f->emergency = ms.call.emergency;
				f->match = -1;
				if (trace) {
					fprintf(trace, "{\"t\": %u, \"ev\": \"follow\", \"dst\": %u, \"group\": %s, \"hz\": %u, "
						"\"slot\": %u, \"emergency\": %s}\n", now, f->dst, f->group ? "true" : "false", f->hz,
						f->slot, f->emergency ? "true" : "false");
				}
			}
			if (ms.state == T3_CAMPED && first_camp == 0) {
				first_camp = now - 1000u;
			}
			st = ms.state;
		}
		if (st == T3_CAMPED || st == T3_FOLLOW) {
			camped_ms += slice;
		}
		now += slice;
	}

	// Compare with the ground truth
	int nexp = 0, hit = 0, wrong = 0, dup = 0, unreach = 0, unreach_hit = 0;
	uint32_t lat_max = 0;
	double lat_sum = 0;
	for (int k = 0; k < nfollows; k++) {
		follow_t *f = &follows[k];
		f->match = match_truth(f);
		// Not false: a call the radio may follow (a group call, or one to its ID), even if the truth does not demand it
		// (one granted only around a TSCC gap, which the radio may still catch after it camps again)
		if (f->match < 0 || !(truth[f->match].group || truth[f->match].dst == OWN_ID)) {
			wrong++;
			if (wrong <= 5) {
				printf("  false follow at %u ms: dst %u %s %u Hz slot %u\n", f->t, f->dst, f->group ? "group" : "individual",
				       f->hz, f->slot);
			}
		} else if (!truth[f->match].expect) {
			dup++;		// followed although not demanded: counted with the repeats
		} else if (truth_hit[f->match]) {
			dup++;		// the same call followed again (late entry after a return)
		} else {
			truth_hit[f->match] = true;
			uint32_t lat = f->t > truth[f->match].start ? f->t - truth[f->match].start : 0;
			lat_sum += lat;
			lat_max = lat > lat_max ? lat : lat_max;
		}
	}
	int missed_shown = 0;
	for (int k = 0; k < ntruth; k++) {
		nexp += truth[k].expect;
		hit += truth[k].expect && truth_hit[k];
		// A call none of whose grants reached the recording intact (lost, corrupted, another CRC mask): no radio can
		// follow it from the control channel. Counted apart, never hidden (research/27 section 1)
		bool none = truth[k].expect && truth[k].grants == 0;
		unreach += none;
		unreach_hit += none && truth_hit[k];
		if (truth[k].expect && !truth_hit[k] && missed_shown++ < 5) {
			printf("  missed: %u-%u ms dst %u %s %u Hz slot %u%s\n", truth[k].start, truth[k].end, truth[k].dst,
			       truth[k].group ? "group" : "individual", truth[k].hz, truth[k].slot,
			       none ? " (no grant of it reached the recording intact)" : "");
		}
	}
	double recall = nexp ? (double)hit / nexp : 1.0;
	int nreach = nexp - unreach, hreach = hit - unreach_hit;
	double recall_reach = nreach ? (double)hreach / nreach : 1.0;
	uint32_t span = recs.r[recs.n - 1].t - t0;
	bool ok = true;
	printf("t3sim: %zu records (%zu unreadable), %u s; camped after %u ms, camped or following %.1f %%\n", recs.n, recs.bad,
	       span / 1000u, first_camp, span ? 100.0 * camped_ms / (span + 3000u) : 0.0);
	printf("t3sim: engine: %u grants, %u followed, %u returns, %u hunts (%u T_Nosig gaps), %u CRC bad, %u foreign, "
	       "%u unmapped, %u learned, reg %s, %u sends\n", ms.st.grants, ms.st.followed, ms.st.returns, ms.st.hunts, gaps,
	       ms.st.crc_bad, ms.st.foreign, ms.st.unmapped, ms.st.learned, t3_reg_name(ms.reg), sends);
	if (ntruth > 0) {
		printf("t3sim: truth: %d calls, %d to follow; followed %d (recall %.3f), %d false, %d repeated; latency mean %.0f "
		       "max %u ms\n", ntruth, nexp, hit, recall, wrong, dup, hit ? lat_sum / hit : 0.0, lat_max);
		printf("t3sim: truth: %d of them with no intact grant on air (%d followed anyway); of the %d with one, followed "
		       "%d (recall %.4f)\n", unreach, unreach_hit, nreach, hreach, recall_reach);
	}
	printf("t3sim: transitions: hunt>camped %u, camped>follow %u, follow>camped %u, camped>hunt %u, follow>hunt %u\n",
	       transitions[T3_HUNT][T3_CAMPED], transitions[T3_CAMPED][T3_FOLLOW], transitions[T3_FOLLOW][T3_CAMPED],
	       transitions[T3_CAMPED][T3_HUNT], transitions[T3_FOLLOW][T3_HUNT]);
#define CHECK(c, ...) do { if (!(c)) { ok = false; printf("FAIL " __VA_ARGS__); printf("\n"); } } while (0)
	CHECK(sends == 0, "the listen-only engine asked to send %u times", sends);
	if (other_net) {
		CHECK(first_camp == 0 && nfollows == 0, "another network: camped at %u ms, %d follows", first_camp, nfollows);
	} else {
		CHECK(first_camp != 0, "never camped");
		CHECK((int)ms.st.hunts <= max_hunts, "%u hunts, at most %d", ms.st.hunts, max_hunts);
		if (ntruth > 0) {
			CHECK(recall >= min_recall, "recall %.3f below %.3f", recall, min_recall);
			CHECK(recall_reach >= min_recall, "recall over calls with an intact grant %.4f below %.3f", recall_reach,
			      min_recall);
			CHECK(wrong <= max_false, "%d false follows, at most %d", wrong, max_false);
		}
	}
	if (trace) {
		fprintf(trace, "{\"ev\": \"summary\", \"records\": %zu, \"follows\": %d, \"expected\": %d, \"hit\": %d, \"no_grant\": %d, \"false\": %d, "
			"\"hunts\": %u, \"crc_bad\": %u, \"sends\": %u, \"pass\": %s}\n", recs.n, nfollows, nexp, hit, unreach, wrong,
			ms.st.hunts, ms.st.crc_bad, sends, ok ? "true" : "false");
		fclose(trace);
	}
	free(recs.r);
	printf("t3sim: %s\n", ok ? "PASS" : "FAIL");
	return ok ? 0 : 1;
}
