// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// Checks upstream's Tier III PDU code (core/dmr/trunk, unmodified) against the independent ETSI vectors that
// etsi_vectors.py builds from the standard's field tables. For each vector:
//   csbk     the CRC passes with the vector's mask, t3_csbk_parse gives every field the vector names, and
//            t3_csbk_build of the parsed PDU gives back the same 12 octets
//   cgap     the unmasked CRC passes, t3_cdef_parse gives the channel and frequencies, t3_cdef_build gives the octets
//   slc      dmrShortLcCrc8 equals the vector's CRC-8, t3_sysparms_parse gives the fields, t3_sysparms_build the value
//   syscode  t3_syscode_split gives model, net, site and PAR, t3_syscode_join the code
//   bad      t3_crc_ok refuses it (one bit flipped, or the wrong data-type mask)
//   badslc   dmrShortLcCrc8 differs from the vector's CRC-8
// Every disagreement is printed with the vector's line number; the exit status is the number of failing vectors
// (capped at 1), so CI fails on any.
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "dmr/fec/dmrCach.h"
#include "dmr/trunk/t3_pdu.h"
#include "dmr/trunk/t3_sys.h"

static int line_no, fails, checks;

#define FAIL(...)                                                                                                      \
	do {                                                                                                           \
		printf("vector %d: ", line_no);                                                                        \
		printf(__VA_ARGS__);                                                                                   \
		printf("\n");                                                                                          \
		bad = true;                                                                                            \
	} while (0)

// key=value pairs of the current vector
#define MAXKV 24
static char keys[MAXKV][16];
static char vals[MAXKV][24];
static int nkv;

static bool has(const char *k)
{
	for (int i = 0; i < nkv; i++) {
		if (!strcmp(keys[i], k)) {
			return true;
		}
	}
	return false;
}

static unsigned long val(const char *k, int base)
{
	for (int i = 0; i < nkv; i++) {
		if (!strcmp(keys[i], k)) {
			return strtoul(vals[i], NULL, base);
		}
	}
	fprintf(stderr, "vector %d: no %s\n", line_no, k);
	exit(2);
}

static bool hexbytes(const char *h, uint8_t *out, size_t n)
{
	if (strlen(h) != 2 * n) {
		return false;
	}
	for (size_t i = 0; i < n; i++) {
		unsigned x;
		if (sscanf(h + 2 * i, "%2x", &x) != 1) {
			return false;
		}
		out[i] = (uint8_t)x;
	}
	return true;
}

// compare one field: the vector's value (ETSI) against the engine's
#define EQ(key, engine)                                                                                                \
	do {                                                                                                           \
		checks++;                                                                                              \
		unsigned long want_ = val(key, 10), got_ = (unsigned long)(engine);                                    \
		if (want_ != got_) {                                                                                   \
			FAIL("%s: ETSI %lu, engine %lu", key, want_, got_);                                            \
		}                                                                                                      \
	} while (0)

static bool is_grant(uint8_t op)
{
	return op >= T3_OP_PV_GRANT && op <= T3_OP_TD_GRANT_MI;
}

