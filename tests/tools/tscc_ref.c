// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * The firmware's own receive-side decoders (pinned upstream plus the rx-only-sysmgr overlay) on the bursts that
 * tools/dmr-tscc-synth.py builds independently: tests/tools/test_tscc_synth.py compares the two line by line.
 *
 * stdin, one per line:
 *   B <66 hex: 33-byte burst>      -> B <slot type ok> <cc> <dt> <bptc corrected or -1> <12-byte payload> <crc ok>
 *                                       <parse ok> <op> <fid> <syscode> <nrand> <backoff> <version> <ms>
 *   C <6 hex: 24-bit CACH>         -> C <tact bits corrected> <at> <tc> <lcss> <17-bit payload hex>
 *   L <4 x 5 hex: payloads>        -> L <short LC ok> <28-bit SLC hex>
 *   E <24 hex: payload>            -> E <66 hex: the firmware's own BPTC encode, slot type CC 1 DT 3, no sync>
 *   G <2 hex: data>                -> G <5 hex: Golay(20,8) codeword>
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dmr/fec/dmrFec.h"
#include "dmr/fec/dmrCach.h"
#include "dmr/trunk/t3_pdu.h"

static int hexbytes(const char *s, uint8_t *out, int n)
{
	for (int i = 0; i < n; i++) {
		unsigned v;
		if (sscanf(s + 2 * i, "%2x", &v) != 1)
			return -1;
		out[i] = (uint8_t)v;
	}
	return 0;
}

static void phex(const uint8_t *b, int n)
{
	for (int i = 0; i < n; i++)
		printf("%02x", b[i]);
}

int main(void)
{
	char line[512];
	while (fgets(line, sizeof line, stdin)) {
		if (line[0] == 'B') {
			uint8_t b[DMR_FEC_BURST_BYTES], p[12];
			uint8_t cc = 0, dt = 0;
			if (hexbytes(line + 2, b, sizeof b))
				return 2;
			bool st = dmrFecSlotTypeDecode(b, &cc, &dt);
			int corr = dmrFecBptcDecode(b, p);
			bool crc = t3_crc_ok(p, T3_CRC_MASK_CSBK);
			t3_csbk_t c;
			memset(&c, 0, sizeof c);
			bool ok = t3_csbk_parse(p, &c);
			printf("B %d %u %u %d ", st, cc, dt, corr);
			phex(p, 12);
			printf(" %d %d %u %u %04x %u %u %u %06x\n", crc, ok, c.op, c.fid, c.u.aloha.syscode, c.u.aloha.nrand_wait,
			       c.u.aloha.backoff, c.u.aloha.version, (unsigned)c.u.aloha.ms);
		} else if (line[0] == 'C') {
			uint32_t bits = (uint32_t)strtoul(line + 2, NULL, 16), pay;
			uint8_t tact, at, tc, lcss;
			dmrCachDeinterleave(bits, &tact, &pay);
			int corr = dmrCachTactDecode(tact, &at, &tc, &lcss);
			printf("C %d %u %u %u %05x\n", corr, at, tc, lcss, (unsigned)pay);
		} else if (line[0] == 'L') {
			uint32_t rows[4], slc = 0;
			if (sscanf(line + 2, "%x %x %x %x", &rows[0], &rows[1], &rows[2], &rows[3]) != 4)
				return 2;
			bool ok = dmrShortLcDecode(rows, &slc);
			printf("L %d %07x\n", ok, (unsigned)slc);
		} else if (line[0] == 'E') {
			uint8_t p[12], b[DMR_FEC_BURST_BYTES];
			memset(b, 0, sizeof b);
			if (hexbytes(line + 2, p, 12))
				return 2;
			dmrFecBptcEncode(p, b);
			dmrFecSlotTypeEncode(1, 3, b);
			printf("E ");
			phex(b, sizeof b);
			printf("\n");
		} else if (line[0] == 'G') {
			printf("G %05x\n", (unsigned)dmrFecGolay2087Encode((uint8_t)strtoul(line + 2, NULL, 16)));
		}
		fflush(stdout);
	}
	return 0;
}
