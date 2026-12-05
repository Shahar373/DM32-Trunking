// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * Phase 10.14, finding C7/T7: does the soft combiner ever give the same wrong payload twice? Upstream's
 * dmrSoftCombTest testRotation checks "a wrong payload came out twice" on one random stream. Since Patch 0014 its
 * testConcurrent runs first and draws a run-dependent number of values from the shared generator, so that check sees
 * another stream each run and fails now and then. This is the same experiment with fixed seeds, many of them: a
 * rotation of 4 CSBKs per slot, 2000 bursts, the chip's payload one bit off, the production combiner.
 *
 *   cc -O2 -I<overlay>/core -o repeatWrong repeatWrong.c <overlay>/core/dmr/fec/dmrSoftComb.c <overlay>/core/dmr/fec/dmrFec.c -lm
 *   repeatWrong [seeds]
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dmr/fec/dmrFec.h"
#include "dmr/fec/dmrSoftComb.h"

static uint64_t st;
static double uni(void)	// splitmix64
{
	uint64_t z = (st += 0x9E3779B97F4A7C15ull);
	z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
	z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
	return ((z ^ (z >> 31)) >> 11) / 9007199254740992.0 + 1e-17;
}
static double gauss(void) { return sqrt(-2.0 * log(uni())) * cos(6.283185307179586 * uni()); }

int main(int argc, char **argv)
{
	int seeds = argc > 1 ? atoi(argv[1]) : 200;
	static const double sigmas[] = { 22, 24, 26, 28, 30 };
	printf("sigma\tseeds\truns_with_a_repeat\twrong_payloads\trepeats\n");
	for (unsigned k = 0; k < sizeof sigmas / sizeof sigmas[0]; k++) {
		unsigned runsRep = 0, wrongAll = 0, repAll = 0;
		for (int sd = 1; sd <= seeds; sd++) {
			static dmrSoftComb_t c;
			static uint8_t wrongs[2000][12];
			uint8_t msg[2][4][12];
			int wrong = 0, repeats = 0;
			st = (uint64_t)sd * 1000003u + (uint64_t)sigmas[k];
			dmrSoftCombInit(&c);
			for (int s = 0; s < 2; s++) {
				for (int m = 0; m < 4; m++) {
					for (int i = 0; i < 12; i++) {
						msg[s][m][i] = (uint8_t)(uni() * 256);
					}
				}
			}
			for (int t = 0; t < 2000; t++) {
				int s = t & 1, m = (t / 2) % 4;
				uint8_t burst[DMR_FEC_BURST_BYTES], tag, pay[12], guess[12];
				memset(burst, 0, sizeof(burst));
				dmrFecBptcEncode(msg[s][m], burst);
				int8_t *v = dmrSoftCombStage(&c, &tag);
				for (int i = 0; i < DMR_SOFT_BITS; i++) {
					int b = i < 98 ? i : i + 68;
					double x = (((burst[b / 8] >> (7 - b % 8)) & 1) ? 24.0 : -24.0) + sigmas[k] * gauss();
					v[i] = (int8_t)(x > 31 ? 31 : x < -32 ? -32 : x);
				}
				memcpy(guess, msg[s][m], 12);
				guess[5] ^= 0x10;
				memcpy(pay, guess, 12);
				dmrSoftCombTake(&c, tag, 0, (uint8_t)s, pay);
				if (memcmp(pay, msg[s][m], 12) != 0 && memcmp(pay, guess, 12) != 0) {
					for (int j = 0; j < wrong; j++) {
						repeats += memcmp(wrongs[j], pay, 12) == 0;
					}
					memcpy(wrongs[wrong++], pay, 12);
				}
			}
			runsRep += repeats > 0;
			wrongAll += (unsigned)wrong;
			repAll += (unsigned)repeats;
		}
		printf("%.0f\t%d\t%u\t%u\t%u\n", sigmas[k], seeds, runsRep, wrongAll, repAll);
	}
	return 0;
}
