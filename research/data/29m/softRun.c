// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * Phase 10.14: the production soft combiner (dmrSoftComb, Patch 0014 tree) and BPTC decoder over a record stream from
 * p1014_synth.py, with ground truth. Independent of research/data/29l/fieldDiscriminator.c: the signal, the noise and
 * the traffic are made elsewhere; this file only decides and counts.
 *
 * Model chip, as in 29l (a stated limitation, not the HR_C7000): hard decision on the soft values, BPTC decode, CRC.
 * A deframed burst whose check fails is staged and taken. Two evaluations of the same records:
 *   same   the receiver checks the sender's CRC convention (a standard network)
 *   other  the receiver checks another mask than the sender used (a convention the receiver does not hold). CRC-CCITT
 *          is linear, so this equals a non-standard sender against the standard check
 *
 * Counters the radio has: taken, combined, changed, stale, valid. Counters only ground truth gives (the radio has
 * none of them): comb_right / comb_wrong (the set's decode against what was sent), same_as_chip (the set's decode
 * equals the chip's payload), kept_differs (combined, not changed, and not equal), chip_clean_wrong (the chip's own
 * BPTC decode clean but not what was sent), comb_corrected (the bits the decoder changed in the sets' hard words).
 *
 *   cc -O2 -I<overlay>/core -o softRun softRun.c <overlay>/core/dmr/fec/dmrSoftComb.c <overlay>/core/dmr/fec/dmrFec.c
 *   p1014_synth.py corpus '{...}' | softRun
 */
#include <stdio.h>
#include <string.h>
#include "dmr/fec/dmrFec.h"
#include "dmr/fec/dmrSoftComb.h"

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

static int bitOf(int i) { return i < 98 ? i : i + 68; }

typedef struct {
	dmrSoftComb_t c;
	uint16_t mask;
	unsigned bursts, deframed, chipOk, chipCleanWrong, valid, validWrong, combRight, combWrong, sameAsChip, keptDiffers, combCorrected;
} ev_t;

static int crcOk(const ev_t *e, const uint8_t *p) { return crc16(p, e->mask) == ((p[10] << 8) | p[11]); }

static void one(ev_t *e, const uint8_t *rec)
{
	const uint8_t *sent = rec + 2;
	const int8_t *v = (const int8_t *)(rec + 14);
	uint8_t hard[DMR_FEC_BURST_BYTES], pay[12], chip[12];
	e->bursts++;
	if (!rec[1]) {
		return;
	}
	e->deframed++;
	memset(hard, 0, sizeof(hard));
	for (int i = 0; i < DMR_SOFT_BITS; i++) {
		if (v[i] > 0) {
			int b = bitOf(i);
			hard[b / 8] |= (uint8_t)(0x80u >> (b % 8));
		}
	}
	memset(pay, 0, sizeof(pay));
	int dec = dmrFecBptcDecode(hard, pay) >= 0;
	if (dec && memcmp(pay, sent, 12) != 0) {
		e->chipCleanWrong++;
	}
	if (dec && crcOk(e, pay)) {
		e->chipOk++;
		return;
	}
	memcpy(chip, pay, 12);
	uint8_t tag;
	uint32_t before = e->c.st.combined;
	memcpy(dmrSoftCombStage(&e->c, &tag), v, DMR_SOFT_BITS);
	int changed = dmrSoftCombTake(&e->c, tag, 1, rec[0], pay);
	if (e->c.st.combined != before) {
		// The set just joined is the one stamped with the take count; its decode is what the combiner compared
		const dmrSoftSet_t *set = NULL;
		for (int k = 0; k < DMR_SOFT_SETS; k++) {
			if (e->c.set[rec[0]][k].n != 0 && e->c.set[rec[0]][k].used == e->c.clock) {
				set = &e->c.set[rec[0]][k];
			}
		}
		uint8_t burst[DMR_FEC_BURST_BYTES], comb[12];
		memset(burst, 0, sizeof(burst));
		for (int i = 0; set != NULL && i < DMR_SOFT_BITS; i++) {
			if (set->v[i] > 0) {
				int b = bitOf(i);
				burst[b / 8] |= (uint8_t)(0x80u >> (b % 8));
			}
		}
		int fixed = set != NULL ? dmrFecBptcDecode(burst, comb) : -1;
		if (fixed >= 0) {
			e->combCorrected += (unsigned)fixed;	// the bits the decoder changed in the set's hard word
			if (memcmp(comb, sent, 12) == 0) {
				e->combRight++;
			} else {
				e->combWrong++;
			}
			if (memcmp(comb, chip, 12) == 0) {
				e->sameAsChip++;
			} else if (!changed) {
				e->keptDiffers++;
			}
		}
	}
	if (crcOk(e, pay)) {
		e->valid++;
		e->validWrong += memcmp(pay, sent, 12) != 0;
	}
}

int main(void)
{
	static ev_t ev[2];
	uint8_t rec[210];
	ev[0].mask = 0xA5A5u;	// p1014_synth.py's default sender mask
	ev[1].mask = 0x1234u;
	dmrSoftCombInit(&ev[0].c);
	dmrSoftCombInit(&ev[1].c);
	while (fread(rec, 1, sizeof(rec), stdin) == sizeof(rec)) {
		one(&ev[0], rec);
		one(&ev[1], rec);
	}
	for (int k = 0; k < 2; k++) {
		const ev_t *e = &ev[k];
		printf("%s\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\t%u\n", k ? "other" : "same", e->bursts, e->deframed,
		       e->chipOk, (unsigned)e->c.st.taken, (unsigned)e->c.st.combined, (unsigned)e->c.st.changed,
		       (unsigned)e->c.st.stale, e->valid, e->validWrong, e->combRight, e->combWrong, e->sameAsChip,
		       e->keptDiffers, e->chipCleanWrong, e->combCorrected);
	}
	return 0;
}