static bool check_csbk(const uint8_t d[T3_CSBK_BYTES])
{
	bool bad = false;
	uint16_t mask = (uint16_t)val("crcmask", 16);
	checks++;
	if (!t3_crc_ok(d, mask)) {
		FAIL("CRC refused with mask %04x", mask);
	}
	t3_csbk_t c;
	checks++;
	if (!t3_csbk_parse(d, &c)) {
		FAIL("t3_csbk_parse refused it");
		return bad;
	}
	EQ("op", c.op);
	checks++;
	if (c.fid != 0) {
		FAIL("FID %u", c.fid);
	}
	if (has("lb")) {
		EQ("lb", c.lb);
	} else {
		checks++;
		if (!c.lb) {
			FAIL("LB 0 on a single-block CSBK");
		}
	}
	uint8_t op = c.op;
	if (op == T3_OP_C_ALOHA) {
		const t3_aloha_t *a = &c.u.aloha;
		EQ("tsccas", a->tsccas);
		EQ("sitesync", a->site_ts_sync);
		EQ("version", a->version);
		EQ("offset", a->offset);
		EQ("active", a->active_conn);
		EQ("mask", a->mask);
		EQ("svc", a->service_fn);
		EQ("nrand", a->nrand_wait);
		EQ("reg", a->reg);
		EQ("backoff", a->backoff);
		EQ("syscode", a->syscode);
		EQ("ms", a->ms);
	} else if (is_grant(op)) {
		const t3_grant_t *g = &c.u.grant;
		EQ("lpcn", g->lpcn);
		EQ("slot", g->slot - 1u);	// ETSI bit 28: 0 = TDMA channel 1; the engine numbers slots 1 and 2
		EQ("emerg", g->emergency);
		EQ("dst", g->dst);
		EQ("src", g->src);
		// bit 29 (tables 7.9-7.15): Late_Entry for TV/BTV, HI_RATE for the data grants, reserved for PV and DX
		bool late = op == T3_OP_TV_GRANT || op == T3_OP_BTV_GRANT;
		bool data = op == T3_OP_PD_GRANT || op == T3_OP_TD_GRANT || op == T3_OP_PD_GRANT_MI ||
			    op == T3_OP_TD_GRANT_MI;
		EQ("bit29", late ? g->late_entry : data ? g->hi_rate : (g->late_entry | g->hi_rate));
		// bit 31: Offset, or Call Direction for the duplex grants (table 7.10, 7.14), which always use offset
		bool dx = op == T3_OP_PV_GRANT_DX || op == T3_OP_PD_GRANT_DX;
		EQ("bit31", dx ? g->dx_calling : g->offset);
		if (dx) {
			checks++;
			if (!g->offset) {
				FAIL("a duplex grant without offset timing");
			}
		}
	} else if (op == T3_OP_C_BCAST) {
		const t3_bcast_t *b = &c.u.bcast;
		EQ("type", b->type);
		EQ("p1", b->parms1);
		EQ("reg", b->reg);
		EQ("backoff", b->backoff);
		EQ("syscode", b->syscode);
		EQ("p2", b->parms2);
	} else if (op == T3_OP_P_CLEAR) {
		const t3_clear_t *k = &c.u.clear;
		EQ("lpcn", k->lpcn);
		EQ("gi", k->group);
		EQ("dst", k->dst);
		EQ("src", k->src);
	} else if (op == T3_OP_C_MOVE) {
		const t3_move_t *m = &c.u.move;
		EQ("mask", m->mask);
		EQ("reg", m->reg);
		EQ("backoff", m->backoff);
		EQ("pcn", m->lpcn);
		EQ("ms", m->ms);
	} else {
		FAIL("no field check for CSBKO %u", op);
	}
	uint8_t re[T3_CSBK_BYTES];
	checks++;
	if (!t3_csbk_build(&c, mask, re)) {
		FAIL("t3_csbk_build refused the parsed PDU");
	} else if (memcmp(re, d, sizeof(re)) != 0) {
		char h[2 * T3_CSBK_BYTES + 1];
		for (int i = 0; i < T3_CSBK_BYTES; i++) {
			snprintf(h + 2 * i, 3, "%02x", re[i]);
		}
		FAIL("re-encoded as %s", h);
	}
	return bad;
}

static bool check_cgap(const uint8_t d[T3_CSBK_BYTES])
{
	bool bad = false;
	checks++;
	if (!t3_crc_ok(d, 0)) {
		FAIL("last-block CRC (no mask) refused");
	}
	uint8_t op = (uint8_t)val("op", 10);
	t3_cdef_t c;
	checks++;
	if (!t3_cdef_parse(d, op, &c)) {
		FAIL("t3_cdef_parse refused it");
		return bad;
	}
	EQ("cc", c.cc);
	EQ("chan", c.chan);
	checks++;
	if (c.cdeftype != 0) {
		FAIL("cdeftype %u", c.cdeftype);
	}
	// Table 7.103 / C.1.1.4: MHz + kHz field x 125 Hz
	uint32_t tx = (uint32_t)val("txmhz", 10) * 1000000u + (uint32_t)val("txkhz", 10) * 125u;
	uint32_t rx = (uint32_t)val("rxmhz", 10) * 1000000u + (uint32_t)val("rxkhz", 10) * 125u;
	checks += 2;
	if (c.tx_hz != tx) {
		FAIL("tx: ETSI %u Hz, engine %u Hz", tx, c.tx_hz);
	}
	if (c.rx_hz != rx) {
		FAIL("rx: ETSI %u Hz, engine %u Hz", rx, c.rx_hz);
	}
	uint8_t re[T3_CSBK_BYTES];
	t3_cdef_build(&c, op, re);
	checks++;
	if (memcmp(re, d, sizeof(re)) != 0) {
		FAIL("t3_cdef_build gives different octets");
	}
	return bad;
}

