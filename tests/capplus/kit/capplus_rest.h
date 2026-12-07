// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
#ifndef CAPPLUS_REST_H
#define CAPPLUS_REST_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
	uint8_t lsn;
	bool single_block;
} capplus_rest_t;

typedef enum {
	CAPPLUS_REST_NOT_TARGET,
	CAPPLUS_REST_BAD_CRC,
	CAPPLUS_REST_CONTINUATION,
	CAPPLUS_REST_UNSUPPORTED_LSN,
	CAPPLUS_REST_OK,
} capplus_rest_result_t;

// Accepts a complete software-verified CSBK from the observed four-LSN profile.
// Only CAPPLUS_REST_OK writes out. The caller checks burst metadata and receiver context.
capplus_rest_result_t capplus_rest_decode(const uint8_t *pdu, size_t len, capplus_rest_t *out);

#endif
