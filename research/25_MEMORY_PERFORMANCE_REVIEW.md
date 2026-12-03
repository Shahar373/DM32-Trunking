# 25 — Memory and embedded performance with the codec, and the headroom for Tier III work

**Status: review of measured and static figures. No new measurement on the radio.** Lab image `d66e63a6…`, codec
image `658c180f…` (hardware/install-kit/BASELINE.md), upstream pin `a8941a69`, 2026-12-03. Static figures are from
research/06, 08 and 19, built in this repository. Run-time figures are the owner's, firmware-reported (research/18 §6,
§8).

## 1. What was measured

| Reading | Lab image | Codec image | Threshold | Margin with codec |
|---|---|---|---|---|
| Audio task free stack (of 6,144 B) | 5,820 B | 3,700 B | ≥ 512 B (kit) | 3,188 B over the threshold; 60 % of the stack never used |
| Codec stack need on C-SKY (difference) | — | **2,120 B** | static allowance 4,096 B | the allowance is conservative by about 1,976 B |
| Least free stack, any task | 460 B | (not reported separately) | ≥ 64 B | — |
| RTOS heap least free | 4,960 B | 4,960 B | ≥ 2,048 B | 2,912 B; the codec takes nothing from the heap |
| Watchdog max idle gap | 275 ms | 284 ms | ≤ 1,000 ms | 716 ms; +9 ms (+3 %) with voice decoding |
| Voice frames | — | 594 in 198 bursts, 5 calls: 0 lost, 0 concealed, 0 CRC errors | — | — |
| Crash records | 0 | 0 | 0 | — |

The figures are one short run: 5 calls. Endurance at 1 h and 8 h (research/19 §3, R2 and R3) is **NOT RUN**.
"Least free stack" with the codec was not part of the owner's report, so it is not claimed.

## 2. Static budget (build, VERIFIED)

| Resource | Used | Size | Free | Tier III share |
|---|---|---|---|---|
| Program flash (application) | 435,768 B | 901,120 B (0x0300C000..0x030E8000) | 465,352 B | engine about 21 KB (research/06), about 11.5 KB less with `CONFIG_DMR_TRUNK_TX=n` (−9,854 B engine, −3,165 B radio core) |
| Codec slot | 95,748 B | 98,304 B (0xE8000..0x100000) | 2,556 B | — |
| RAM | 149,912 B | 211,456 B | 61,544 B | about 4 KB (`t3_ms_t` about 2.2 KB, setup 0.7 KB, two views 1.4 KB; approximate, research/06) |
| RTOS heap | stacks at start-up | 33,280 B | least free 4,960 B at run time | — |
| Modem SRAM | 6 KB | 12,128 B | the codec window reserved either way | — |

## 3. Review

1. **The codec fits with room to spare.** It uses about half its static allowance. The tightest task in the static
   check is still the idle task (120 B left, its crash-capture path), which is not on the codec path.
2. **The static check stays conservative.** We keep upstream's 4,096 B edge for `@hrc_codec` in `stack-check`: lowering
   it to 2,120 B on one short run would trade a proven margin for a single sample. If a 1 h and an 8 h run (with many
   calls and both AMBE rates the system uses) confirm the figure, a lower edge can be proposed upstream, with the
   measurement.
3. **CPU.** There is no load counter on this core. The watchdog gap (+9 ms) is the only proxy, and it shows no
   pressure. DMR voice decode adds no missed frames (0 lost, 0 concealed in 594).
4. **Heap.** It did not change with the codec. A leak would show as a falling least-free over hours (R2, R3).
5. **Headroom for the planned work.**
   - The on-radio System Manager screens (research/22 §2): about 3-5 KB flash and about 600 B RAM. They run in the `ui`
     task, with 276 B free in the static check. Its deepest path (1,592 B, the message list) must not grow, and the
     `stack-check` job in CI enforces that. These screens are design only and **not built**.
   - Any further Tier III work (for example the gap closures in research/24) is in a pinned upstream. This project
     changes nothing there.
   - Flash: 465 KB free before the codec slot. RAM: 61 KB free in the linker map; the heap's own free is smaller (4.9 KB),
     which is what limits a new task.
6. **Risks.** An encrypted call (privacy) runs `dmrPrivacyApplyBurst` through a function pointer that the static check
   does not resolve. With no key configured this path is not taken. With a key, the audio stack margin above still
   leaves about 3 KB.

## 4. Next measurements (owner, no new image needed)

| Run | Command | Pass |
|---|---|---|
| R2 with codec, 1 h | `Measure-Dm32Runtime.ps1 -Repeat 6 -IntervalSeconds 600`, DMR voice traffic | audio free ≥ 3,000 B steady; heap least free 4,960 B steady; gap ≤ 1,000 ms; 0 crash |
| R3 with codec, 8 h | `-Repeat 48 -IntervalSeconds 600` | as R2, and no reset |
| External RF of the codec image | `Record-Dm32RfTest.ps1`, both bands (research/23 §6 step 3) | every attempt PASS; firmware TX counters 0 |
