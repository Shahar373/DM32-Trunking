#!/bin/sh
# Checks a linked DM-32UV lab image (firmware/patches/rx-only, RFOUNDRY_LAB_NO_RF=1) for the code that keys the
# transmitter. Software evidence on the binary only: it says nothing about RF measured at the antenna.
#   tools/check-no-rf.sh rfoundry_dm32.elf
# Passes when:
#   1. the keying functions are gone from the image: no caller is left, so --gc-sections dropped them or the compiler
#      folded them away (no LTO in this build: each name is one function);
#   2. what is left of the board's keying entry points is the refusal: tx() is at most 8 bytes and calls nothing;
#      burst_on() calls nothing but pa_off().
# Needs csky-elf-nm and csky-elf-objdump on PATH.
set -eu
ELF=${1:?usage: $0 rfoundry_dm32.elf}
fail=0
syms=$(csky-elf-nm -S "$ELF")
has() { echo "$syms" | awk -v n="$1" '$NF == n { f = 1 } END { exit !f }'; }

# 1. Gone. key_tx/tx_check: the radio core's keying and its PTT/data check (core/radio/radio_sm.c). pa_select: the only
# code that drives a PA select high (boards/dm32/radio_dm32.c). hrc_rfburst_arm: arms the per-burst DMR keying.
# hrc7000_fm_tx: FM_PTT in the HR_C7000. fd6818_fm_tx_prepare/fd6818_fm_tx_cal: the FD6818's FM TX set-up.
# pa_keyup_plan: the DMR PA key-up drive plan, used only by tx()
for s in key_tx tx_check pa_select hrc_rfburst_arm hrc7000_fm_tx fd6818_fm_tx_prepare fd6818_fm_tx_cal pa_keyup_plan; do
	if has "$s"; then echo "FAIL present: $s"; fail=1; else echo "ok   absent: $s"; fi
done

body() {	# body NAME: the disassembly of every function called NAME
	csky-elf-objdump -d "$ELF" | awk -v n="<$1>:" '$2 == n { on = 1; next } on && /^$/ { on = 0 } on'
}
calls() { body "$1" | grep -oE '(bsr|jsr|jbsr|jmpi|jsri)[^<]*<[^>]+>' | sed 's/.*<\(.*\)>/\1/' | sort -u; }

# 2. The board's tx(): every local function called tx must be the refusal (dm32 has one)
n=0
for size in $(echo "$syms" | awk '$NF == "tx" && NF == 4 { print $2 }'); do
	n=$((n + 1))
	if [ $((0x$size)) -le 8 ]; then echo "ok   tx() is $((0x$size)) bytes"; else echo "FAIL tx() is $((0x$size)) bytes"; fail=1; fi
done
[ $n -gt 0 ] || { echo "FAIL no tx() found"; fail=1; }
c=$(calls tx)
if [ -z "$c" ]; then echo "ok   tx() calls nothing"; else echo "FAIL tx() calls: $c"; fail=1; fi
c=$(calls burst_on)
if [ "$c" = pa_off ]; then echo "ok   burst_on() calls only pa_off"; else echo "FAIL burst_on() calls: ${c:-?}"; fail=1; fi

[ $fail -eq 0 ] && echo "check-no-rf: PASS ($ELF)" || echo "check-no-rf: FAIL ($ELF)"
exit $fail
