// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
// Reference for tools/dm32-cal-decode.py: upstream's drivers/cal/baofeng/baofeng_cal.c, unmodified, built for the host.
// A page file is placed at ADDR in a 16 MB flash of 0xFF, bf_cal_load runs its own scan over it (as boards/dm32/board.c
// does at boot, copy at 0x710000), and the values are printed in the Python tool's format.
//   cal_ref PAGE ADDR
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "baofeng_cal.h"

#define SIZE 0x1000000u
static uint8_t *flash;

static bool rd(uint32_t addr, void *buf, uint32_t len)
{
	if (addr >= SIZE || len > SIZE - addr) {
		return false;
	}
	memcpy(buf, flash + addr, len);
	return true;
}

int main(int argc, char **argv)
{
	static const uint32_t freqs[] = { 136000000u, 145500000u, 155000000u, 174000000u, 220000000u, 400000000u,
					  435000000u, 470000000u, 480000000u };
	if (argc != 3) {
		fprintf(stderr, "usage: cal_ref PAGE ADDR\n");
		return 2;
	}
	flash = malloc(SIZE);
	memset(flash, 0xFF, SIZE);
	uint32_t addr = (uint32_t)strtoul(argv[2], NULL, 0);
	FILE *f = fopen(argv[1], "rb");
	if (f == NULL || fread(flash + addr, 1, 0x1000, f) != 0x1000) {
		fprintf(stderr, "cannot read %s\n", argv[1]);
		return 2;
	}
	fclose(f);
	hal_flash_t hf = { .size = SIZE, .erase_size = 0x1000, .read = rd };
	bool ok = bf_cal_load(&hf, 0x710000u);
	printf("source %s valid %d\n", bf_cal_source(), ok);
	printf("txc 0x%02X\n", bf_cal_tx_center());
	for (int t = 0; t < 4; t++) {
		printf("table%d", t);
		for (int i = 0; i < 5; i++) {
			uint16_t o = (uint16_t)(0x11D + 20 * t + 4 * i);
			printf(" %u", (unsigned)(bf_cal_byte(o) | bf_cal_byte(o + 1) << 8 | bf_cal_byte(o + 2) << 16 |
						  (uint32_t)bf_cal_byte(o + 3) << 24));
		}
		printf("\n");
	}
	uint32_t kv = 0, ku = 0;
	for (int i = 3; i >= 0; i--) {
		kv = kv << 8 | bf_cal_byte((uint16_t)(0x16D + i));
		ku = ku << 8 | bf_cal_byte((uint16_t)(0x171 + i));
	}
	printf("k_vhf %u k_uhf %u\n", (unsigned)kv, (unsigned)ku);
	for (unsigned i = 0; i < sizeof freqs / sizeof freqs[0]; i++) {
		bf_cal_power_points_t p;
		bf_cal_power(freqs[i], &p);
		printf("f %u modcal 0x%04X power %u %u %u %u levels", (unsigned)freqs[i], bf_cal_modcal(freqs[i]),
		       p.very_low, p.low, p.mid, p.high);
		for (uint8_t k = 0; k < 9; k++) {
			printf(" %u", bf_cal_power_level(freqs[i], k));
		}
		printf("\n");
	}
	free(flash);
	return 0;
}
