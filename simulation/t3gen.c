// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// Synthetic DMR Tier III site: writes a control channel (TSCC) recording, a payload channel recording, a recording of
// a conventional channel that is not Tier III, a manifest, and the ground truth (calls.tsv), in the format of
// RadioFoundry's off-air replay test (upstream/RadioFoundry/tests/host/t3ReplayTest.c, one JSON object per line).
// Every PDU is built here with the engine's own encoders (core/dmr/trunk/t3_pdu), so nothing comes from a real
// system: no identities, no frequencies, no keys. The frequencies sit in 450-452 MHz with a 5 MHz split; made up.
// (Independent vectors, not built with these encoders, are simulation/vectors.)
//
//   t3gen OUTDIR [SEED] [SECONDS] [option=value ...]
//
// The site: one TSCC on LCN 1 (Aloha or a grant on slot 1 every 60 ms, C_SYS_Parms every 240 ms with the common slot
// counter), talkgroup calls granted on LCNs 2 and 3, the grants repeated for late entry while each call lasts, voice
// on the granted slot of LCN 2 (the recorded payload channel), and a P_CLEAR at the end of each call there.
// The payload channel carries the call's whole voice LC over the air (Phase 9, research/28 §6): two voice LC headers
// (dt VLC: the full LC with its RS(12,9) parity, mask 0x96), the embedded LC in every superframe (voice bursts B-E
// carry its four 32-bit fragments, "e", with their EMB LCSS, "lcss"; F a null one) and a terminator with LC (dt TLC,
// mask 0x99) before the P_CLEAR. Loss takes these like any other record, so a radio that misses the header must
// enter late from the embedded LC, as on air.
// Options (all off by default; rates are per mille of records, percentages of calls):
//   loss=N      drop N per mille of all records (TSCC and payload), as a receiver missing bursts
//   crc=N       corrupt one octet of N per mille of the TSCC's CSBKs (the CRC no longer matches)
//   gap=S:D     the TSCC is silent from S s for D s (longer than T_Nosig, 5 s: the radio must hunt again)
//   reg=1       the Aloha asks for registration (a listen-only radio may not register: T3_REG_LISTEN)
//   private=P   P % of calls are individual (PV_GRANT): half to ID 1 (the simulated radio), half to another radio
//   emerg=P     P % of the group calls are emergency calls
//   absolute=P  P % of calls are granted with an absolute channel: an MBC (LPCN 0xFFF + CG_AP) off the fixed plan
//   cmxfid=N    N per mille of the TSCC's Aloha slots carry a FID 0x10 CSBK reusing an ETSI opcode (25 Aloha-shaped,
//               32-35, the Capacity Max channel updates 33/34 sdrtrunk names): only the FID tells them apart (research/26)
//   foreign=N   N per mille of the TSCC's Aloha slots carry a manufacturer-FID CSBK (FID 0x10) instead
//   bcast=N     N per mille of the TSCC's Aloha slots carry a C_BCAST of the types the engine decodes but does not act
//               on (Ann-WD_TSCC, CallTimer_Parms, Local_Time, Gen_Site_Params; table 7.53): it must stay camped
//   altmask=N   N per mille of the TSCC's CSBKs (Aloha and grants) carry a CRC with a non-ETSI mask (0x0000): a model of
//               a system whose masks differ from TS 102 361-1 B.3.12 (research/13 CMX-R08). At 1000 the engine must
//               find no system at all: run it with t3sim --other-net
//   late=P      P % of the group calls lose their first two grants (the radio first hears the late-entry repeats)
//   noclear=P   P % of the payload channel's calls end without a P_CLEAR: the radio must return on TV_Inactive
//   nohdr=P     P % of the payload channel's calls send no voice LC header: the radio can only enter late, from the
//               embedded LC (voice B-E) on air
//   slot2=N     N per mille of the TSCC's frames carry, on slot 2, the outbound side of registration and
//               authentication (Capacity Max registers on TS2 of the control channel, research/26 §1.1): C_ACKD from
//               REGI and C_AHOY from AUTHI, mostly to other radios, one in ten to ID 1 (the radio itself, which never
//               registered). A listen-only radio must stay camped, follow the calls and answer none of them
// Same seed and options, same files.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dmr/trunk/t3_ms.h"
#include "dmr/call/dmr_lc.h"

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
#define OWN_ID		1u		// the ID upstream's replay test and t3sim give the radio
#define NEG_HZ		446000000u	// the conventional channel: not on the plan
#define ABS_RX_HZ	452250000u	// an absolute grant's channel, off the fixed plan's first LCNs
#define ABS_CHAN	0x7A1u		// its logical channel number in CG_AP

