// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * Phase 10.15: the production HR_C7000 driver (drivers/modem/hrc7000/hrc7000_dmr.c) and soft combiner on arrays
 * standing in for the modem's registers and RX RAM, as tests/host/hrc7000DmrTest.c's fixture does (written again here).
 * Built against two overlay trees: 31278dd3 (the image the radio runs) and 29fce304 (Patch 0014).
 *
 * What it checks: the driver copies the receive tap (RX RAM 0x48 + 68) for a control burst whose CRC failed without
 * reading RX_TYPE_INFO b18 save_soft_finish. If the chip had not yet written the new burst's soft values (b18 clear),
 * the copy is the burst before's. Scenario, synthetic CSBKs only:
 *   1. CSBK A heard with a good CRC: its soft values in the tap, b18 set
 *   2. CSBK B, three times, the chip's octets B with two bit errors and its CRC flag set; the tap either rewritten
 *      with B's values (b18 set: "fresh") or left as it was (b18 clear: "stale")
 * Outcome per case: what the driver hands up for the B bursts, and whether it passes the standard CRC.
 * The register boundary is modeled, the chip is not: whether b18 is ever clear at the deframe interrupt on a real
 * HR_C7000 is NOT known (modem-hrc7000.md 2.7 names the bit; no measurement of its timing exists).
 *
 * Exit status 0 when the outcomes are those listed in research/29n §5 (a characterization: it fails if the driver
 * starts to read b18, or stops copying the tap, without the report being looked at).
 */
#include <stdio.h>
#include <string.h>
#include "modem/hrc7000/hrc7000_dmr.h"
#include "dmr/fec/dmrFec.h"

static uint32_t regs[0x600 / 4];
static uint8_t buf[0xA00];
static hrc7000_t dev;
static hrc7000_dmr_t eng;
static uint32_t now;

#define REG(off)	regs[(off) / 4]

static void op_rf(void *ctx, bool tx) { (void)ctx; (void)tx; }
static void op_pa_arm(void *ctx) { (void)ctx; }
static uint32_t op_now(void *ctx) { (void)ctx; return now; }
static void op_lock(void *ctx) { (void)ctx; }
static void op_unlock(void *ctx) { (void)ctx; }
static void op_notify(void *ctx) { (void)ctx; REG(C7_SYS_INTERP_LIST) = 0; }
static const hrc7000_dmr_ops_t ops = {
	.rf = op_rf, .pa_arm = op_pa_arm, .now_us = op_now, .lock = op_lock, .unlock = op_unlock, .notify = op_notify,
};

static uint16_t csbk_crc(const uint8_t *d)
{
	uint16_t crc = 0;
	for (int i = 0; i < 10; i++) {
		crc ^= (uint16_t)(d[i] << 8);
		for (int k = 0; k < 8; k++) {
			crc = (uint16_t)((crc & 0x8000u) ? ((unsigned)crc << 1) ^ 0x1021u : (unsigned)crc << 1);
		}
	}
	return (uint16_t)(crc ^ 0xFFFFu ^ 0xA5A5u);
}

static void seal(uint8_t *p)
{
	uint16_t c = csbk_crc(p);
	p[10] = (uint8_t)(c >> 8);
	p[11] = (uint8_t)c;
}

static bool crc_ok(const uint8_t *p) { return csbk_crc(p) == ((p[10] << 8) | p[11]); }

// The tap's 6-bit values for payload's clean codeword, strength 20 (hrc_soft.h: 32 and up is a 1)
static void tap_write(const uint8_t *payload)
{
	uint8_t burst[DMR_FEC_BURST_BYTES];
	memset(burst, 0, sizeof burst);
	dmrFecBptcEncode(payload, burst);
	for (int i = 0; i < 196; i++) {
		int bit = i < 98 ? i : i + 68;
		bool one = (burst[bit / 8] >> (7 - bit % 8)) & 1u;
		buf[C7_RX_RAM + 0x48 + 68 + i] = one ? (uint8_t)(64 - 20) : 20u;
	}
}

