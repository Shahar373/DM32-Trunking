// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * Phase 10.14 track C: what the software BPTC(196,96) decoder (dmrFec, Patch 0014 tree) does with a damaged standard
 * burst, against ground truth. The vectors come from p1014_synth.py (an encoder written from the standard, not
 * dmrFec's). Outcomes per trial:
 *   RIGHT        decode clean, the 12 octets are the ones sent
 *   MISCORRECT   decode clean, another codeword's octets (then: does the standard CSBK check still pass?)
 *   FAIL         the decoder reports uncorrectable
 * and, for an undamaged vector by class, the layers above the FEC (the engine's own t3_crc_ok and t3_csbk_parse):
 *   FEC_OK_CRC_BAD     valid FEC structure, the standard CSBK integrity check fails
 *   CRC_OK_PARSE_NO    valid integrity, the PDU refused as not supported (semantic)
 * Nothing here accepts anything: the checks are the production ones, unchanged, and are only counted.
 *
 * Error patterns: w random bit positions of the 196 info bits; a contiguous run of w (a fade); w errors on the dibits
 * farthest from the sync (a timing slope); and each pattern held fixed over a whole vector set (a deterministic
 * distortion repeats the same errors for the same message).
 *
 *   cc -O2 -I<overlay>/core -o bptcConfusion bptcConfusion.c <overlay>/core/dmr/fec/dmrFec.c \
 *      <overlay>/core/dmr/trunk/t3_pdu.c <overlay>/core/dmr/call/dmr_lc.c ...
 *   bptcConfusion vectors.txt [trials-per-vector]
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dmr/fec/dmrFec.h"
#include "dmr/trunk/t3_pdu.h"

static uint64_t s[2] = { 0x9E3779B97F4A7C15ull, 0xD1B54A32D192ED03ull };
static uint64_t rnd(void)	// xorshift128+
{
	uint64_t a = s[0], b = s[1];
	s[0] = b;
	a ^= a << 23;
	s[1] = a ^ b ^ (a >> 17) ^ (b >> 26);
	return s[1] + b;
}

static int bitOf(int i) { return i < 98 ? i : i + 68; }
static void flip(uint8_t *burst, int i) { int b = bitOf(i); burst[b / 8] ^= (uint8_t)(0x80u >> (b % 8)); }

static int hexv(const char *h, uint8_t *out, int n)
{
	for (int i = 0; i < n; i++) {
		unsigned v;
		if (sscanf(h + 2 * i, "%2x", &v) != 1) {
			return -1;
		}
		out[i] = (uint8_t)v;
	}
	return 0;
}

typedef struct { char cls[12]; uint8_t pay[12], burst[DMR_FEC_BURST_BYTES]; } vec_t;
static vec_t vec[20000];
static int nvec;

// kind 0 random, 1 a run, 2 the positions farthest from the sync (info bits 0.. and 195.. alternately)
static void damage(uint8_t *burst, int kind, int w)
{
	if (kind == 0) {
		uint8_t used[196] = { 0 };
		for (int k = 0; k < w;) {
			int i = (int)(rnd() % 196);
			if (!used[i]) {
				used[i] = 1;
				flip(burst, i);
				k++;
			}
		}
	} else if (kind == 1) {
		int at = (int)(rnd() % (196 - w + 1));
		for (int k = 0; k < w; k++) {
			flip(burst, at + k);
		}
	} else {
		// 2w candidate positions at the two burst edges, w of them wrong
		uint8_t used[196] = { 0 };
		int span = 2 * w > 196 ? 196 : 2 * w;
		for (int k = 0; k < w;) {
			int j = (int)(rnd() % span);
			int i = (j & 1) ? 195 - j / 2 : j / 2;
			if (!used[i]) {
				used[i] = 1;
				flip(burst, i);
				k++;
			}
		}
	}
}

int main(int argc, char **argv)
{
	if (argc < 2) {
		return 2;
	}
	int trials = argc > 2 ? atoi(argv[2]) : 20;
	FILE *f = fopen(argv[1], "r");
	char cls[16], ph[64], bh[128];
	while (f != NULL && nvec < 20000 && fscanf(f, "%15s %63s %127s", cls, ph, bh) == 3) {
		strcpy(vec[nvec].cls, cls);
		if (hexv(ph, vec[nvec].pay, 12) || hexv(bh, vec[nvec].burst, DMR_FEC_BURST_BYTES)) {
			return 3;
		}
		nvec++;
	}
	// Part 1: the layers, undamaged
	static const char *classes[] = { "std", "altcrc", "mbcmask", "fidother", "opunknown" };
	printf("# layers (undamaged vectors)\nclass\tn\tfec_right\tfec_wrong\tfec_fail\tcrc_csbk_ok\tcrc_mbc_ok\tparse_ok\n");
	for (int c = 0; c < 5; c++) {
		unsigned n = 0, right = 0, wrong = 0, fail = 0, crc = 0, mbc = 0, parse = 0;
		for (int i = 0; i < nvec; i++) {
			if (strcmp(vec[i].cls, classes[c]) != 0) {
				continue;
			}
			uint8_t pay[12];
			t3_csbk_t out;
			n++;
			if (dmrFecBptcDecode(vec[i].burst, pay) < 0) {
				fail++;
				continue;
			}
			if (memcmp(pay, vec[i].pay, 12) != 0) {
				wrong++;
				continue;
			}
			right++;
			mbc += t3_crc_ok(pay, T3_CRC_MASK_MBC_HDR);
			if (t3_crc_ok(pay, T3_CRC_MASK_CSBK)) {
				crc++;
				parse += t3_csbk_parse(pay, &out);
			}
		}
		printf("%s\t%u\t%u\t%u\t%u\t%u\t%u\t%u\n", classes[c], n, right, wrong, fail, crc, mbc, parse);
	}
	// Part 2: the decoder against error weight, standard vectors only
	static const char *kinds[] = { "random", "run", "edges" };
	printf("# decoder confusion (std vectors, %d trials each)\npattern\tw\ttrials\tright\tmiscorrect\tfail\tmiscorrect_crc_ok\n",
	       trials);
	for (int kind = 0; kind < 3; kind++) {
		for (int w = 0; w <= 60; w += (w < 16 ? 1 : w < 30 ? 2 : 10)) {
			unsigned n = 0, right = 0, mis = 0, fail = 0, misok = 0;
			for (int i = 0; i < nvec; i++) {
				if (strcmp(vec[i].cls, "std") != 0) {
					continue;
				}
				for (int t = 0; t < trials; t++) {
					uint8_t burst[DMR_FEC_BURST_BYTES], pay[12];
					memcpy(burst, vec[i].burst, sizeof(burst));
					damage(burst, kind, w);
					n++;
					if (dmrFecBptcDecode(burst, pay) < 0) {
						fail++;
					} else if (memcmp(pay, vec[i].pay, 12) == 0) {
						right++;
					} else {
						mis++;
						misok += t3_crc_ok(pay, T3_CRC_MASK_CSBK);
					}
				}
			}
			printf("%s\t%d\t%u\t%u\t%u\t%u\t%u\n", kinds[kind], w, n, right, mis, fail, misok);
		}
	}
	// Part 3: a fixed pattern over a set of messages (deterministic distortion). The worst case for "clean but wrong":
	// over many fixed patterns of weight w, the largest share of messages that decode clean to another codeword
	printf("# fixed pattern over 200 messages: 300 patterns per weight\nw\tmean_right\tmean_miscorrect\tmax_miscorrect\tmax_miscorrect_with_right_0\n");
	for (int w = 2; w <= 40; w += 2) {
		double sumR = 0, sumM = 0, maxM = 0, maxM0 = 0;
		for (int p = 0; p < 300; p++) {
			uint8_t pat[DMR_FEC_BURST_BYTES];
			memset(pat, 0, sizeof(pat));
			damage(pat, 0, w);
			unsigned n = 0, right = 0, mis = 0;
			for (int i = 0; i < nvec && n < 200; i++) {
				if (strcmp(vec[i].cls, "std") != 0) {
					continue;
				}
				uint8_t burst[DMR_FEC_BURST_BYTES], pay[12];
				for (unsigned k = 0; k < sizeof(burst); k++) {
					burst[k] = vec[i].burst[k] ^ pat[k];
				}
				n++;
				if (dmrFecBptcDecode(burst, pay) >= 0) {
					if (memcmp(pay, vec[i].pay, 12) == 0) {
						right++;
					} else {
						mis++;
					}
				}
			}
			double r = (double)right / n, m = (double)mis / n;
			sumR += r;
			sumM += m;
			if (m > maxM) {
				maxM = m;
			}
			if (right == 0 && m > maxM0) {
				maxM0 = m;
			}
		}
		printf("%d\t%.4f\t%.4f\t%.4f\t%.4f\n", w, sumR / 300, sumM / 300, maxM, maxM0);
	}
	return 0;
}
