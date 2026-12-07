// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
#include "capplus_rest.h"
#include "dmr/call/dmr_lc.h"

enum {
	SITE_STATUS_HEADER = 0xBE, // LB set, PF clear, CSBKO 62
	MOTOROLA_FID = 0x10,
	CSBK_CRC_MASK = 0xA5A5,
	FIRST_FRAGMENT = 0x80,
	LAST_FRAGMENT = 0x40,
	REST_CANDIDATE_MASK = 0x1F,
	MAX_VERIFIED_LSN = 4,
};

capplus_rest_result_t capplus_rest_decode(const uint8_t *pdu, size_t len, capplus_rest_t *out)
{
	if (len != 12 || pdu == NULL || out == NULL || pdu[0] != SITE_STATUS_HEADER || pdu[1] != MOTOROLA_FID) {
		return CAPPLUS_REST_NOT_TARGET;
	}
	uint16_t expected = dmr_crc_ccitt(pdu, 10) ^ CSBK_CRC_MASK;
	if (pdu[10] != (uint8_t)(expected >> 8) || pdu[11] != (uint8_t)expected) {
		return CAPPLUS_REST_BAD_CRC;
	}
	if ((pdu[2] & FIRST_FRAGMENT) == 0) {
		return CAPPLUS_REST_CONTINUATION;
	}
	// Bits 3 and 4 were zero in the observed profile. The mask keeps any
	// future use of those bits out of this profile instead of aliasing it.
	uint8_t lsn = pdu[2] & REST_CANDIDATE_MASK;
	if (lsn == 0 || lsn > MAX_VERIFIED_LSN) {
		return CAPPLUS_REST_UNSUPPORTED_LSN;
	}
	*out = (capplus_rest_t){ .lsn = lsn, .single_block = (pdu[2] & LAST_FRAGMENT) != 0 };
	return CAPPLUS_REST_OK;
}
