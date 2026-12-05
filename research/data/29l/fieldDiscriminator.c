// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * Phase 10.13 track G: which receive-chain hypothesis can produce the field counters (research/29l section 7)?
 * Field: soft taken 1207, combined 998 (0.827), changed 202 (0.167), stale 0, valid CSBKs 0.
 *
 * A synthetic control channel: a rotation of 4 CSBKs per slot, each with an independent CRC-CCITT computed here (not by
 * the code under test). Each burst is BPTC encoded (dmrFec), sent through Gaussian noise on the tap's scale (clean bit
 * 24, clipped to 6 bits) and then decided by a model chip: hard BPTC decode plus the standard CSBK CRC. A burst the chip
 * fails goes through the real combiner (dmrSoftComb, Patch 0014 tree); its output is checked with the standard CRC.
 *
 * Hypotheses (one per run):
 *   std     the network uses the standard CSBK CRC mask; only noise
 *   keyed   the network's CRC differs from the standard check (another mask or initial value): content intact
 *   distort a systematic distortion of every burst (fixed bit positions inverted, e.g. a sync or deinterleave slip)
 *   keyedmix as keyed, but one burst in five a message sent once (grants, changing broadcasts): it joins no set
 *   wrongtype every burst sent with the MBC header mask (0xAAAA) and checked as a CSBK: a data type read wrong
 *   dcD     4FSK symbol model (research/29h): each info dibit a symbol (01 +3, 00 +1, 10 -1, 11 -3), shifted by D level
 *           steps (a carrier or AF bias error with no offset compensation), noise sigma/60 levels, sliced at 0 and +-2.
 *           Soft values from the distance to the thresholds. The errors depend on the payload and repeat exactly
 * Limitation: the chip is modeled by hard decision; the real one decodes with soft values of its own and does better.
 *
 *   cc -O2 -I<overlay>/core -o fd fieldDiscriminator.c <overlay>/core/dmr/fec/dmrSoftComb.c <overlay>/core/dmr/fec/dmrFec.c -lm
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dmr/fec/dmrFec.h"
#include "dmr/fec/dmrSoftComb.h"

static uint32_t rng = 1u;
static double uni(void) { rng = rng * 1664525u + 1013904223u; return ((rng >> 8) + 0.5) / 16777216.0; }
static double gauss(void) { return sqrt(-2.0 * log(uni())) * cos(6.283185307179586 * uni()); }

static uint16_t crc16(const uint8_t *d, uint16_t mask)
{
	unsigned crc = 0;
	for (int i = 0; i < 10; i++) {
		crc ^= (unsigned)d[i] << 8;
		for (int k = 0; k < 8; k++) {
			crc = (crc & 0x8000u) ? ((crc << 1) ^ 0x1021u) & 0xFFFFu : (crc << 1) & 0xFFFFu;
		}
	}
	return (uint16_t)(crc ^ 0xFFFFu ^ mask);
}
static int crcOk(const uint8_t *p) { return crc16(p, 0xA5A5u) == ((p[10] << 8) | p[11]); }

static int bitOf(int i) { return i < 98 ? i : i + 68; }

typedef struct { unsigned bursts, chipOk, taken, combined, changed, stale, valid, validWrong; } res_t;

