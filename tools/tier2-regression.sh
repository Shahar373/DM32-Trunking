#!/bin/sh
# DMR Tier II regression: builds and runs, one by one, upstream's host tests that cover the conventional DMR engine
# and the DM-32UV's DMR chips, from the pinned, unmodified submodule. Nothing here touches a radio.
#   tools/tier2-regression.sh [OUT]      default OUT build/tier2-regression
# Writes OUT/results.tsv (test, exit status, seconds, result) and OUT/<test>.log; exits non-zero if any test failed.
set -eu
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${1:-$ROOT/build/tier2-regression}
T=$ROOT/upstream/RadioFoundry/tests/host
JOBS=${JOBS:-$(getconf _NPROCESSORS_ONLN 2> /dev/null || echo 2)}
# Conventional DMR: FEC and soft decoding, data and signalling, privacy, calls, receive chains, LRRP, the AMBE frame
# layer (FEC and the voice path, no codec), the radio core (DMR state machine, roaming), and the DM-32UV's HR_C7000
# and FD6818 drivers
TESTS="dmrFecTest dmrSoftBptcTest dmrSoftCombTest fecTest dmrDataTest dmrDataServiceTest dmrPrivacyTest dmrAesTest
dmrCallTest dmrRxChainTest dmrDataChainTest lrrpTest ambeFecTest ambeVoiceTest radioCoreTest roamTest
debuglinkDmrDataTest hrc7000DmrTest hrc7000AirTest hrc7000RxChainTest hrc7000RfburstTest hrc7000CodecSlotTest
hrc7000PcmTest fd6818Test"
"$ROOT/tools/check-upstream-pin.sh"
mkdir -p "$OUT"
OUT=$(cd "$OUT" && pwd)
# shellcheck disable=SC2086 # one word per test
make -C "$T" --no-print-directory -j"$JOBS" $TESTS > "$OUT/build.log" 2>&1 || { tail -30 "$OUT/build.log" >&2; exit 1; }
printf 'test\texit\tseconds\tresult\n' > "$OUT/results.tsv"
bad=0
for t in $TESTS; do
	s=$(date +%s)
	set +e
	(cd "$T" && "./$t") > "$OUT/$t.log" 2>&1
	rc=$?
	set -e
	e=$(($(date +%s) - s))
	if [ $rc -eq 0 ]; then r=PASS; else r=FAIL; bad=$((bad + 1)); fi
	printf '%s\t%d\t%d\t%s\n' "$t" "$rc" "$e" "$r" >> "$OUT/results.tsv"
	printf '%-24s %s (%ss)\n' "$t" "$r" "$e"
done
"$ROOT/tools/check-upstream-pin.sh"
echo "tier2-regression: $(echo $TESTS | wc -w) tests, $bad failed; $OUT/results.tsv"
[ $bad -eq 0 ]