// RX_TYPE_INFO for a BS CSBK on chip slot 0, CC 2: data type 3, sync BS data; b26 the CRC flag, b18 save_soft_finish
static void deframe(bool crc_bad, bool b18)
{
	now += 30000;
	hrc7000_dmr_isr_timeslot(&eng, false);
	REG(C7_RX_TYPE_INFO) = 3u << 8 | 2u << 4 | 1u << 2 | 2u | (crc_bad ? 1u << 26 : 0u) | (b18 ? 1u << 18 : 0u);
	REG(C7_SYS_INTERP_LIST) = 1u << 3;
	hrc7000_dmr_isr_sys(&eng);
	REG(C7_SYS_INTERP_LIST) = 0;
}

// The CSBK bursts handed up since the last call: the last one's octets in got
static int bursts_up(uint8_t *got)
{
	dmr_event_t ev;
	dmr_burst_t b;
	int n = 0;
	while (hrc7000_dmr_pop(&eng, &ev, &b)) {
		if (ev.kind == DMR_EV_BURST_RX && b.kind == DMR_BURST_CSBK) {
			memcpy(got, b.payload, 12);
			n++;
		}
	}
	return n;
}

// Returns, for the three B bursts: how many came up as A (passing the CRC), as B (right), or other
static void run_case(bool stale, int *as_a, int *as_b, int *other)
{
	static dmrSoftComb_t comb;
	uint8_t a[12] = { 0x80 | 25, 0x00, 0x20, 0x04, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00 };
	uint8_t b[12] = { 0x80 | 28, 0x00, 0x5A, 0x11, 0x00, 0x7E, 0x00, 0x02, 0x00, 0x00 };
	seal(a);
	seal(b);
	memset(regs, 0, sizeof regs);
	memset(buf, 0, sizeof buf);
	now = 1000000;
	hrc7000_attach(&dev, regs, buf);
	hrc7000_dmr_init(&eng, &dev, &ops);
	dmrSoftCombInit(&comb);
	eng.soft = &comb;
	hrc7000_dmr_run(&eng);
	const dmr_config_t cfg = { .own_id = 1234, .cc = 2, .access = DMR_ACCESS_IMPOLITE, .repeater = true };
	hrc7000_dmr_configure(&eng, &cfg);
	uint8_t got[12];
	(void)bursts_up(got);
	memcpy(&buf[C7_RX_RAM], a, 12);	// 1. A, good, its values in the tap
	tap_write(a);
	deframe(false, true);
	(void)bursts_up(got);
	*as_a = *as_b = *other = 0;
	for (int k = 0; k < 3; k++) {	// 2. B three times, the chip's octets two bits off, CRC flag set
		uint8_t chip[12];
		memcpy(chip, b, 12);
		chip[4] ^= 0x10;
		chip[7] ^= 0x01;
		memcpy(&buf[C7_RX_RAM], chip, 12);
		if (!stale) {
			tap_write(b);
		}
		deframe(true, !stale);
		if (bursts_up(got) != 1) {
			(*other)++;
			continue;
		}
		if (memcmp(got, a, 12) == 0 && crc_ok(got)) {
			(*as_a)++;
		} else if (memcmp(got, b, 12) == 0) {
			(*as_b)++;
		} else {
			(*other)++;
		}
	}
	eng.soft = NULL;
}

int main(void)
{
	int fa, fb, fo, sa, sb, so;
	run_case(false, &fa, &fb, &fo);
	run_case(true, &sa, &sb, &so);
	printf("fresh tap (b18 set):   B bursts handed up as A %d, as B (repaired) %d, as given %d\n", fa, fb, fo);
	printf("stale tap (b18 clear): B bursts handed up as A %d, as B (repaired) %d, as given %d\n", sa, sb, so);
	// Expected (research/29n §5): fresh: the second and third B are repaired to B (they join the first B's set);
	// stale: the second and third B are replaced by A, which passes the standard CRC
	bool ok = fa == 0 && fb == 2 && fo == 1 && sa == 2 && sb == 0 && so == 1;
	printf("%s\n", ok ? "characterization: as recorded" : "characterization: CHANGED");
	return ok ? 0 : 1;
}
