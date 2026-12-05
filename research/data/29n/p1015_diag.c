// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// See p1015_diag.h. Uses the overlay's BPTC decoder (core/dmr/fec/dmrFec.c), the one the radio runs.
#include <string.h>
#include "dmr/fec/dmrFec.h"
#include "p1015_diag.h"

#define RTI_SAVE_SOFT_FINISH	(1u << 18)	// modem-hrc7000.md 2.7

static const uint16_t kind_mask[P15_KINDS] = { 0xA5A5u, 0xAAAAu, 0xCCCCu };	// TS 102 361-1 B.3.12

static int bit_of(int i) { return i < 98 ? i : i + 68; }

static uint16_t crc_ccitt(const uint8_t *d, uint16_t mask)
{
	uint16_t crc = 0;
	for (int i = 0; i < 10; i++) {
		crc ^= (uint16_t)(d[i] << 8);
		for (int k = 0; k < 8; k++) {
			crc = (uint16_t)((crc & 0x8000u) ? ((unsigned)crc << 1) ^ 0x1021u : (unsigned)crc << 1);
		}
	}
	return (uint16_t)(crc ^ 0xFFFFu ^ mask);
}

static void hard_burst(const int8_t *v, uint8_t *burst)
{
	memset(burst, 0, DMR_FEC_BURST_BYTES);
	for (int i = 0; i < P15_SOFT_BITS; i++) {
		if (v[i] > 0) {
			int b = bit_of(i);
			burst[b / 8] |= (uint8_t)(0x80u >> (b % 8));
		}
	}
}

// Info-bit distance between a hard burst and payload's codeword with reserved bits r
static int dist_to(const uint8_t *hard, const uint8_t *payload, uint8_t r)
{
	uint8_t cw[DMR_FEC_BURST_BYTES];
	memset(cw, 0, sizeof cw);
	dmrFecBptcEncodeR(payload, r, cw);
	int d = 0;
	for (int i = 0; i < P15_SOFT_BITS; i++) {
		int b = bit_of(i);
		d += ((hard[b / 8] ^ cw[b / 8]) >> (7 - b % 8)) & 1u;
	}
	return d;
}

void p15_init(p15_diag_t *d)
{
	memset(d, 0, sizeof *d);
	d->conf_max = P15_CONF_MAX;
}

static p15_ctx_t *ctx(p15_diag_t *d, uint8_t freq, uint8_t slot, uint8_t kind)
{
	for (uint8_t i = 0; i < d->ctxs; i++) {
		p15_ctx_t *c = &d->c[i];
		if (c->freq == freq && c->slot == slot && c->kind == kind) {
			return c;
		}
	}
	if (d->ctxs == P15_CTX) {
		return NULL;
	}
	p15_ctx_t *c = &d->c[d->ctxs++];
	memset(c, 0, sizeof *c);
	c->freq = freq;
	c->slot = slot;
	c->kind = kind;
	return c;
}

static p15_group_t *group(p15_diag_t *d, uint8_t freq, uint8_t slot, uint8_t kind, uint8_t fid)
{
	for (uint8_t i = 0; i < d->groups; i++) {
		p15_group_t *g = &d->g[i];
		if (g->freq == freq && g->slot == slot && g->kind == kind && g->fid == fid) {
			return g;
		}
	}
	if (d->groups == P15_GROUPS) {
		return NULL;
	}
	p15_group_t *g = &d->g[d->groups++];
	memset(g, 0, sizeof *g);
	g->freq = freq;
	g->slot = slot;
	g->kind = kind;
	g->fid = fid;
	return g;
}

static void residual(p15_group_t *g, uint16_t res)
{
	g->res_same_grp += g->have_last && g->last_res == res;
	g->last_res = res;
	g->have_last = true;
	for (uint8_t i = 0; i < g->res_used; i++) {
		if (g->res_val[i] == res) {
			g->res_cnt[i]++;
			return;
		}
	}
	if (g->res_used < P15_RES_TRACK) {
		g->res_val[g->res_used] = res;
		g->res_cnt[g->res_used++] = 1;
	} else {
		g->res_untracked++;
	}
}

