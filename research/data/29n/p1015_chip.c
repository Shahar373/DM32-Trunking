// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * Phase 10.15: the model chip for p1015_gen.py's records. Reads 426-octet records (a 230-octet p1015 record whose chip
 * octets are still empty, then the 196 soft values of the burst actually received) and writes the 230-octet record
 * with the chip's octets: the hard decision of the received burst's values and the overlay's BPTC decode, as in 29l and
 * 29m. A stated limitation: the HR_C7000's own decoder is not modeled (it may decode differently on heavy damage).
 * The tap values in the record are left as the generator wrote them: they may be another burst's (a stale tap).
 */
#include <stdio.h>
#include <string.h>
#include "dmr/fec/dmrFec.h"

int main(void)
{
	uint8_t rec[230 + 196];
	while (fread(rec, 1, sizeof rec, stdin) == sizeof rec) {
		const int8_t *v = (const int8_t *)(rec + 230);
		uint8_t burst[DMR_FEC_BURST_BYTES], pay[12];
		memset(burst, 0, sizeof burst);
		for (int i = 0; i < 196; i++) {
			if (v[i] > 0) {
				int b = i < 98 ? i : i + 68;
				burst[b / 8] |= (uint8_t)(0x80u >> (b % 8));
			}
		}
		memset(pay, 0, sizeof pay);
		(void)dmrFecBptcDecode(burst, pay);
		memcpy(rec + 10, pay, 12);
		fwrite(rec, 1, 230, stdout);
	}
	return 0;
}
