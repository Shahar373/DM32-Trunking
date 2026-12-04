// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// Reading a Tier III site for the simulators: the manifest and the JSON-lines recordings in the format of
// RadioFoundry's replay test (upstream tests/host/t3ReplayTest.c), and the ground truth t3gen writes (calls.tsv).
// Our own reader, so the simulators (t3sim, tests/simcore) share one, and a malformed line is reported, not skipped
// silently. Header-only: include it in one translation unit.
#ifndef DM32_T3REC_H
#define DM32_T3REC_H
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define T3REC_PDU	12	// a CSBK / MBC block as the modem delivers it: 10 octets and the CRC
#define T3REC_MAX_TG	32
#define T3REC_MAX_LCN	32

// VLC / TLC: a voice LC header / terminator with LC (12 octets: the LC and its RS(12,9) parity), dt "VLC" / "TLC"
// as in upstream's replay test, which counts them as traffic like voice
enum { T3REC_CSBK, T3REC_MBC_H, T3REC_MBC_C, T3REC_VOICE, T3REC_SLC, T3REC_VLC, T3REC_TLC };

typedef struct {
	uint32_t t;		// ms from the start of the site
	uint32_t hz;		// the channel the record was heard on (MS receive)
	uint8_t kind;		// T3REC_*
	uint8_t slot;
	uint8_t cc;
	bool sync;		// VOICE: the burst with the sync (first of a superframe)
	uint32_t slc;		// SLC: the 28-bit short LC
	bool emb;		// VOICE: a fragment of the embedded LC in e[], its EMB LCSS in lcss ("e", "lcss")
	uint8_t lcss;
	uint8_t e[4];
	uint8_t d[T3REC_PDU];
} t3rec_t;

typedef struct {
	char dir[512];
	char tscc[512], payload[512];
	uint32_t tscc_hz, payload_hz;
	uint16_t tscc_lcn;
	uint32_t plan[5];	// base_hz first sep tx_low split_hz
	uint32_t model, net, site, par, cc;
	uint32_t version, nrand, backoff, reg;
	uint32_t tg[T3REC_MAX_TG];
	int ntg;
	uint32_t payload_tg;
} t3man_t;

// The ground truth of one call (calls.tsv)
typedef struct {
	uint32_t start, end;	// ms
	uint32_t hz;		// MS receive frequency of the call's channel
	uint16_t lcn;		// 0xFFF: an absolute grant
	uint8_t slot;
	uint32_t dst, src;
	bool group, emergency;
	bool expect;		// a listen-only radio in monitor mode, own ID 1, should follow it
	int grants;		// grants that reached the recording intact; -1: not known (no "grants" column)
} t3truth_t;

static inline void t3rec_path(char *out, const char *dir, const char *rel)
{
	int n = rel[0] == '/' ? snprintf(out, 512, "%s", rel) : snprintf(out, 512, "%s/%s", dir, rel);
	if (n < 0 || n >= 512) {
		out[0] = 0;
	}
}

