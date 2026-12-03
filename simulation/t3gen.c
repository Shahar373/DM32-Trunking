// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// Synthetic DMR Tier III site: writes a control channel (TSCC) recording, a payload channel recording, a recording of
// a conventional channel that is not Tier III, and a manifest, in the format of RadioFoundry's off-air replay test
// (upstream/RadioFoundry/tests/host/t3ReplayTest.c, one JSON object per line). Every PDU is built here from the
// standard's layouts with the engine's own encoders (core/dmr/trunk/t3_pdu), so nothing comes from a real system: no
// identities, no frequencies, no keys. The frequencies sit in 450-451 MHz with a 5 MHz split and are made up.
//
//   t3gen OUTDIR [SEED] [SECONDS]        default seed 1, 180 s
//
// The site: one TSCC on LCN 1 (Aloha or a grant on slot 1 every 60 ms, C_SYS_Parms every 240 ms with the common slot
// counter), registration not required, talkgroup calls granted on LCNs 2 and 3, the grants repeated for late entry
// while each call lasts, voice on the granted slot of LCN 2 (the recorded payload channel), and a P_CLEAR at the end
// of each call there. Same seed, same files.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dmr/trunk/t3_ms.h"

#define TSCC_LCN	1u
#define PAYLOAD_LCN	2u
#define OTHER_LCN	3u
#define CC		5u
#define MODEL		T3_MODEL_SMALL
#define NET		21u
#define SITE		3u
#define NRAND		6u
#define BACKOFF		6u
#define ALOHA_VER	2u
#define NEG_HZ		446000000u	// the conventional channel: not on the plan

static const t3_fixed_plan_t plan = { 455000000u, 1, 3, false, 5000000u };	// MS Rx 450.000 + (CHAN-1) x 12.5 kHz
static const uint32_t tgs[] = { 9001001u, 9001002u, 9001003u };	// made-up talkgroups
#define NTG	(sizeof(tgs) / sizeof(tgs[0]))

static uint32_t seed;
static uint32_t rnd(uint32_t n)
{
	seed = seed * 1103515245u + 12345u;
	return (seed >> 16) % n;
}

static void stamp(char *out, size_t n, uint32_t ms)	// ISO 8601 on a fixed made-up day
{
	snprintf(out, n, "2026-01-01T%02u:%02u:%02u.%03u", ms / 3600000u, ms / 60000u % 60u, ms / 1000u % 60u, ms % 1000u);
}

static void burst(FILE *f, uint32_t ms, const char *dt, uint8_t slot, uint8_t cc, const uint8_t *d)
{
	char t[40];
	stamp(t, sizeof(t), ms);
	fprintf(f, "{\"k\": \"b\", \"dt\": \"%s\", \"slot\": %u, \"cc\": %u", dt, slot, cc);
	if (d != NULL) {
		fprintf(f, ", \"d\": \"");
		for (int i = 0; i < T3_CSBK_BYTES; i++) {
			fprintf(f, "%02x", d[i]);
		}
		fprintf(f, "\"");
	}
	fprintf(f, ", \"t\": \"%s\", \"synthetic\": true}\n", t);
}

static void slc(FILE *f, uint32_t ms, uint32_t raw)
{
	char t[40];
	stamp(t, sizeof(t), ms);
	fprintf(f, "{\"k\": \"slc\", \"ok\": true, \"raw\": \"%07x\", \"t\": \"%s\", \"synthetic\": true}\n", raw, t);
}

static void csbk(FILE *f, uint32_t ms, uint8_t slot, const t3_csbk_t *p)
{
	uint8_t d[T3_CSBK_BYTES];
	if (!t3_csbk_build(p, T3_CRC_MASK_CSBK, d)) {
		fprintf(stderr, "t3gen: cannot build opcode %u\n", p->op);
		exit(2);
	}
	burst(f, ms, "CSBK", slot, CC, d);
}

