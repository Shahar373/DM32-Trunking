// SPDX-License-Identifier: MIT
// Copyright (c) 2026 The DM32-Trunking Authors
/*
 * Phase 10.15: a per-burst receive diagnostic, measured BEFORE soft combining, and counts gathered from it.
 * Host prototype (research/29n). Written so a diagnostic firmware build could take it as is: no allocation, no I/O,
 * no floating point, fixed RAM (sizeof(p15_diag_t), 1,536 B with the defaults; code 1,328 B for the C-SKY at -Os, the BPTC decoder not counted: the image has it).
 *
 * Per control burst (CSBK, MBC header, data header) it takes what the HR_C7000 path has at the deframe interrupt:
 * RX_TYPE_INFO, the chip's 12 payload octets (RX RAM 0x00) and the receive tap's 196 info-bit soft values (RX RAM
 * 0x48 + 68), plus the receive context the caller knows (a frequency index, the slot). It measures:
 *   corrections  the bits the software BPTC(196,96) decoder changed in the tap's hard word (the decoder's count)
 *   cw_dist      Hamming distance from that hard word to the codeword of what was decoded (re-encoded)
 *   fail         the decoder left errors it could not correct (cw_dist is then to its best guess)
 *   chip_dist    Hamming distance from the tap's hard word to the codeword of the CHIP's payload: small when the tap
 *                holds the burst the chip reported, about 98 when it holds another message
 *   fresh        RX_TYPE_INFO b18 save_soft_finish as read (when the caller has it) and the chip_dist test. A tap
 *                value is "verified" only when both agree; anything else is counted apart and kept out of the
 *                correction histogram
 * CRC: the standard check of the CHIP's payload with the data type's mask (TS 102 361-1 B.3.12), as the engine
 * makes it. The residual (received CRC xor expected) is kept in RAM only to compare: it is never in the output. The
 * output names a residual by a signature label (1, 2, ... in order of first appearance as a group's most frequent).
 *
 * Two tables. Contexts (frequency index, slot, data type): every burst, its corrections and its freshness. Signatures
 * (frequency index, slot, data type, FID octet): only CONFIDENT failures, where the tap is verified fresh, the
 * software decode is clean with at most conf_max corrections and it is the chip's codeword: a FID or residual from
 * a noisy decode would make groups of its own (measured: 16 groups full at sigma 16). Per signature group: the
 * dominant residual's share, the distinct residuals, res_same within the group. Beside it the global res_same over
 * every failure (the failure before, any group), which is what the radio's t3rx.res_same counts.
 */
#ifndef P1015_DIAG_H
#define P1015_DIAG_H

#include <stdbool.h>
#include <stdint.h>

#define P15_SOFT_BITS		196
#define P15_CTX			8	// contexts kept (frequency, slot, data type)
#define P15_GROUPS		16	// signature groups kept; failures of more are counted in grp_overflow
#define P15_CONF_MAX		2	// default conf_max: a confident burst has at most this many corrections
#define P15_RES_TRACK		6	// distinct residuals tracked per group (more: res_untracked)
#define P15_SIGS		16	// signature labels
#define P15_CHIP_AGREE		48	// chip_dist at most this: the tap holds the burst the chip reported
#define P15_HIST		6	// corrections: 0, 1-2, 3-8, 9-20, 21+, decode failed

enum { P15_KIND_CSBK, P15_KIND_MBC_HDR, P15_KIND_DATA_HDR, P15_KINDS };
// The tap's freshness as far as it can be told: b18 read or not, and the chip agreement test
enum { P15_B18_UNKNOWN, P15_B18_SET, P15_B18_CLEAR };

typedef struct {
	uint8_t freq, slot, kind;
	uint32_t n, crc_bad;
	uint32_t fresh_ok, b18_clear, chip_disagree, unverified;
	uint32_t hist[P15_HIST];		// verified-fresh bursts only
	uint32_t corr_sum;			// verified-fresh, decoded clean
	uint32_t corr_ne_dist;			// ... where the decoder's count differs from the Hamming distance
	uint32_t conf, conf_bad;		// confident bursts, and those of them whose CRC failed
} p15_ctx_t;

typedef struct {
	uint8_t freq, slot, kind, fid;
	uint32_t fail;				// confident failures
	uint32_t res_same_grp;			// ... with the residual of the group's failure before
	uint16_t res_val[P15_RES_TRACK];	// never output
	uint32_t res_cnt[P15_RES_TRACK];
	uint8_t res_used;
	uint32_t res_untracked;
	uint16_t last_res;			// never output
	bool have_last;
} p15_group_t;

typedef struct {
	p15_ctx_t c[P15_CTX];
	p15_group_t g[P15_GROUPS];
	uint8_t ctxs, groups;
	uint8_t conf_max;			// P15_CONF_MAX unless the caller sets it after p15_init
	uint32_t bursts, other_kind, ctx_overflow, grp_overflow;
	uint32_t crc_bad;
	uint32_t res_same_global;		// the radio's t3rx.res_same: the failure before, any group
	uint16_t last_res_global;		// never output
	bool have_last_global;
} p15_diag_t;

typedef struct {
	int corrections;	// -1: decode failed
	int cw_dist, chip_dist;
	bool crc_ok, fresh_verified, confident;
	uint8_t b18;
} p15_burst_t;

void p15_init(p15_diag_t *d);
// kind: P15_KIND_*; rti: RX_TYPE_INFO as read (b18), have_rti false when the caller has no b18; soft: the 196 tap
// values, positive for a 1 (dmrSoftComb's convention); chip: the chip's 12 octets. Returns the burst's measures
void p15_burst(p15_diag_t *d, uint8_t freq, uint8_t slot, uint8_t kind, bool have_rti, uint32_t rti, const int8_t *soft,
	       const uint8_t *chip, p15_burst_t *out);

typedef struct {
	uint8_t sig;		// signature label of the group's dominant residual (0: no failure)
	uint32_t dom;		// failures with the dominant residual
	uint8_t distinct;	// distinct residuals seen (P15_RES_TRACK + 1 means "more")
} p15_group_sig_t;
// The labels: the groups' dominant residuals, numbered in group order; the same residual, the same label
void p15_signatures(const p15_diag_t *d, p15_group_sig_t *out);

#endif
