// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * Phase 10.15: what a stale receive tap does to the production soft combiner (dmrSoftComb, overlay 29fce304) and to
 * the counters Phases 10.13 and 10.14 read (taken, combined, changed). Reads p1015 records (230 octets: the chip's
 * octets from the burst received, the tap values possibly the burst before's) and runs the driver's rule: a control
 * burst whose standard CRC fails has its tap values staged and is taken with the chip's octets (hrc7000_dmr.c
 * soft_stage, hrc7000_dmr_pop). Two runs over the same records:
 *   asis    staged whatever b18 says (the driver as it is)
 *   b18     not staged when RX_TYPE_INFO b18 is clear (a guard this phase does NOT add to the firmware; a model only)
 * Prints per run: taken combined changed stale valid valid_wrong, where valid counts payloads the combiner replaced
 * that then pass the standard CRC, and valid_wrong those of them that are not what was sent in that burst
 *
 *   staleComb < records
 */
#include <stdio.h>
#include <string.h>
#include "dmr/fec/dmrSoftComb.h"

static const uint16_t kind_mask[3] = { 0xA5A5u, 0xAAAAu, 0xCCCCu };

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

typedef struct {
	dmrSoftComb_t c;
	bool guard;
	unsigned valid, valid_wrong;
} run_t;

static void one(run_t *r, const uint8_t *rec)
{
	uint8_t kind = rec[3];
	if (kind > 2) {
		return;
	}
	uint32_t rti = (uint32_t)rec[4] | (uint32_t)rec[5] << 8 | (uint32_t)rec[6] << 16 | (uint32_t)rec[7] << 24;
	uint8_t pay[12];
	memcpy(pay, rec + 10, 12);
	if (crc16(pay, kind_mask[kind]) == ((pay[10] << 8) | pay[11])) {
		return;	// the chip's own CRC passed: not staged (soft_stage)
	}
	if (r->guard && rec[8] && !(rti & (1u << 18))) {
		return;
	}
	uint8_t tag;
	memcpy(dmrSoftCombStage(&r->c, &tag), rec + 34, DMR_SOFT_BITS);
	if (dmrSoftCombTake(&r->c, tag, 1, rec[2] & 1u, pay) &&
	    crc16(pay, kind_mask[kind]) == ((pay[10] << 8) | pay[11])) {
		r->valid++;
		r->valid_wrong += memcmp(pay, rec + 22, 12) != 0;
	}
}

int main(void)
{
	static run_t run[2];
	run[1].guard = true;
	dmrSoftCombInit(&run[0].c);
	dmrSoftCombInit(&run[1].c);
	uint8_t rec[230];
	while (fread(rec, 1, sizeof rec, stdin) == sizeof rec) {
		one(&run[0], rec);
		one(&run[1], rec);
	}
	for (int k = 0; k < 2; k++) {
		const run_t *r = &run[k];
		printf("%s\t%u\t%u\t%u\t%u\t%u\t%u\n", k ? "b18" : "asis", (unsigned)r->c.st.taken, (unsigned)r->c.st.combined,
		       (unsigned)r->c.st.changed, (unsigned)r->c.st.stale, r->valid, r->valid_wrong);
	}
	return 0;
}