typedef struct {
	uint32_t start, end;	// ms
	uint16_t lcn;
	uint8_t slot;
	uint32_t tg, src;
} call_t;

#define CALLS_MAX 256
static call_t calls[CALLS_MAX];
static int ncalls;

static FILE *open_out(const char *dir, const char *name)
{
	char p[1024];
	snprintf(p, sizeof(p), "%s/%s", dir, name);
	FILE *f = fopen(p, "w");
	if (f == NULL) {
		perror(p);
		exit(2);
	}
	return f;
}

int main(int argc, char **argv)
{
	if (argc < 2) {
		fprintf(stderr, "usage: %s OUTDIR [SEED] [SECONDS]\n", argv[0]);
		return 2;
	}
	const char *dir = argv[1];
	seed = argc > 2 ? (uint32_t)strtoul(argv[2], NULL, 0) : 1u;
	uint32_t span = (argc > 3 ? (uint32_t)strtoul(argv[3], NULL, 0) : 180u) * 1000u;
	t3_chan_t tscc, pay, other;
	if (!t3_fixed_lookup(&plan, TSCC_LCN, &tscc) || !t3_fixed_lookup(&plan, PAYLOAD_LCN, &pay) ||
	    !t3_fixed_lookup(&plan, OTHER_LCN, &other)) {
		fprintf(stderr, "t3gen: plan lookup failed\n");
		return 2;
	}
	t3_syscode_t sc = { MODEL, NET, SITE, T3_PAR_AB };
	uint16_t syscode = t3_syscode_join(&sc);

	// The calls: one every 5-8 s, 3-6 s of voice, alternating the two payload channels; the payload channel's calls
	// run past TV_Inactive so the engine keeps them by their voice
	for (uint32_t t = 2000; t + 9000 < span && ncalls < CALLS_MAX; ncalls++) {
		call_t *c = &calls[ncalls];
		c->start = t / 60u * 60u;	// on a TSCC frame
		c->end = (c->start + 3000u + rnd(3000)) / 60u * 60u;
		c->lcn = (uint16_t)((ncalls & 1) ? OTHER_LCN : PAYLOAD_LCN);
		c->slot = (uint8_t)(1u + rnd(2));
		c->tg = tgs[rnd(NTG)];
		c->src = 9100000u + rnd(1000);
		t = c->end + 2000u + rnd(3000);
	}

	// The control channel: slot 1 every 60 ms (a grant for a call that is on, every 1 s from its start, otherwise an
	// Aloha), the short LC every 240 ms, the common slot counter one step per 60 ms frame (9 bits)
	FILE *f = open_out(dir, "tscc.jsonl");
	for (uint32_t t = 0, frame = 0; t < span; t += 60, frame++) {
		const call_t *g = NULL;
		for (int i = 0; i < ncalls; i++) {
			if (t >= calls[i].start && t < calls[i].end && (t - calls[i].start) % 1020u == 0) {
				g = &calls[i];
			}
		}
		t3_csbk_t p = { .lb = true };
		if (g != NULL) {
			p.op = T3_OP_TV_GRANT;
			p.u.grant.lpcn = g->lcn;
			p.u.grant.slot = g->slot;
			p.u.grant.late_entry = t != g->start;
			p.u.grant.dst = g->tg;
			p.u.grant.src = g->src;
		} else {
			p.op = T3_OP_C_ALOHA;
			p.u.aloha.version = ALOHA_VER;
			p.u.aloha.nrand_wait = NRAND;
			p.u.aloha.backoff = BACKOFF;
			p.u.aloha.reg = false;
			p.u.aloha.syscode = syscode;
		}
		csbk(f, t, 1, &p);
		if (frame % 4 == 0) {
			t3_sysparms_t s = { .control = true, .model = MODEL, .flag = false, .csc = (uint16_t)(frame & 0x1FFu) };
			s.netsite = (uint16_t)((NET << t3_site_bits(MODEL)) | SITE);
			slc(f, t, t3_sysparms_build(&s));
		}
	}
	fclose(f);

	// The payload channel LCN 2: voice on the call's slot every 60 ms (a superframe's first burst marked VOICE_A), then
	// a P_CLEAR back to the TSCC on that slot
	f = open_out(dir, "payload.jsonl");
	for (int i = 0; i < ncalls; i++) {
		const call_t *c = &calls[i];
		if (c->lcn != PAYLOAD_LCN) {
			continue;
		}
		uint32_t t = c->start + 120u, n = 0;
		for (; t < c->end; t += 60, n++) {
			burst(f, t, n % 6 == 0 ? "VOICE_A" : "VOICE", c->slot, CC, NULL);
		}
		t3_csbk_t p = { .lb = true, .op = T3_OP_P_CLEAR };
		p.u.clear.lpcn = T3_LPCN_NULL;
		p.u.clear.group = true;
		p.u.clear.dst = c->tg;
		p.u.clear.src = c->src;
		csbk(f, t, c->slot, &p);
	}
	fclose(f);

	// A conventional channel: voice and FID 0x10 radio check CSBKs with a good CRC, nothing of Tier III
	f = open_out(dir, "conventional.jsonl");
	for (uint32_t t = 0; t < 60000u; t += 60) {
		if (t % 3000u == 0) {
			uint8_t d[T3_CSBK_BYTES] = { 0x80 | 56u, 0x10, 0, 0, 0x8A, 0xC7, 0x81, 0x8A, 0xC7, 0x82 };
			t3_crc_append(d, T3_CRC_MASK_CSBK);
			burst(f, t, "CSBK", 1, CC, d);
		} else {
			burst(f, t, (t / 60u) % 6u == 0 ? "VOICE_A" : "VOICE", 1, CC, NULL);
		}
	}
	fclose(f);

	f = open_out(dir, "manifest.txt");
	fprintf(f, "# Synthetic Tier III site from simulation/t3gen (seed %u, %u s): made-up IDs and frequencies\n", seed,
		span / 1000u);
	fprintf(f, "tscc tscc.jsonl %u %u\n", tscc.rx_hz, TSCC_LCN);
	fprintf(f, "payload payload.jsonl %u\n", pay.rx_hz);
	fprintf(f, "plan %u %u %u %u %u\n", plan.base_hz, plan.first, plan.sep, plan.tx_low, plan.split_hz);
	fprintf(f, "system %u %u %u %u %u\n", MODEL, NET, SITE, T3_PAR_AB, CC);
	fprintf(f, "aloha %u %u %u %u\n", ALOHA_VER, NRAND, BACKOFF, 0u);
	fprintf(f, "tg");
	for (unsigned i = 0; i < NTG; i++) {
		fprintf(f, " %u", tgs[i]);
	}
	fprintf(f, "\nlcn %u %u\n", PAYLOAD_LCN, OTHER_LCN);
	uint32_t ptg = 0;
	for (int i = 0; i < ncalls && ptg == 0; i++) {
		if (calls[i].lcn == PAYLOAD_LCN) {
			ptg = calls[i].tg;
		}
	}
	fprintf(f, "payload_tg %u\n", ptg);
	fprintf(f, "negative conventional.jsonl %u\n", NEG_HZ);
	fclose(f);

	f = open_out(dir, "calls.tsv");	// the ground truth: what the engine should follow
	fprintf(f, "start_ms\tend_ms\tlcn\tslot\ttg\tsrc\n");
	for (int i = 0; i < ncalls; i++) {
		fprintf(f, "%u\t%u\t%u\t%u\t%u\t%u\n", calls[i].start, calls[i].end, calls[i].lcn, calls[i].slot,
			calls[i].tg, calls[i].src);
	}
	fclose(f);
	printf("t3gen: %d calls over %u s, syscode 0x%04x, TSCC %u Hz -> %s\n", ncalls, span / 1000u, syscode, tscc.rx_hz,
	       dir);
	return 0;
}