static const t3_fixed_plan_t plan = { 455000000u, 1, 3, false, 5000000u };	// MS Rx 450.000 + (CHAN-1) x 12.5 kHz
static const uint32_t tgs[] = { 9001001u, 9001002u, 9001003u };	// made-up talkgroups
#define NTG	(sizeof(tgs) / sizeof(tgs[0]))

static struct {
	unsigned loss, crc, reg, priv, emerg, absolute, foreign, bcast, altmask, late, noclear, cmxfid, slot2, nohdr;
	uint32_t gap_start, gap_len;	// ms
} opt;

static uint32_t seed;
static uint32_t rnd(uint32_t n)
{
	seed = seed * 1103515245u + 12345u;
	return (seed >> 16) % n;
}

// Impairment decisions use a second generator, so switching an impairment on does not change the calls
static uint32_t iseed;
static uint32_t irnd(uint32_t n)
{
	iseed = iseed * 1664525u + 1013904223u;
	return (iseed >> 8) % n;
}

static void stamp(char *out, size_t n, uint32_t ms)	// ISO 8601 on a fixed made-up day
{
	snprintf(out, n, "2026-01-01T%02u:%02u:%02u.%03u", ms / 3600000u, ms / 60000u % 60u, ms / 1000u % 60u, ms % 1000u);
}

static unsigned dropped, corrupted;

static bool lost(void)
{
	if (opt.loss != 0 && irnd(1000) < opt.loss) {
		dropped++;
		return true;
	}
	return false;
}

static bool on_air;	// the last PDU written reached the recording intact (not lost, corrupted or masked otherwise)