static inline bool t3man_load(const char *path, t3man_t *m)
{
	memset(m, 0, sizeof(*m));
	FILE *f = fopen(path, "r");
	if (f == NULL) {
		fprintf(stderr, "t3rec: cannot open %s\n", path);
		return false;
	}
	snprintf(m->dir, sizeof(m->dir), "%s", path);
	char *slash = strrchr(m->dir, '/');
	if (slash != NULL) {
		*slash = 0;
	} else {
		snprintf(m->dir, sizeof(m->dir), ".");
	}
	char line[1024], key[32], a[512];
	bool ok = true;
	while (fgets(line, sizeof(line), f)) {
		if (line[0] == '#' || sscanf(line, "%31s", key) != 1) {
			continue;
		}
		const char *r = line + strlen(key);
		unsigned long v[5];
		if (!strcmp(key, "tscc") && sscanf(r, "%511s %lu %lu", a, &v[0], &v[1]) == 3) {
			t3rec_path(m->tscc, m->dir, a);
			m->tscc_hz = (uint32_t)v[0];
			m->tscc_lcn = (uint16_t)v[1];
		} else if (!strcmp(key, "payload") && sscanf(r, "%511s %lu", a, &v[0]) == 2) {
			t3rec_path(m->payload, m->dir, a);
			m->payload_hz = (uint32_t)v[0];
		} else if (!strcmp(key, "plan") && sscanf(r, "%lu %lu %lu %lu %lu", &v[0], &v[1], &v[2], &v[3], &v[4]) == 5) {
			for (int i = 0; i < 5; i++) {
				m->plan[i] = (uint32_t)v[i];
			}
		} else if (!strcmp(key, "system") && sscanf(r, "%lu %lu %lu %lu %lu", &v[0], &v[1], &v[2], &v[3], &v[4]) == 5) {
			m->model = (uint32_t)v[0];
			m->net = (uint32_t)v[1];
			m->site = (uint32_t)v[2];
			m->par = (uint32_t)v[3];
			m->cc = (uint32_t)v[4];
		} else if (!strcmp(key, "aloha") && sscanf(r, "%lu %lu %lu %lu", &v[0], &v[1], &v[2], &v[3]) == 4) {
			m->version = (uint32_t)v[0];
			m->nrand = (uint32_t)v[1];
			m->backoff = (uint32_t)v[2];
			m->reg = (uint32_t)v[3];
		} else if (!strcmp(key, "tg")) {
			char *p = (char *)r, *e;
			for (unsigned long x; m->ntg < T3REC_MAX_TG && (x = strtoul(p, &e, 10), e != p); p = e) {
				m->tg[m->ntg++] = (uint32_t)x;
			}
		} else if (!strcmp(key, "payload_tg")) {
			m->payload_tg = (uint32_t)strtoul(r, NULL, 10);
		} else if (!strcmp(key, "lcn") || !strcmp(key, "negative")) {
			// read by upstream's replay test; not needed here
		} else {
			fprintf(stderr, "t3rec: %s: can't read: %s", path, line);
			ok = false;
		}
	}
	fclose(f);
	return ok && m->tscc[0] && m->plan[0];
}

static inline const char *t3rec_val(const char *line, const char *key)
{
	char pat[32];
	snprintf(pat, sizeof(pat), "\"%s\":", key);
	const char *p = strstr(line, pat);
	if (p == NULL) {
		return NULL;
	}
	p += strlen(pat);
	while (*p == ' ') {
		p++;
	}
	return p;
}

static inline bool t3rec_str(const char *line, const char *key, char *out, size_t n)
{
	const char *p = t3rec_val(line, key);
	if (p == NULL || *p != '"') {
		return false;
	}
	p++;
	size_t i = 0;
	while (*p && *p != '"' && i + 1 < n) {
		out[i++] = *p++;
	}
	out[i] = 0;
	return true;
}

static inline uint32_t t3rec_iso_ms(const char *s)
{
	int y, mo, d, h, mi;
	double sec;
	if (sscanf(s, "%d-%d-%dT%d:%d:%lf", &y, &mo, &d, &h, &mi, &sec) != 6) {
		return 0;
	}
	return (uint32_t)((((d * 24 + h) * 60) + mi) * 60000) + (uint32_t)(sec * 1000.0 + 0.5);
}

typedef struct {
	t3rec_t *r;
	size_t n, cap;
	size_t bad;		// lines that could not be read
} t3recs_t;

static inline void t3recs_push(t3recs_t *v, const t3rec_t *r)
{
	if (v->n == v->cap) {
		v->cap = v->cap ? v->cap * 2 : 65536;
		v->r = realloc(v->r, v->cap * sizeof(*v->r));
		if (v->r == NULL) {
			fprintf(stderr, "t3rec: out of memory\n");
			exit(2);
		}
	}
	v->r[v->n++] = *r;
}