static bool check_slc(uint32_t slc)
{
	bool bad = false;
	checks++;
	if (dmrShortLcCrc8(slc) != val("crc8", 16)) {
		FAIL("CRC-8: ETSI %02lx, engine %02x", val("crc8", 16), dmrShortLcCrc8(slc));
	}
	t3_sysparms_t p;
	checks++;
	if (!t3_sysparms_parse(slc, &p)) {
		FAIL("t3_sysparms_parse refused SLCO %lu", val("slco", 10));
		return bad;
	}
	EQ("slco", p.control ? T3_SLCO_C_SYS_PARMS : T3_SLCO_P_SYS_PARMS);
	EQ("model", p.model);
	EQ("netsite", p.netsite);
	EQ("reg", p.flag);
	EQ("csc", p.csc);
	checks++;
	if (t3_sysparms_build(&p) != slc) {
		FAIL("t3_sysparms_build gives %07x", t3_sysparms_build(&p));
	}
	return bad;
}

static bool check_syscode(uint16_t code)
{
	bool bad = false;
	t3_syscode_t s;
	t3_syscode_split(code, &s);
	EQ("model", s.model);
	EQ("net", s.net);
	EQ("site", s.site);
	EQ("par", s.par);
	checks++;
	if (t3_syscode_join(&s) != code) {
		FAIL("t3_syscode_join gives %04x", t3_syscode_join(&s));
	}
	return bad;
}

int main(int argc, char **argv)
{
	if (argc != 2) {
		fprintf(stderr, "usage: vectorcheck etsi_vectors.txt\n");
		return 2;
	}
	FILE *f = fopen(argv[1], "r");
	if (f == NULL) {
		perror(argv[1]);
		return 2;
	}
	char line[1024];
	int nvec = 0, nbad = 0, count[8] = { 0 };
	const char *kinds[] = { "csbk", "cgap", "slc", "syscode", "bad", "badslc" };
	while (fgets(line, sizeof(line), f)) {
		line_no++;
		if (line[0] == '#' || line[0] == '\n') {
			continue;
		}
		char kind[16], hex[40];
		int off = 0;
		if (sscanf(line, "%15s %39s%n", kind, hex, &off) != 2) {
			fprintf(stderr, "vector %d: can't read\n", line_no);
			return 2;
		}
		nkv = 0;
		for (char *p = line + off, *tok; (tok = strtok(p, " \n")) != NULL; p = NULL) {
			char *eq = strchr(tok, '=');
			if (eq == NULL || nkv == MAXKV) {
				fprintf(stderr, "vector %d: can't read %s\n", line_no, tok);
				return 2;
			}
			*eq = 0;
			snprintf(keys[nkv], sizeof(keys[0]), "%s", tok);
			snprintf(vals[nkv], sizeof(vals[0]), "%s", eq + 1);
			nkv++;
		}
		uint8_t d[T3_CSBK_BYTES];
		bool bad = false;
		int k;
		for (k = 0; k < 6 && strcmp(kind, kinds[k]); k++) {
		}
		if (k < 2 || k == 4) {
			if (!hexbytes(hex, d, sizeof(d))) {
				fprintf(stderr, "vector %d: bad hex\n", line_no);
				return 2;
			}
		}
		switch (k) {
		case 0:
			bad = check_csbk(d);
			break;
		case 1:
			bad = check_cgap(d);
			break;
		case 2:
			bad = check_slc((uint32_t)strtoul(hex, NULL, 16));
			break;
		case 3:
			bad = check_syscode((uint16_t)strtoul(hex, NULL, 16));
			break;
		case 4:
			checks++;
			if (t3_crc_ok(d, (uint16_t)val("crcmask", 16))) {
				FAIL("a corrupted PDU (%s) passed the CRC check", vals[1]);
			}
			break;
		case 5:
			checks++;
			if (dmrShortLcCrc8((uint32_t)strtoul(hex, NULL, 16)) == val("crc8", 16)) {
				FAIL("a wrong CRC-8 matched");
			}
			break;
		default:
			fprintf(stderr, "vector %d: unknown kind %s\n", line_no, kind);
			return 2;
		}
		nvec++;
		count[k]++;
		nbad += bad;
	}
	fclose(f);
	printf("vectorcheck: %d vectors (csbk %d, cgap %d, slc %d, syscode %d, bad %d, badslc %d), %d checks, "
	       "%d failing\n",
	       nvec, count[0], count[1], count[2], count[3], count[4], count[5], checks, nbad);
	(void)fails;
	return nvec == 0 || nbad != 0;
}