static res_t run(const char *hyp, double sigma, int n, unsigned seed)
{
	static dmrSoftComb_t c;
	res_t r = { 0 };
	uint8_t msg[2][4][12];
	uint16_t mask = strncmp(hyp, "keyed", 5) == 0 ? 0x1234u : strcmp(hyp, "wrongtype") == 0 ? 0xAAAAu : 0xA5A5u;
	rng = seed;
	dmrSoftCombInit(&c);
	for (int s = 0; s < 2; s++) {
		for (int m = 0; m < 4; m++) {
			for (int k = 0; k < 10; k++) {
				msg[s][m][k] = (uint8_t)(uni() * 256);
			}
			msg[s][m][0] = 0x19;	// an Aloha-like opcode, last block, no protect flag
			uint16_t crc = crc16(msg[s][m], mask);
			msg[s][m][10] = (uint8_t)(crc >> 8);
			msg[s][m][11] = (uint8_t)crc;
		}
	}
	for (int t = 0; t < n; t++) {
		int s = t & 1, m = (t / 2) % 4;
		uint8_t once[12];
		const uint8_t *sent = msg[s][m];
		if (strcmp(hyp, "keyedmix") == 0 && uni() < 0.2) {
			for (int k = 0; k < 10; k++) {
				once[k] = (uint8_t)(uni() * 256);
			}
			once[0] = 0x19;
			uint16_t crc = crc16(once, mask);
			once[10] = (uint8_t)(crc >> 8);
			once[11] = (uint8_t)crc;
			sent = once;
		}
		uint8_t burst[DMR_FEC_BURST_BYTES], hard[DMR_FEC_BURST_BYTES], pay[12];
		int8_t v[DMR_SOFT_BITS];
		memset(burst, 0, sizeof(burst));
		dmrFecBptcEncode(sent, burst);
		memset(hard, 0, sizeof(hard));
		if (strncmp(hyp, "dc", 2) == 0) {
			double dc = atof(hyp + 2);
			for (int i = 0; i < DMR_SOFT_BITS; i += 2) {	// info bits pair into dibits (0-97, 166-263: even starts)
				int b0 = bitOf(i), b1 = bitOf(i + 1);
				int hi = (burst[b0 / 8] >> (7 - b0 % 8)) & 1, l = (burst[b1 / 8] >> (7 - b1 % 8)) & 1;
				double lev = hi ? (l ? -3.0 : -1.0) : (l ? 3.0 : 1.0);
				double x = lev + dc + sigma / 60.0 * gauss();
				double sm = -x * 12.0, sl = (fabs(x) - 2.0) * 24.0;	// + means a 1: MSB 1 below 0, LSB 1 outside +-2
				v[i] = (int8_t)(sm > 31 ? 31 : sm < -32 ? -32 : sm);
				v[i + 1] = (int8_t)(sl > 31 ? 31 : sl < -32 ? -32 : sl);
				if (v[i] > 0) {
					hard[b0 / 8] |= (uint8_t)(0x80u >> (b0 % 8));
				}
				if (v[i + 1] > 0) {
					hard[b1 / 8] |= (uint8_t)(0x80u >> (b1 % 8));
				}
			}
		}
		for (int i = 0; strncmp(hyp, "dc", 2) != 0 && i < DMR_SOFT_BITS; i++) {
			int b = bitOf(i), bit = (burst[b / 8] >> (7 - b % 8)) & 1;
			if (strcmp(hyp, "distort") == 0 && i % 7 == 3) {
				bit ^= 1;	// fixed positions inverted: 28 of 196 bits
			}
			double x = (bit ? 24.0 : -24.0) + sigma * gauss();
			v[i] = (int8_t)(x > 31 ? 31 : x < -32 ? -32 : x);
			if (v[i] > 0) {
				hard[b / 8] |= (uint8_t)(0x80u >> (b % 8));
			}
		}
		r.bursts++;
		memset(pay, 0, 12);
		int dec = dmrFecBptcDecode(hard, pay) >= 0;
		if (dec && crcOk(pay)) {
			r.chipOk++;
			continue;
		}
		uint8_t tag;
		memcpy(dmrSoftCombStage(&c, &tag), v, DMR_SOFT_BITS);
		(void)dmrSoftCombTake(&c, tag, 1, (uint8_t)s, pay);
		if (crcOk(pay)) {
			r.valid++;
			r.validWrong += memcmp(pay, sent, 12) != 0;
		}
	}
	r.taken = c.st.taken;
	r.combined = c.st.combined;
	r.changed = c.st.changed;
	r.stale = c.st.stale;
	return r;
}

int main(int argc, char **argv)
{
	int n = argc > 1 ? atoi(argv[1]) : 1250;
	int seeds = argc > 2 ? atoi(argv[2]) : 20;
	static const char *hyps[] = { "std", "keyed", "distort", "keyedmix", "wrongtype", "dc0.6", "dc0.9", "dc1.2", "dc1.5" };
	static const double sigmas[] = { 0, 4, 8, 12, 16, 20, 24, 28, 32, 40 };
	printf("hyp\tsigma\tchip_ok\ttaken\tcombined/taken\tchanged/taken\tvalid\tvalid_wrong\tstale\n");
	for (unsigned h = 0; h < sizeof hyps / sizeof hyps[0]; h++) {
		for (unsigned k = 0; k < sizeof sigmas / sizeof sigmas[0]; k++) {
			double ok = 0, tk = 0, cb = 0, ch = 0, va = 0, vw = 0, st = 0;
			for (int sd = 1; sd <= seeds; sd++) {
				res_t r = run(hyps[h], sigmas[k], n, (unsigned)(sd * 7919));
				ok += r.chipOk; tk += r.taken; cb += r.combined; ch += r.changed; va += r.valid; vw += r.validWrong;
				st += r.stale;
			}
			printf("%s\t%.0f\t%.1f\t%.1f\t%.3f\t%.3f\t%.1f\t%.1f\t%.1f\n", hyps[h], sigmas[k], ok / seeds, tk / seeds,
			       tk ? cb / tk : 0, tk ? ch / tk : 0, va / seeds, vw / seeds, st / seeds);
		}
	}
	return 0;
}