// Appends a recording heard on hz. Returns the number of records read, -1 if the file can't be opened
static inline long t3recs_load(t3recs_t *v, const char *path, uint32_t hz)
{
	FILE *f = fopen(path, "r");
	if (f == NULL) {
		fprintf(stderr, "t3rec: cannot open %s\n", path);
		return -1;
	}
	static char line[4096];
	long n = 0;
	while (fgets(line, sizeof(line), f)) {
		char k[8], t[40], dt[16], hex[64];
		t3rec_t r;
		memset(&r, 0, sizeof(r));
		if (!t3rec_str(line, "k", k, sizeof(k)) || !t3rec_str(line, "t", t, sizeof(t))) {
			v->bad++;
			continue;
		}
		r.t = t3rec_iso_ms(t);
		r.hz = hz;
		if (!strcmp(k, "slc")) {
			const char *ok = t3rec_val(line, "ok");
			if (ok == NULL || strncmp(ok, "true", 4) != 0 || !t3rec_str(line, "raw", hex, sizeof(hex))) {
				continue;	// a short LC the decoder marked bad
			}
			r.kind = T3REC_SLC;
			r.slc = (uint32_t)strtoul(hex, NULL, 16);
		} else if (!strcmp(k, "b") && t3rec_str(line, "dt", dt, sizeof(dt))) {
			const char *p;
			r.slot = (p = t3rec_val(line, "slot")) ? (uint8_t)atoi(p) : 0;
			r.cc = (p = t3rec_val(line, "cc")) ? (uint8_t)atoi(p) : 0;
			if (!strcmp(dt, "VOICE") || !strcmp(dt, "VOICE_A")) {
				r.kind = T3REC_VOICE;
				r.sync = dt[5] == '_';
				if (t3rec_str(line, "e", hex, sizeof(hex))) {
					unsigned x[4];
					if (strlen(hex) != 8 || (p = t3rec_val(line, "lcss")) == NULL ||
					    sscanf(hex, "%2x%2x%2x%2x", &x[0], &x[1], &x[2], &x[3]) != 4) {
						v->bad++;
						continue;
					}
					r.emb = true;
					r.lcss = (uint8_t)(atoi(p) & 3);
					for (int i = 0; i < 4; i++) {
						r.e[i] = (uint8_t)x[i];
					}
				}
			} else {
				r.kind = !strcmp(dt, "CSBK") ? T3REC_CSBK : !strcmp(dt, "MBC_H") ? T3REC_MBC_H :
					 !strcmp(dt, "MBC_C") ? T3REC_MBC_C : !strcmp(dt, "VLC") ? T3REC_VLC :
					 !strcmp(dt, "TLC") ? T3REC_TLC : 0xFF;
				if (r.kind == 0xFF || !t3rec_str(line, "d", hex, sizeof(hex)) || strlen(hex) != 2 * T3REC_PDU) {
					v->bad++;
					continue;
				}
				for (int i = 0; i < T3REC_PDU; i++) {
					unsigned x;
					sscanf(hex + 2 * i, "%2x", &x);
					r.d[i] = (uint8_t)x;
				}
			}
		} else {
			v->bad++;
			continue;
		}
		t3recs_push(v, &r);
		n++;
	}
	fclose(f);
	return n;
}

static inline int t3rec_cmp(const void *a, const void *b)
{
	const t3rec_t *x = a, *y = b;
	if (x->t != y->t) {
		return x->t < y->t ? -1 : 1;
	}
	return x->hz < y->hz ? -1 : x->hz > y->hz;
}

static inline void t3recs_sort(t3recs_t *v)
{
	// a stable order for equal times: qsort is not stable, so break ties by frequency only (one record per channel
	// and time slot in t3gen's output)
	qsort(v->r, v->n, sizeof(*v->r), t3rec_cmp);
}

// calls.tsv: start_ms end_ms hz lcn slot dst src group emergency expect [grants]
static inline int t3truth_load(const char *path, t3truth_t *out, int max)
{
	FILE *f = fopen(path, "r");
	if (f == NULL) {
		return -1;
	}
	char line[512];
	int n = 0;
	while (fgets(line, sizeof(line), f) && n < max) {
		unsigned long v[11];
		int k = sscanf(line, "%lu %lu %lu %lu %lu %lu %lu %lu %lu %lu %lu", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5],
			       &v[6], &v[7], &v[8], &v[9], &v[10]);
		if (k < 10) {
			continue;	// the header
		}
		out[n++] = (t3truth_t){ (uint32_t)v[0], (uint32_t)v[1], (uint32_t)v[2], (uint16_t)v[3], (uint8_t)v[4],
					(uint32_t)v[5], (uint32_t)v[6], v[7] != 0, v[8] != 0, v[9] != 0,
					k == 11 ? (int)v[10] : -1 };
	}
	fclose(f);
	return n;
}
#endif
