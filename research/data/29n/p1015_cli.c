// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * Phase 10.15: p1015_diag over a record stream (p1015_gen.py), on the host. Prints counts only: no payload, no
 * residual value. Ground truth, where the generator gave it, is evaluated apart (Q lines); the radio has none.
 *
 *   p1015_cli [-b] [-c N] < records
 *     -c N confident: at most N corrections (default P15_CONF_MAX)
 *     -b   also one line per burst: B idx freq slot kind corrections cw_dist chip_dist crc_ok b18 verified confident
 *
 * Record (230 octets): version 1, freq, slot, kind (0 CSBK, 1 MBC header, 2 data header, 0xFF other), RX_TYPE_INFO
 * (4, little endian), have_rti, truth flags (b0 truth given, b1 the tap really holds this burst), the chip's 12 octets,
 * the 12 octets sent, 196 soft values (int8, positive for a 1).
 *
 * Output lines (tab separated):
 *   C  freq slot kind n crc_bad fresh_ok b18_clear chip_disagree unverified h0 h1-2 h3-8 h9-20 h21+ hfail corr_sum
 *      corr_ne_dist conf conf_bad
 *   G  freq slot kind fid fail sig dom distinct res_same_grp        (confident failures only)
 *   T  bursts crc_bad res_same_global ctxs groups ctx_overflow grp_overflow other_kind
 *   Q  truth: content_right content_wrong_crc_ok tap_stale tap_stale_verified tap_fresh_unverified
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "p1015_diag.h"

#define REC	230

int main(int argc, char **argv)
{
	static p15_diag_t d;
	p15_init(&d);
	bool per_burst = false;
	for (int i = 1; i < argc; i++) {
		if (strcmp(argv[i], "-b") == 0) {
			per_burst = true;
		} else if (strcmp(argv[i], "-c") == 0 && i + 1 < argc) {
			d.conf_max = (uint8_t)atoi(argv[++i]);
		} else {
			fprintf(stderr, "usage: p1015_cli [-b] [-c N] < records\n");
			return 2;
		}
	}
	uint8_t rec[REC];
	uint32_t idx = 0, truth = 0, right = 0, wrong_ok = 0, stale = 0, stale_ver = 0, fresh_unver = 0;
	while (fread(rec, 1, REC, stdin) == REC) {
		if (rec[0] != 1) {
			fprintf(stderr, "record %u: version %u\n", idx, rec[0]);
			return 2;
		}
		uint32_t rti = (uint32_t)rec[4] | (uint32_t)rec[5] << 8 | (uint32_t)rec[6] << 16 | (uint32_t)rec[7] << 24;
		p15_burst_t m;
		p15_burst(&d, rec[1], rec[2], rec[3], rec[8] != 0, rti, (const int8_t *)(rec + 34), rec + 10, &m);
		if (rec[9] & 1u) {
			truth++;
			bool same = memcmp(rec + 10, rec + 22, 12) == 0;
			right += same;
			wrong_ok += !same && m.crc_ok;
			bool fresh = (rec[9] & 2u) != 0;
			stale += !fresh;
			stale_ver += !fresh && m.fresh_verified;
			fresh_unver += fresh && !m.fresh_verified;
		}
		if (per_burst) {
			printf("B\t%u\t%u\t%u\t%u\t%d\t%d\t%d\t%d\t%u\t%d\t%d\n", idx, rec[1], rec[2], rec[3], m.corrections, m.cw_dist,
			       m.chip_dist, m.crc_ok, m.b18, m.fresh_verified, m.confident);
		}
		idx++;
	}
	for (uint8_t i = 0; i < d.ctxs; i++) {
		const p15_ctx_t *c = &d.c[i];
		printf("C\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u", c->freq, c->slot, c->kind, c->n, c->crc_bad, c->fresh_ok,
		       c->b18_clear, c->chip_disagree, c->unverified);
		for (int k = 0; k < P15_HIST; k++) {
			printf("\t%u", c->hist[k]);
		}
		printf("\t%u\t%u\t%u\t%u\n", c->corr_sum, c->corr_ne_dist, c->conf, c->conf_bad);
	}
	p15_group_sig_t sig[P15_GROUPS];
	p15_signatures(&d, sig);
	for (uint8_t i = 0; i < d.groups; i++) {
		const p15_group_t *g = &d.g[i];
		printf("G\t%u\t%u\t%u\t0x%02X\t%u\t%u\t%u\t%u\t%u\n", g->freq, g->slot, g->kind, g->fid, g->fail, sig[i].sig,
		       sig[i].dom, sig[i].distinct, g->res_same_grp);
	}
	printf("T\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\n", d.bursts, d.crc_bad, d.res_same_global, d.ctxs, d.groups, d.ctx_overflow,
	       d.grp_overflow, d.other_kind);
	if (truth != 0) {
		printf("Q\t%u\t%u\t%u\t%u\t%u\n", right, wrong_ok, stale, stale_ver, fresh_unver);
	}
	return 0;
}