static void burst(FILE *f, uint32_t ms, const char *dt, uint8_t slot, uint8_t cc, const uint8_t *d)
{
	on_air = false;
	if (lost()) {
		return;
	}
	on_air = true;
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

// A voice burst of a call: index 0..5 (A..F) in its superframe; B..E carry a fragment of the embedded LC
static void voice(FILE *f, uint32_t ms, uint8_t index, uint8_t slot, uint8_t cc, const uint8_t frag[4][4])
{
	if (lost()) {
		return;
	}
	char t[40];
	stamp(t, sizeof(t), ms);
	fprintf(f, "{\"k\": \"b\", \"dt\": \"%s\", \"slot\": %u, \"cc\": %u", index == 0 ? "VOICE_A" : "VOICE", slot, cc);
	if (index >= 1 && index <= 4) {
		fprintf(f, ", \"lcss\": %u, \"e\": \"%02x%02x%02x%02x\"", dmr_emb_lcss(index), frag[index - 1][0],
			frag[index - 1][1], frag[index - 1][2], frag[index - 1][3]);
	}
	fprintf(f, ", \"t\": \"%s\", \"synthetic\": true}\n", t);
}

// The call's LC: FLCO 0 group voice or 3 unit to unit, FID 0, service options 0 (emergency: bit 7)
static void call_lc(uint8_t lc[DMR_LC_BYTES], bool group, bool emergency, uint32_t dst, uint32_t src)
{
	dmr_lc_t l = { .flco = group ? 0u : 3u, .svc = emergency ? DMR_SVC_EMERGENCY : 0u, .dst = dst, .src = src };
	dmr_lc_pack(&l, lc);
}

static void slc(FILE *f, uint32_t ms, uint32_t raw)
{
	if (lost()) {
		return;
	}
	char t[40];
	stamp(t, sizeof(t), ms);
	fprintf(f, "{\"k\": \"slc\", \"ok\": true, \"raw\": \"%07x\", \"t\": \"%s\", \"synthetic\": true}\n", raw, t);
}

static void pdu(FILE *f, uint32_t ms, uint8_t slot, const char *dt, uint8_t d[T3_CSBK_BYTES], bool may_corrupt)
{
	if (may_corrupt && opt.crc != 0 && irnd(1000) < opt.crc) {
		d[2 + irnd(8)] ^= (uint8_t)(1u << irnd(8));	// one bit of the fields: the CRC no longer matches
		corrupted++;
		burst(f, ms, dt, slot, CC, d);
		on_air = false;
		return;
	}
	burst(f, ms, dt, slot, CC, d);
}

#define ALT_MASK	0x0000u		// not an ETSI mask (TS 102 361-1 B.3.12): what a CSBK with "alternate" masks would show
static unsigned altered;
static unsigned slot2_sent, slot2_us;	// slot-2 registration traffic, and how much of it was to ID 1
static unsigned vlc_sent, tlc_sent;	// voice LC headers and terminators written on the payload channel

static void csbk(FILE *f, uint32_t ms, uint8_t slot, const t3_csbk_t *p, bool may_corrupt)
{
	uint8_t d[T3_CSBK_BYTES];
	uint16_t mask = T3_CRC_MASK_CSBK;
	if (may_corrupt && opt.altmask != 0 && irnd(1000) < opt.altmask) {
		mask = ALT_MASK;
		altered++;
	}
	if (!t3_csbk_build(p, mask, d)) {
		fprintf(stderr, "t3gen: cannot build opcode %u\n", p->op);
		exit(2);
	}
	pdu(f, ms, slot, "CSBK", d, may_corrupt);
	on_air = on_air && mask == T3_CRC_MASK_CSBK;
}

typedef struct {
	uint32_t start, end;	// ms
	uint16_t lcn;		// T3_LPCN_ABSOLUTE: an absolute grant
	uint32_t hz;
	uint8_t slot;
	uint32_t dst, src;
	bool group, emergency, expect;
	bool late;		// its first two grants are not sent
	bool noclear;		// no P_CLEAR at its end
	bool nohdr;		// no voice LC header on the payload channel
	uint16_t grants;	// grants that reached the recording intact (calls.tsv column "grants")
} call_t;

#define CALLS_MAX 32768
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

static bool in_gap(uint32_t t)
{
	return opt.gap_len != 0 && t >= opt.gap_start && t < opt.gap_start + opt.gap_len;
}

static bool option(const char *a)
{
	unsigned s, d;
	if (sscanf(a, "loss=%u", &opt.loss) == 1 || sscanf(a, "crc=%u", &opt.crc) == 1 || sscanf(a, "reg=%u", &opt.reg) == 1 ||
	    sscanf(a, "private=%u", &opt.priv) == 1 || sscanf(a, "emerg=%u", &opt.emerg) == 1 ||
	    sscanf(a, "absolute=%u", &opt.absolute) == 1 || sscanf(a, "foreign=%u", &opt.foreign) == 1 ||
		    sscanf(a, "cmxfid=%u", &opt.cmxfid) == 1 || sscanf(a, "slot2=%u", &opt.slot2) == 1 ||
	    sscanf(a, "bcast=%u", &opt.bcast) == 1 || sscanf(a, "altmask=%u", &opt.altmask) == 1 ||
	    sscanf(a, "late=%u", &opt.late) == 1 || sscanf(a, "noclear=%u", &opt.noclear) == 1 ||
	    sscanf(a, "nohdr=%u", &opt.nohdr) == 1) {
		return true;
	}
	if (sscanf(a, "gap=%u:%u", &s, &d) == 2) {
		opt.gap_start = s * 1000u;
		opt.gap_len = d * 1000u;
		return true;
	}
	return false;
}

int main(int argc, char **argv)
{
	if (argc < 2) {
		fprintf(stderr, "usage: %s OUTDIR [SEED] [SECONDS] [option=value ...]\n", argv[0]);
		return 2;
	}
	const char *dir = argv[1];
	seed = argc > 2 ? (uint32_t)strtoul(argv[2], NULL, 0) : 1u;
	uint32_t seed0 = seed;
	iseed = seed ^ 0x5A5A5A5Au;
	uint32_t span = (argc > 3 ? (uint32_t)strtoul(argv[3], NULL, 0) : 180u) * 1000u;
	for (int i = 4; i < argc; i++) {
		if (!option(argv[i])) {
			fprintf(stderr, "t3gen: unknown option %s\n", argv[i]);
			return 2;
		}
	}
	t3_chan_t tscc, pay, other;
	if (!t3_fixed_lookup(&plan, TSCC_LCN, &tscc) || !t3_fixed_lookup(&plan, PAYLOAD_LCN, &pay) ||
	    !t3_fixed_lookup(&plan, OTHER_LCN, &other)) {
		fprintf(stderr, "t3gen: plan lookup failed\n");
		return 2;
	}
	t3_syscode_t sc = { MODEL, NET, SITE, T3_PAR_AB };
	uint16_t syscode = t3_syscode_join(&sc);

	// The calls: one every 5-8 s, 3-6 s of voice, alternating the two payload channels (or an absolute channel); the
	// payload channel's calls run past TV_Inactive so the engine keeps them by their voice
	for (uint32_t t = 2000; t + 9000 < span && ncalls < CALLS_MAX; ncalls++) {
		call_t *c = &calls[ncalls];
		c->start = t / 60u * 60u;	// on a TSCC frame
		c->end = (c->start + 3000u + rnd(3000)) / 60u * 60u;
		c->lcn = (uint16_t)((ncalls & 1) ? OTHER_LCN : PAYLOAD_LCN);
		c->slot = (uint8_t)(1u + rnd(2));
		c->group = true;
		c->dst = tgs[rnd(NTG)];
		c->src = 9100000u + rnd(1000);
		uint32_t kind = rnd(100);
		if (kind < opt.priv) {
			c->group = false;
			c->dst = (kind & 1) ? OWN_ID : 9200000u + rnd(1000);	// to us, or to another radio
		}
		c->emergency = c->group && rnd(100) < opt.emerg;
		if (rnd(100) < opt.absolute) {
			c->lcn = T3_LPCN_ABSOLUTE;
		}
		c->hz = c->lcn == T3_LPCN_ABSOLUTE ? ABS_RX_HZ : c->lcn == PAYLOAD_LCN ? pay.rx_hz : other.rx_hz;
		t = c->end + 2000u + rnd(3000);
		// own random stream: switching these on does not change the calls above
		c->late = c->group && opt.late != 0 && irnd(100) < opt.late;
		c->noclear = opt.noclear != 0 && irnd(100) < opt.noclear;
		c->nohdr = opt.nohdr != 0 && irnd(100) < opt.nohdr;
	}

	// The control channel: slot 1 every 60 ms. A call is granted at its start and again every 1020 ms while it lasts
	// (late entry); otherwise an Aloha. An absolute grant is an MBC: its header in one frame, CG_AP in the next.
	// The short LC every 240 ms, the common slot counter one step per 60 ms frame (9 bits)
	FILE *f = open_out(dir, "tscc.jsonl");
	call_t *mbc_next = NULL;
	bool mbc_hdr_ok = false;
	int first = 0;
	for (uint32_t t = 0, frame = 0; t < span; t += 60, frame++) {
		bool silent = in_gap(t);
		if (mbc_next != NULL) {
			t3_cdef_t cd = { .cc = CC, .cdeftype = 0, .chan = ABS_CHAN, .tx_hz = ABS_RX_HZ + plan.split_hz,
					 .rx_hz = ABS_RX_HZ };
			uint8_t d[T3_CSBK_BYTES];
			t3_cdef_build(&cd, mbc_next->group ? T3_OP_TV_GRANT : T3_OP_PV_GRANT, d);
			if (!silent) {
				pdu(f, t, 1, "MBC_C", d, false);
				mbc_next->grants += mbc_hdr_ok && on_air;
			}
			mbc_next = NULL;
		} else {
			call_t *g = NULL;
			while (first < ncalls && calls[first].end <= t) {
				first++;	// calls are in time order and do not overlap: only the next few can be on
			}
			for (int i = first; i < ncalls && calls[i].start <= t; i++) {
				if (t >= calls[i].start && t < calls[i].end && (t - calls[i].start) % 1020u == 0 &&
				    !(calls[i].late && t < calls[i].start + 2040u)) {
					g = &calls[i];
				}
			}
			t3_csbk_t p = { .lb = true };
			if (g != NULL) {
				p.op = g->group ? T3_OP_TV_GRANT : T3_OP_PV_GRANT;
				p.u.grant.lpcn = g->lcn;
				p.u.grant.slot = g->slot;
				p.u.grant.late_entry = g->group && t != g->start;
				p.u.grant.emergency = g->emergency;
				p.u.grant.dst = g->dst;
				p.u.grant.src = g->src;
				if (g->lcn == T3_LPCN_ABSOLUTE) {
					p.lb = false;	// the header of a two-block MBC
					uint8_t d[T3_CSBK_BYTES];
					if (!t3_csbk_build(&p, T3_CRC_MASK_MBC_HDR, d)) {
						fprintf(stderr, "t3gen: cannot build the MBC header\n");
						return 2;
					}
					mbc_hdr_ok = false;
					if (!silent) {
						pdu(f, t, 1, "MBC_H", d, false);
						mbc_hdr_ok = on_air;
					}
					mbc_next = g;
				} else if (!silent) {
					csbk(f, t, 1, &p, true);
					g->grants += on_air;
				}
			} else if (opt.bcast != 0 && irnd(1000) < opt.bcast) {
				// A broadcast of this system the engine decodes and does not act on (doc research/24)
				static const uint8_t types[] = { T3_ANN_WD_TSCC, T3_ANN_CALL_TIMERS, T3_ANN_LOCAL_TIME, T3_ANN_GEN_SITE };
				p.op = T3_OP_C_BCAST;
				p.u.bcast.type = types[irnd(sizeof(types))];
				p.u.bcast.parms1 = (uint16_t)irnd(1u << 14);
				p.u.bcast.reg = opt.reg != 0;
				p.u.bcast.backoff = BACKOFF;
				p.u.bcast.syscode = syscode;
				p.u.bcast.parms2 = p.u.bcast.type == T3_ANN_WD_TSCC ? TSCC_LCN : irnd(1u << 24);
				if (!silent) {
					csbk(f, t, 1, &p, true);
				}
			} else if (opt.cmxfid != 0 && irnd(1000) < opt.cmxfid) {
				// FID 0x10 with an opcode ETSI also uses (25 = C_ALOHA's, 32..35), ETSI-shaped body, our syscode:
				// a radio that skipped the FID check would take it for an Aloha or a grant
				static const uint8_t ops[] = { 25, 32, 33, 34, 35 };
				uint8_t d[T3_CSBK_BYTES] = { 0x80u | ops[irnd(sizeof(ops))], 0x10, 0x00, 0x00,
					(uint8_t)(syscode >> 6), (uint8_t)(syscode << 2), (uint8_t)irnd(256), (uint8_t)irnd(256) };
				t3_crc_append(d, T3_CRC_MASK_CSBK);
				if (!silent) {
					pdu(f, t, 1, "CSBK", d, false);
				}
			} else if (opt.foreign != 0 && irnd(1000) < opt.foreign) {
				// A manufacturer's CSBK (FID 0x10) with a good CRC: a third-party radio must ignore it
				uint8_t d[T3_CSBK_BYTES] = { 0x80u | 0x3Eu, 0x10, 0x5A, 0x00, 0x12, 0x34, 0x56, 0x00, 0x00, 0x01 };
				t3_crc_append(d, T3_CRC_MASK_CSBK);
				if (!silent) {
					pdu(f, t, 1, "CSBK", d, false);
				}
			} else if (!silent) {
				p.op = T3_OP_C_ALOHA;
				p.u.aloha.version = ALOHA_VER;
				p.u.aloha.nrand_wait = NRAND;
				p.u.aloha.backoff = BACKOFF;
				p.u.aloha.reg = opt.reg != 0;
				p.u.aloha.syscode = syscode;
				csbk(f, t, 1, &p, true);
			}
		}
		if (opt.slot2 != 0 && !silent && irnd(1000) < opt.slot2) {
			// Slot 2 of the TSCC carrier, half a frame later: a registration answer or an authentication challenge
			bool to_us = irnd(10) == 0;
			uint32_t ms_id = to_us ? OWN_ID : 9300000u + irnd(1000);
			t3_csbk_t q = { .lb = true };
			if (irnd(2) == 0) {
				q.op = T3_OP_C_ACKD;
				q.u.ack.info = 0;
				q.u.ack.reason = 0x44;	// a made-up ACK reason (ACK class: bit 6 set, table 7.33)
				q.u.ack.dst = ms_id;
				q.u.ack.src = T3_ID_REGI;
			} else {
				q.op = T3_OP_C_AHOY;
				q.u.ahoy.kind = T3_SK_REGISTRATION;
				q.u.ahoy.dst = ms_id;
				q.u.ahoy.src = T3_ID_AUTHI;
			}
			csbk(f, t + 30u, 2, &q, true);
			slot2_sent++;
			slot2_us += to_us && on_air;
		}
		if (frame % 4 == 0 && !silent) {
			t3_sysparms_t s = { .control = true, .model = MODEL, .flag = opt.reg != 0, .csc = (uint16_t)(frame & 0x1FFu) };
			s.netsite = (uint16_t)((NET << t3_site_bits(MODEL)) | SITE);
			slc(f, t, t3_sysparms_build(&s));
		}
	}
	fclose(f);

	// What a listen-only radio (own ID 1, monitor: every group call) should follow: group calls and individual calls
	// to it, granted at least once outside a TSCC gap, after the radio can have found the TSCC again (T_Nosig 5 s after
	// the gap starts it hunts; allow 2 s after the gap ends to camp)
	for (int i = 0; i < ncalls; i++) {
		call_t *c = &calls[i];
		bool heard = false;
		for (uint32_t t = c->start + (c->late ? 2040u : 0u); t < c->end; t += 1020u) {
			bool blocked = opt.gap_len != 0 && t >= opt.gap_start && t < opt.gap_start + opt.gap_len + 2000u;
			heard |= !blocked;
		}
		c->expect = heard && (c->group || c->dst == OWN_ID);
	}

	// The payload channel LCN 2: two voice LC headers, voice on the call's slot every 60 ms (a superframe's first
	// burst marked VOICE_A, B-E with the embedded LC), a terminator with LC, then a P_CLEAR back to the TSCC on that slot
	f = open_out(dir, "payload.jsonl");
	for (int i = 0; i < ncalls; i++) {
		const call_t *c = &calls[i];
		if (c->lcn != PAYLOAD_LCN) {
			continue;
		}
		uint8_t lc[DMR_LC_BYTES], full[DMR_LC_FULL_BYTES], frag[4][4];
		call_lc(lc, c->group, c->emergency, c->dst, c->src);
		dmr_emb_lc_encode(lc, frag);
		dmr_lc_encode_full(lc, DMR_RS_MASK_VOICE_HEADER, full);
		if (!c->nohdr) {
			burst(f, c->start, "VLC", c->slot, CC, full);
			burst(f, c->start + 60u, "VLC", c->slot, CC, full);
			vlc_sent += 2;
		}
		uint32_t t = c->start + 120u, n = 0;
		for (; t < c->end; t += 60, n++) {
			voice(f, t, (uint8_t)(n % 6), c->slot, CC, frag);
		}
		if (c->noclear) {
			continue;	// the payload channel just goes quiet: TV_Inactive must bring the radio back
		}
		dmr_lc_encode_full(lc, DMR_RS_MASK_TERMINATOR, full);
		burst(f, t, "TLC", c->slot, CC, full);
		tlc_sent++;
		t += 60u;
		t3_csbk_t p = { .lb = true, .op = T3_OP_P_CLEAR };
		p.u.clear.lpcn = T3_LPCN_NULL;
		p.u.clear.group = c->group;
		p.u.clear.dst = c->dst;
		p.u.clear.src = c->src;
		csbk(f, t, c->slot, &p, false);
	}
	fclose(f);

	// A conventional channel: voice and FID 0x10 CSBKs with a good CRC, nothing of Tier III
	f = open_out(dir, "conventional.jsonl");
	unsigned loss = opt.loss;
	opt.loss = 0;
	for (uint32_t t = 0; t < 60000u; t += 60) {
		if (t % 3000u == 0) {
			uint8_t d[T3_CSBK_BYTES] = { 0x80 | 56u, 0x10, 0, 0, 0x8A, 0xC7, 0x81, 0x8A, 0xC7, 0x82 };
			t3_crc_append(d, T3_CRC_MASK_CSBK);
			burst(f, t, "CSBK", 1, CC, d);
		} else {
			burst(f, t, (t / 60u) % 6u == 0 ? "VOICE_A" : "VOICE", 1, CC, NULL);
		}
	}
	opt.loss = loss;
	fclose(f);

	f = open_out(dir, "manifest.txt");
	fprintf(f, "# Synthetic Tier III site from simulation/t3gen (seed %u, %u s", seed0, span / 1000u);
	for (int i = 4; i < argc; i++) {
		fprintf(f, ", %s", argv[i]);
	}
	fprintf(f, "): made-up IDs and frequencies\n");
	fprintf(f, "tscc tscc.jsonl %u %u\n", tscc.rx_hz, TSCC_LCN);
	fprintf(f, "payload payload.jsonl %u\n", pay.rx_hz);
	fprintf(f, "plan %u %u %u %u %u\n", plan.base_hz, plan.first, plan.sep, plan.tx_low, plan.split_hz);
	fprintf(f, "system %u %u %u %u %u\n", MODEL, NET, SITE, T3_PAR_AB, CC);
	fprintf(f, "aloha %u %u %u %u\n", ALOHA_VER, NRAND, BACKOFF, opt.reg != 0);
	fprintf(f, "tg");
	for (unsigned i = 0; i < NTG; i++) {
		fprintf(f, " %u", tgs[i]);
	}
	fprintf(f, "\nlcn %u %u\n", PAYLOAD_LCN, OTHER_LCN);
	uint32_t ptg = 0;
	for (int i = 0; i < ncalls && ptg == 0; i++) {
		if (calls[i].lcn == PAYLOAD_LCN && calls[i].group) {
			ptg = calls[i].dst;
		}
	}
	fprintf(f, "payload_tg %u\n", ptg);
	fprintf(f, "negative conventional.jsonl %u\n", NEG_HZ);
	fclose(f);

	f = open_out(dir, "calls.tsv");	// the ground truth (simulation/t3rec.h t3truth_load)
	fprintf(f, "start_ms\tend_ms\thz\tlcn\tslot\tdst\tsrc\tgroup\temergency\texpect\tgrants\n");
	int nexp = 0, nogrant = 0;
	for (int i = 0; i < ncalls; i++) {
		const call_t *c = &calls[i];
		fprintf(f, "%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\n", c->start, c->end, c->hz, c->lcn, c->slot, c->dst,
			c->src, c->group, c->emergency, c->expect, c->grants);
		nexp += c->expect;
		nogrant += c->expect && c->grants == 0;
	}
	fclose(f);
	printf("t3gen: %d calls (%d to follow) over %u s, syscode 0x%04x, TSCC %u Hz, %u records dropped, %u corrupted, "
	       "%u other-mask, %d to follow with no intact grant -> %s\n", ncalls, nexp, span / 1000u, syscode, tscc.rx_hz,
	       dropped, corrupted, altered, nogrant, dir);
	printf("t3gen: payload channel voice LC: %u headers, %u terminators, embedded LC in every superframe\n", vlc_sent,
	       tlc_sent);
	if (opt.slot2 != 0) {
		printf("t3gen: slot 2 of the TSCC: %u registration and authentication CSBKs, %u of them intact to ID 1\n",
		       slot2_sent, slot2_us);
	}
	return 0;
}