void p15_burst(p15_diag_t *d, uint8_t freq, uint8_t slot, uint8_t kind, bool have_rti, uint32_t rti, const int8_t *soft,
	       const uint8_t *chip, p15_burst_t *out)
{
	p15_burst_t m;
	memset(&m, 0, sizeof m);
	d->bursts++;
	if (kind >= P15_KINDS) {
		d->other_kind++;
		if (out != NULL) {
			*out = m;
		}
		return;
	}
	uint8_t hard[DMR_FEC_BURST_BYTES], dec[DMR_FEC_BPTC_PAYLOAD_BYTES], r = 0;
	hard_burst(soft, hard);
	m.corrections = dmrFecBptcDecodeR(hard, dec, &r);
	m.cw_dist = dist_to(hard, dec, r);
	m.chip_dist = dist_to(hard, chip, r);
	m.b18 = !have_rti ? P15_B18_UNKNOWN : (rti & RTI_SAVE_SOFT_FINISH) ? P15_B18_SET : P15_B18_CLEAR;
	bool agree = m.chip_dist <= P15_CHIP_AGREE;
	// Verified: the chip agreement holds and b18, where read, says stored. Without b18 the agreement alone is not
	// verification: a stale tap that holds the same message as the new burst agrees too (harmless for the combining,
	// but the burst's own noise is then not what is measured)
	m.fresh_verified = agree && m.b18 == P15_B18_SET;
	uint16_t got = (uint16_t)((chip[10] << 8) | chip[11]);
	uint16_t want = crc_ccitt(chip, kind_mask[kind]);
	m.crc_ok = got == want;
	m.confident = m.fresh_verified && m.corrections >= 0 && m.corrections <= d->conf_max &&
		      m.chip_dist == m.cw_dist;	// the chip's codeword is the software decode's
	p15_ctx_t *c = ctx(d, freq, slot, kind);
	if (c == NULL) {
		d->ctx_overflow++;
	} else {
		c->n++;
		c->crc_bad += !m.crc_ok;
		c->b18_clear += m.b18 == P15_B18_CLEAR;
		c->chip_disagree += !agree;
		if (m.fresh_verified) {
			c->fresh_ok++;
			if (m.corrections < 0) {
				c->hist[P15_HIST - 1]++;
			} else {
				int k = m.corrections;
				c->hist[k == 0 ? 0 : k <= 2 ? 1 : k <= 8 ? 2 : k <= 20 ? 3 : 4]++;
				c->corr_sum += (uint32_t)k;
				c->corr_ne_dist += k != m.cw_dist;
			}
		} else {
			c->unverified++;
		}
		c->conf += m.confident;
		c->conf_bad += m.confident && !m.crc_ok;
	}
	if (!m.crc_ok) {
		uint16_t res = (uint16_t)(got ^ want);
		d->crc_bad++;
		d->res_same_global += d->have_last_global && d->last_res_global == res;
		d->last_res_global = res;
		d->have_last_global = true;
		if (m.confident) {
			p15_group_t *g = group(d, freq, slot, kind, chip[1]);
			if (g == NULL) {
				d->grp_overflow++;
			} else {
				g->fail++;
				residual(g, res);
			}
		}
	}
	if (out != NULL) {
		*out = m;
	}
}

void p15_signatures(const p15_diag_t *d, p15_group_sig_t *out)
{
	uint16_t sig_val[P15_SIGS];
	uint8_t sigs = 0;
	for (uint8_t i = 0; i < d->groups; i++) {
		const p15_group_t *g = &d->g[i];
		p15_group_sig_t *o = &out[i];
		memset(o, 0, sizeof *o);
		o->distinct = (uint8_t)(g->res_used + (g->res_untracked != 0));
		if (g->res_used == 0) {
			continue;
		}
		uint8_t best = 0;
		for (uint8_t k = 1; k < g->res_used; k++) {
			if (g->res_cnt[k] > g->res_cnt[best]) {
				best = k;
			}
		}
		o->dom = g->res_cnt[best];
		uint16_t v = g->res_val[best];
		uint8_t s = 0;
		while (s < sigs && sig_val[s] != v) {
			s++;
		}
		if (s == sigs && sigs < P15_SIGS) {
			sig_val[sigs++] = v;
		}
		o->sig = s < P15_SIGS ? (uint8_t)(s + 1) : 0xFFu;
	}
}
