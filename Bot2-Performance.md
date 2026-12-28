# Bot 2 · Day Trader
### December 28 · post-1:11 engineering — one pre-registered strict complementary-anchor challenger and fixed-time repeatability plan (research only)

Built on authenticated [artifact 18079917058](https://github.com/sjar1/swing-trading-radar/actions/runs/52365046906/artifacts/18079917058), SHA-256 `708274001c798e3f3965e9dffd5b5b48156665000f3daedc446b43ac3bdef6e3`, partial through 12:44 CT. Actual later hybrid loss vs morning 77.9% missing native anchor, 22.1% overlap. Rather than repeat unsuccessful missing-bar GETs or weaken spread/price gates, test whether a valid native five-minute range at one missing minute anchor and a valid strictly prior narrow IEX quote interval at the other can provide conservative **context direction** when neither complete native nor complete quote pair (nor original direction) exists. This is distinct from the already-tested complete native/quote union. Hypothesis locked on Dec28 development data only; today's further samples would remain discovery, not independent validation.

**New `strict_endpoint_complement_v1` (one new hypothesis, no parameter search).** Implemented in existing sparse `bot2_peer_breadth.py` and optional aggregate collection path. Uses actual transient IEX observations from already-fetched native and existing bounded quote capture, no new GET requests. Missing anchor with both sources uses the outward hull (not intersection of different price semantics), exact valid minute anchor remains exact; only add direction if endpoint intervals strictly separate, with real native evidence at one endpoint and a fresh valid narrow quote at the other. Require prior cause native_unavailable, baseline unknown, neither native/quote path separately known. Reject invalid supplied minute, native conflict, ambiguous/stale/invalid/wide quote and overlapping/touching nonpoint interval. Preserve original and baseline known directions exactly. No fabricated minute bar, minute-close mark, wider spread, use of delayed SIP as live data, trading strategy or price/risk gate change. Separate aggregate section includes incremental additions by endpoint and reference agree/disagree/unknown; fixed 375-other-peer gate, 50/60/65% breadth cells, known false/unresolved passes and joint prequote headroom alongside unchanged baseline. Offline reviewer checks exact baseline sample/aggregate identity, denominator and reference partitions, cohort containment, additions bounded by native-unavailable and appropriate fresh endpoint evidence, and rejects tampered receipts. Missing prerequisite keeps experiment unavailable without affecting the existing baseline. Synthetic three-addition example intentionally has two reference disagreements and one unknown; demonstrates more support alone is not quality.

**Authenticated offline feasibility bounds — not observed recovery.** Per-sample conservative marginal upper bound min(native-unavailable pairs, baseline-unknown pairs, fresh quote endpoints among original-missing pairs); lower bound zero. Actual archived raw price intervals/joint symbol identities unavailable, so no empirical outcome for the new algorithm, no inferred trade. 
| Sampled CT | Existing combined coverage | Remaining to 376 | Native unavailable | Fresh missing-pair endpoints | Possible new complement directions |
|---|---:|---:|---:|---:|---:|
| 8:55 | 326 | 50 | 116 | 80 | 0–80 |
| 10:50 | 379 | 0 | 66 | 227 | 0–66 |
| 12:45 | 373 | 3 | 85 | 239 | 0–85 |

Prior-only 26-stock cohort corresponding bounds 0, 0–1, 0–1, not replacement for market-wide gate. A 12:45 deficit of three is encouraging capacity, but all combined sampled breadth passes were zero in the actual receipt. No assumption the three missing names are among valid intervals or that the alternative improves profitability. Keep wide interval context hypothesis separate and unpinned; prioritize strict complement first.

**Falsifiable screening protocol before any promotion:** compare on the same sampled decision times/roster/reference, original 24-arm holdout unchanged. Lock challenger exactly as coded before first subsequent independent regular day, retain first valid closed reports, no cherry-picking/retuning. After >=5 independent regular sessions with complete relevant quote acquisition, continue research only if positive distinct incremental support in >=4 of the first 5 and at least one new full-peer-gate boundary vs fixed combined control; require zero candidate known-false or unresolved breadth passes at 50/60/65 across the same samples (no risk inference from pooled net differences), require the incremental known-reference disagreement fraction no greater than the same-sample recovered control known-reference disagreement fraction, and incremental unknown fraction no greater than the recovered control unknown fraction; undefined denominators are inconclusive. Explicitly report both counts. Any failed condition rejects this screening batch; missing/incomplete sessions not counted as wins or zeros. Even passing this diagnostic is NOT authorization, trading quality, after-cost returns, or proof of repeatability; a separate locked strategy challenger and independent outcome evaluation would be needed. Never alter original 20-day prospective clock or criteria.

**Repeatability proposal (offline only).** `bot2_peer_endpoint_review.fixed_plan`: regular-session offsets from opening, first fixed morning 25/40/55 min (8:55/9:10/9:25 CT; 24 planned requests on 500+ DIA), midday 25/130/235 min (8:55/10:40/12:25; 36), close 130/235/340 min (10:40/12:25/14:10; 36). Same maximum 3 decisions, existing 48-request cap and no time or symbol selection based on price or returns. Deduplicate shared endpoints; if the chosen decision isn't completed declare missing (do not substitute). Exclude shortened sessions. Overlap morning/midday 1 and midday/close 2 fixed boundaries, allowing actual time-matched repeated evidence, plus late-afternoon measurement. Actual current collector continues prior moving first/middle/last plan, NOT this proposal. Never pool changed rosters as identical symbol populations.

**Regression:** 491/491 final full offline regression, 159/159 exact 37-file sparse tests, and 41/41 targeted capture/peer tests passed; 3 new test methods plus expanded existing fixture assertions. Exact candidate sparse checkout 34/37 files byte-identical to current authorized pin (capture, peer breadth, peer breadth tests changed). Latest existing artifact independently reproduced as authenticated bound input. No new live capture, no paid services, no workflow/schedule/pin/credentials/orders/authorization/other bots; candidate is research-branch-only, needs separate explicit pin approval to run aggregate-only complement in existing data-only collector (one push diagnostic, same existing GET budget; fixed sampling plan remains offline). The 15:35 CT close slot is not yet due; closed regular results and actual repeatability/profitability remain unavailable, original holdout 1/20. Next verify actual close delivery marker/duplicate/gate, compare exact directional reasons and 14-date SIP fingerprints and closed roster commitment, score all 24 fixed variants with 0/1/2/3/5 cents extra round trip (2 primary) with costs/missing/net per trade/realized drawdown/day/symbol evidence as available, keep legacy/bridge separate (~45–75 min active review after artifact). If approved, empirical complement review ~15–30 min after actual receipt; subsequent independent sessions unavoidable.

### December 28 · 1:11 p.m. Central — authorized temporal diagnostic completed; missing native anchors dominate later coverage degradation (partial)

**Isolated authorization fulfilled.** [Main d38bca5](https://github.com/sjar1/swing-trading-radar/commit/d38bca5b04d06704c85316aec3248adba1f28b72) changed exactly one line in the dedicated data-only workflow: checkout pin to tested research revision `6e17df4cc1524cd9010bc7cde66f728d7514f1a2` (37/37 Git object hashes matched the exact sparse checkout; workflow blob `bf3b9dcfcdb7ed090cad72067ab00e899d8774a3`). [Push diagnostic 52365046906](https://github.com/sjar1/swing-trading-radar/actions/runs/52365046906) succeeded, actual job 161966452179 exact pin, 157/157 tests passed, bounded GET-only collection and artifact upload success; scheduled marker skipped by design. [Artifact 18079917058](https://github.com/sjar1/swing-trading-radar/actions/runs/52365046906/artifacts/18079917058) ZIP SHA-256 `708274001c798e3f3965e9dffd5b5b48156665000f3daedc446b43ac3bdef6e3` matched actual Actions metadata; single summary.json, zero orders, same frozen 500/26 snapshot. Capture at 1:07:55 CT, publication 1:11:30, matched through **12:44 CT** (255 minutes, partial, 47 entry boundaries; last completed decision 12:45). This push is NOT another morning/midday/closed scheduled attempt; 9:27 and 12:27 trusted fallback + one marker/duplicate-skip evidence remain as documented; 15:35 CT not due.

**Exact cross-time cause census:** both new temporal aggregate sections validate. Offline `bot2_peer_temporal_review.period_review` uses the actual earlier 10:40 and 12:25 boundary cutoffs, on the authenticated latest receipt, not subtraction of cumulative raw minute totals. All 43 earlier baseline/range boundary rows for BOTH groups match the prior midday receipt exactly for four alternatives, including breadth/risk margins. All four newly observed decisions 12:30–12:45 CT fail conservative full peer coverage, original data still fail 47/47. No symbol-level identity, independent day, trade or causal venue-wide inference from equal aggregates.

| Disjoint observed decision periods (CT) | 8:55–10:40 (22) | 10:45–12:25 (21) | 12:30–12:45 (4) |
|---|---:|---:|---:|
| Original IEX minute directions / available slots | 4,083/11,000 | 2,894/10,500 | 552/2,000 |
| Ordinary native close | 9,548 | 8,646 | 1,650 |
| Conservative range hybrid | 8,212 | 7,238 | 1,375 |
| Full peer gate passes, hybrid | 11/22 | 0/21 | 0/4 |
| Total required additional directions (376 distinct each) | 172 | 658 | 129 |
| Both minute anchors absent | 2,518 | 3,291 | 603 |
| Hybrid unresolved — native unavailable at required anchor | 1,452 | 1,854 | 350 |
| Hybrid unresolved — native range overlap | 1,336 | 1,408 | 275 |
| Hybrid unresolved — invalid minute / native conflict | 0 / 0 | 0 / 0 | 0 / 0 |
| SIP exact minute directions (retrospective reference) | 9,849 | 8,917 | 1,771 |
| Cohort original / hybrid / SIP exact directions | 467/540/572 of 572 | 344/474/544 of 546 | 68/95/104 of 104 |

Deficit decomposition: average unresolved native availability increased from 66.00 to 88.29 per boundary (+22.29, 77.9% of 28.61 hybrid decline); overlap from 60.73 to 67.05 (+6.32, 22.1%). Both absent minute anchors rise 114.45→156.71 per boundary. Latest four decisions 138 original, 412.50 native, 343.75 hybrid on average; 87.5 native-unavailable and 68.75 overlap per boundary. Exact native-close-known/hybrid-unresolved pairs 1,336/1,408/275 across periods, equal to overlap census; previously only bounds. Even assuming perfect restoration of either missing-native OR overlap category, count-wise capacity covers the deficit at all 21 later and all four newest failures; this is an optimistic bound only, no demonstrated recoverability, price, sign agreement or trade. No corrupt/minute-conflict issue in these pairs; native unavailability is a specific absence of qualifying inputs, NOT proof of provider outage or that all absent minutes lacked prints. Sampled times do not prove a repeatable general intraday pattern.

**Time-specific quote experiment:** 36/36 bounded requests completed, 986/3,000 universe fresh endpoints, 794 wide, 1,195 absent, 25 ambiguous; cohort 118/156 fresh; DIA 6/6 fresh. Only 8:55 common quote decision across previous and current samples, all eight alternatives' aggregate rows identical; explicitly not re-testing 10:40/12:25. New time-only samples 10:50 and 12:45:
| Sampled CT | Original minute | Hybrid range | Combined range OR quote band | Original-missing pairs both quotes fresh |
|---|---:|---:|---:|---:|
| 8:55 | 161 | 319 | 326 | 19/339 |
| 10:50 | 164 | 367 | 379 | 71/336 |
| 12:45 | 150 | 364 | 373 | 70/350 |

New 10:50 passes 376 support requirement, 12:45 misses by 3, **all 50/60/65% fixed breadth passes remain zero in these three sampled combined windows**. Combined 603 recovered directions (446 agree, 77 disagree, 80 SIP unknown); full-window hybrid 9,296 recovered (6,781 agree, 1,044 disagree, 1,471 unknown), 11/47 full gate, deficit 959. 14 conditional additional prequote context slots (7 cohort) via both DIA and peer evidence, none satisfies fixed breadth; not candidate trades. At 12:45 original-missing quote endpoints have 72/63 wide and 148/173 no fresh prior quote across first/last, so no assumption that wider bands or retries repair the three-name gap; the earliest sampled spread/absence gaps are also large. For prospective diagnostics, precommit fixed clock-time anchor pairs across subsequent regular captures (same bounded GET budget), separately from current time-only moving midpoint/last sample. Test wide validated intervals as context/shadow only, first measure reference-known disagreement and unknowns before consideration; do not widen the execution spread rule, replace price anchors, or tune entry rules to obtain trades.

**Overall quality/benchmark:** IEX vs delayed SIP minute bars universe 66,933/127,500 (52.50%) vs 118,956/127,500 (93.30%); cohort 5,526/6,630 (83.35%) vs 6,619/6,630 (99.83%). IEX native blocks 23,181/25,500, cohort 1,321/1,326; SIP 25,436/25,500 and 1,326/1,326. Common-cutoff snapshot fresh within 5s 209/500, 21/26, 4/4 benchmarks. IEX DIA 66/255 vs SIP 254/255; alternate bars zero recovered, census 165 of 189 absent bars no reported IEX trade, 24 price-excluded only. In distinct DIA quote census 7/8 pairs fresh, six agree with SIP, one disagree, one unavailable, so prior zero-known-disagreement cannot be generalized; separate three broad sample DIA quote pairs all agree, no contradiction because time sets differ. All 47 original benchmark windows incomplete (DIA only 35, others 12); original strict prequote complete 0/23,500 and 0/1,222 cohort, target minute gap 22,903/23,500 and 1,011/1,222. SIP is delayed reference only; its prior-volume input unavailable for original live-window strategy in this report. Same-day prior-only 14-date SIP cohort receipt matched midday and morning, every 2,028 slot supported on all prior dates, 28,392/28,392, digest `2bb96d3b87ce63fd34db1beb859d2c6982261c6ba8b5d3a4561941ac80174e99`. Prior cross-day mismatch remains failed; Dec24 shortened and holiday Dec25 excluded; full closed new roster commitment/lineage verification pending, no claim for new names.

**Research-only engineering:** [13131e4](https://github.com/sjar1/swing-trading-radar/commit/13131e456a98fb730ca4afd4e8ba05a49a525e05) adds an offline period reviewer and authenticated partition/cutoff/no-detail/best-case-bound tests. 488/488 regression tests passed again; exact collector 157 locally and in Actions. No additional pin changes, no extra GETs beyond the already-authorized isolated run, no strategy deployment, credentials, paid data, orders, schedule or other bot changes. Current regular holdout remains **1/20**, prior Dec23 all 24 zero completed/unknown/no-fill and $0 at 0/1/2/3/5 extra cents/share round trip, not profitability; today is partial, no new fixed/bridge/legacy score or drawdown/net-concentration inference. Next verify closed 15:35 capture after due, compare exact new boundary reason counts and 14-session fingerprints then original 24 fixed expanded arms with cost grid/unknowns/concentration/realized drawdown once admissible (45–75 min active review). Prospective no-extra-request fixed time-sampling proposal and wide interval shadow remain separate research ideas (30–60 min active engineering plus independent regular sessions); additional pin changes require separate explicit authorization. Repeatability of original data and profit not established.

### December 28 · post-midday entry-time investigation — time-of-day degradation, not lost earlier aggregates (partial)

Compared authenticated [11:03 diagnostic artifact 18069887677](https://github.com/sjar1/swing-trading-radar/actions/runs/52343148493/artifacts/18069887677) (published 11:07:18 CT; through 10:39) against [12:27 fallback artifact 18077213120](https://github.com/sjar1/swing-trading-radar/actions/runs/52361267577/artifacts/18077213120) (published 12:50:59; through 12:24) with exact authenticated frozen 500/26 roster and original ZIP digests above. Offline `bot2_peer_market_review.temporal_compare` validated both published receipts and compared disjoint boundary populations. Every one of the 22 earlier aggregate rows repeated exactly for all FOUR alternatives (original minute, native close, native envelope, hybrid range), including support/coverage/risk rows; this does not assert raw symbol identity. New 21 boundaries 10:45–12:25 CT (not an independent day) all failed conservative full peer coverage. Original requires 375 of the other 499; 376 distinct directions for all targets. No threshold change.

| Disjoint interval | Earlier 8:55–10:40, 22 boundaries | New 10:45–12:25, 21 boundaries |
|---|---:|---:|
| Universe original minute directional support | 4,083/11,000 (185.59/boundary) | 2,894/10,500 (137.81/boundary) |
| Universe ordinary native close | 9,548/11,000 (434.00/boundary) | 8,646/10,500 (411.71/boundary) |
| Conservative exact-minute + native range | 8,212/11,000 (373.27/boundary) | 7,238/10,500 (344.67/boundary) |
| Incremental hybrid recovery, no original directions lost | 4,129 (187.68/boundary) | 4,344 (206.86/boundary) |
| Full-target hybrid coverage pass; cumulative distinct deficit | 11/22; 172 | 0/21; 658 |
| Prior-only cohort original minute support | 467/572 (21.23/boundary) | 344/546 (16.38/boundary) |
| Cohort ordinary native close support | 570/572 (25.91/boundary) | 541/546 (25.76/boundary) |
| Cohort conservative hybrid support | 540/572 (24.55/boundary) | 474/546 (22.57/boundary) |

Loss decomposition: original IEX directions fell 47.78 per decision; incremental recovery actually increased 19.18 per decision (offset 40.1% of the original loss), so hybrid net decline 28.61 per decision. No evidence of earlier aggregate disappearance. Later original 106–166, native close 398–434, hybrid 324–374. Nearest full coverage 374 at 11:50 CT (two short); biggest gap 52 at noon and 12:25. Native close support itself meets all 21 full-target gates, but its changed endpoint semantics and previously measured known disagreement prohibit substituting it for minute data. Sharp marginal bounds across the new 21 boundaries: 1,408–3,262 symbol-boundary pairs have a native close direction but no conservative hybrid direction (67.05–155.33 per boundary); cohort 67–72 pairs. This is potential information, NOT demonstrated repairability or reference agreement. Same-day data do not establish a general intraday pattern or provider fault. Exact new-period SIP and raw minute availability not identified by the published same-window totals; no subtraction of raw cumulative totals as though records cannot revise.

Quote samples are not the same across captures: 8:55 and 10:40 repeated exactly; 9:45 not resampled. New 12:25 CT original 122, ordinary native close 406, hybrid 324, quote-only conservative band 197, combined range/quote 338 (14 net above hybrid, still 38 short). The 36/36 complete bounded GET batches and identical common rows rule out an evident quote collection truncation for those samples, but not time-of-day spread, absent IEX prints, range overlap or other missing inputs. Latest full-window 945 known hybrid disagreements of 7,120 identified recovered proxy/reference directions; 1,353 reference-unknown; no raw retained to attribute these by new time. DIA missing-price/census and all other original qualifications remain unchanged, zero strict original complete, no funding/trading/readiness inference, prospective holdout unchanged.

**Engineering completed on research branch only:** `temporal_compare` differentiates common/new boundaries and quote sampling changes; `bot2_peer_breadth.temporal_detail` counts both trade-price anchor statuses, mutually exclusive native range abstention reasons (unavailable, overlap, conflict or invalid anchor), exact native-close-known/hybrid-unknown intersections and matched SIP reference agreement per group/time. `temporal_quote_detail` counts first/last fresh/wide/missing/ambiguous/invalid/incomplete states for all and original-missing pairs at each sampled time. Collector emits separate optional aggregate-only sections on its existing transient IEX/SIP bars and existing bounded quote capture; NO new requests, raw publication, price imputation, strategy/risk/schedule changes. Offline reviewer validates all partitions, denominators, cohort containment, cross-diagnostic identities and sample timestamps, preserves compatibility with old receipts. New diagnostics are synthetic-tested; live root-cause breakdown remains unavailable on old artifacts. Regression results: 488/488 full local regression, 157/157 exact 37-file sparse workflow tests, 14/14 focused market peer tests passed. No existing workflow/pin edits in this batch; current authorized pin remains 3237038a26e4fd7cdc190a0630b91879c91d67c4. A separate explicit authorization is required before updating only that pin (push would trigger one isolated read-only diagnostic using existing bounded GETs). Otherwise evaluate next original pin's closed 15:35 CT receipt, compare exact new boundaries and full/prospective report separately; assess the new reason breakdown at a later approved data-only capture. Estimated active review 20–35 minutes per new valid capture; true time-of-day repeatability requires multiple independent regular sessions. Keep strict data gates; reject native-close substitution/live delayed SIP; test wider validated context envelopes separately only after actual missing-reason evidence, never for execution. No other bots, paid data, orders, credentials or strategies changed.

### December 28 · 12:53 p.m. Central — verified midday fallback and same-session repeatability, persistent coverage (partial)

**Actual delivery/pass:** 12:27 CT scheduled slot delivered by trusted overdue fallback [52361267577](https://github.com/sjar1/swing-trading-radar/actions/runs/52361267577), upstream 52361230231, delay 18 min, gate `overdue_primary_fallback` / `bounded_attempt_allowed` with 0 earlier attempts. Actual checkout `3237038a26e4fd7cdc190a0630b91879c91d67c4`, 156/156 credential-free tests and collector/upload steps success; one [attempt marker 18076383588](https://github.com/sjar1/swing-trading-radar/actions/runs/52361267577/artifacts/18076383588) and [aggregate 18077213120](https://github.com/sjar1/swing-trading-radar/actions/runs/52361267577/artifacts/18077213120) authenticated ZIP SHA-256 `ebdfbb74281adbb22af4ec29dba3bf5bbefb5ffcd6cdf7fec7cb0e7f04bba9b7`, zero orders, same verified frozen 500/26 snapshot artifact 18044576332. Capture 12:46:40 CT, aggregate published 12:50:59 CT, through **12:24 CT** (235-minute partial synchronized window, 43 entry boundaries). [Later fallback 52361989211](https://github.com/sjar1/swing-trading-radar/actions/runs/52361989211) logged `verified_slot_already_captured`, attempts 1, run 52361267577; skipped data and upload. Do not treat diagnostic/push as scheduled slot or cumulative capture as separate day. Existing collector pin unchanged.

**Data quality:** IEX/SIP universe minute 61,868/109,607 of 117,500 (52.65%/93.28%), cohort 5,094/6,100 of 6,110 (83.37%/99.84%). Fresh common-cutoff quotes <=5s 196/500, 25/26, 4/4 benchmarks (own receipt 284,25,4). Prior-only SIP cohort receipts matched earlier 11:03 diagnostic on all 14 dates and 2,028/2,028 slots, no changed day; not later-day rollover proof. IEX DIA 60/235, SIP 234/235. Census 175 missing IEX minutes: 157 no IEX print, 18 solely price-excluded; zero direct bar recovery. DIA all eight quote pairs fresh; seven agreed with SIP, one SIP direction unavailable, zero known disagreements, 35 unsampled, six DIA-only context support. Original benchmark gap at all 43 boundaries (only DIA 34, other proxy gap 9), strict original prequote complete 0/21,500 and 0/1,118 cohort. Missing target minute 20,921/21,500 and 912/1,118, peer gaps all, prior incomplete 8,626 universe, native volume missing 1,889/4. Do not equate SIP direction unknown with disagreement or confirmed pass.

**Peer data and repeatability:** offline authenticated `bot2_peer_market_review.py` validated receipt, 36/36 multi-symbol batches, 36/48 max requests, no truncation/error; 1,017/3,000 fresh quote endpoints, 764 wide, 1,195 absent, 24 ambiguous; cohort 122/156 fresh, DIA 6/6. Exact original IEX directions 6,977/21,500 (32.45%), native close 18,194, conservative range hybrid 15,450 (71.86%). Baseline full peer gate 0/43, deficit 9,191 directions; ordinary native closes pass 43/43 but 1,875 disagreements and 1,756 unknown among 11,217 extra proxy directions; hybrid passes 11/43 plus one marginal, 5,625/21,500 target slots, deficit 830. **All 22 exact overlapping boundary aggregate rows match morning** for original, native, hybrid; all 21 newly observed later boundaries fail full hybrid threshold, observed 324–374/500 (original 106–166), incremental deficit 658. Full hybrid 50/60/65 breadth pass counts 500/0/0 target slots, zero known false/unresolved passing in this partial sample, not trades. New hybrid proxy disagreement 945/7,120 identified vs SIP, 1,353 unknown, no proof of original price recovery.

| Same receipt sampled boundary (CT) | 8:55 | 10:40 | 12:25 |
|---|---:|---:|---:|
| Original IEX minute | 161 | 162 | 122 |
| Combined native range OR quote band | 326 | 398 | 338 |
| Needed for all targets | 376 | 376 | 376 |

Two overlapping quote sample aggregate rows are exactly identical to morning (326 and 398, same gate/false/unknown) — real same-session reproducibility, not independent day. New 12:25 sample short 38; combined clears 1/3, not directly comparable to earlier 2/3 because middle sample changed (9:45 was not re-tested). Combined 617 recovered proxy directions (442 agree, 71 disagree, 104 unknown); strict quote-band 177 (155/4/18), no 75% full-gate sample. Nine conditional additional complete prequote slots (five cohort) still all fail fixed breadth conditions, zero new qualifying trade claim. Wide-band offline bound yields 0–764 possible extra directions, not actual recovery or known membership at new sample. No new pin or calls. Not a closed report; original fixed 24-arm holdout remains 1/20 pending valid regular Dec28 closed. Next: investigate later-hour and opening deficits using same-source wide-interval research only with separate authorization before collector integration, and benchmark joint gaps, actual decision-time availability, independent regular repeatability. 20–40 min active analysis/engineering after evidence, 30–50 min verified close/strategy review after 15:35 slot; additional sessions required. Preserve data and execution gates, no paid data, no orders, credential/storage or other-bot changes.

### December 28 — continuous-learning and communication policy (research-only, no trading authorization)

Sam requested that strategy-level results be communicated throughout the 20 regular-session test and research improve continually, including learning from previous opportunities and outcomes. Preserve the original registered fixed 24-arm holdout without mid-course tuning or retroactive winner selection. Run a separate versioned **challenger** lane: log hypothesis, prior-only development cutoff, candidate version, rationale, falsifiable acceptance/rejection criteria, number of alternatives tried, and lock before subsequent independent walk-forward evaluation. Prior completed sessions may inform development but cannot be counted as untouched evaluation of a challenger. Record missing input/outcome and no-trade cases explicitly; keep original fixed holdout, legacy, bridge, and new proxy/challenger results distinct. Daily closed-session scoreboard reports strategy-by-strategy counts, realized net after baseline and 0/1/2/3/5 additional cents/share round trip (2c primary), incremental net, net/trade, realized daily drawdown, regime/context, best-day/symbol dependence and sample limitations. Report promising, weak or inconclusive findings, wins/losses/blocked opportunities, offline refinements and next independent test, not promises of profitability. Any future adaptive selection uses decision-time information, previously validated authorized behavior, versioned audit and rollback; hard risk, data-confidence and execution safeguards stay fixed. No unvalidated self-modifying trading rules, orders or promotions; separate trading or collector change approval required. Bot 2 Progress Reports and Continue Bot 2 development scheduled prompts updated with this policy; cadence unchanged. No other bots, credentials, storage, paid data, GitHub workflow or trading-rule change.

### December 28 · 11:11 a.m. Central — actual broad-market peer recovery results, material improvement but no launch inference (partial)

**Authorized isolated collector change and live receipt verified.** [Main 1ad618d](https://github.com/sjar1/swing-trading-radar/commit/1ad618d8039f32604b8a18686f70824713a617c2) changed exactly one existing data-only workflow pin line to tested research revision `3237038a26e4fd7cdc190a0630b91879c91d67c4`, workflow blob `67d7f206f594b589450181055508a7dcac5161d5`, 37/37 sparse Git hashes matched the locally tested checkout; no schedule/other workflow/trading modifications. [Push diagnostic 52343148493](https://github.com/sjar1/swing-trading-radar/actions/runs/52343148493) completed success, actual collect job 161891380359 logs show exact checkout and 156/156 sparse tests passed, GET-only capture and upload complete. Scheduled-attempt marker explicitly skipped (push diagnostic is not delivery of midday or close slot). [Aggregate 18069887677](https://github.com/sjar1/swing-trading-radar/actions/runs/52343148493/artifacts/18069887677) authenticated ZIP SHA-256 `457e44881ee6b1b19923372a07506c58913f505f6200b5b2ff4539feee483d9d` matches Actions metadata exactly, single summary.json; report captured 11:03:51 CT, published 11:07:18 CT, matched through **10:39 CT** (130 minutes partial, 22 aligned entry boundaries); exact existing frozen 500/26 roster hash, PAPER_DRY_RUN, zero orders. Offline `bot2_peer_market_review.py` independently audited actual original and new boundary/coverage/risk partitions, exact sample times, group/quote batch/request budget, and original native/minute counts reconciled. Existing prior SIP receipt independently matched previous 10:25 capture, all 14 dates and 2,028/2,028 supported cohort slots. Not an independent trading day or a closed holdout.

**Original data:** IEX/SIP universe minute 36,274/61,204 of 65,000, cohort 3,022/3,379 of 3,380. Unique original peer directions IEX 4,083/11,000 (37.12%), SIP 9,849/11,000, IEX cohort 467/572 vs SIP 572/572. Unchanged 375-of-499 other peers requires 376 unique directions for all targets; original gate failed every boundary, 4,189 additional genuine minute directions required. Native close 9,548/11,000 but distinct price endpoint semantics.

| Full 22-boundary reference-aligned alternative (500 target universe) | Known directions / 11,000 | Full peer-gate boundaries / 22 | Target slots reaching 75% coverage / 11,000 | Extra missing-original proxy directions: agree / disagree / SIP unknown |
|---|---:|---:|---:|---:|
| Original IEX minute | 4,083 | 0 | 0 | 0 / 0 / 0 |
| Ordinary native close | 9,548 | 22 | 11,000 | 3,815 / 918 / 732 |
| Native range only | 5,235 | 0 | 0 | 2,495 / 310 / 483 |
| Exact-minute + native range hybrid | 8,212 | 11 | 5,625 | 3,097 / 465 / 567 |

Conservative range hybrid raises aggregate proxy support to 74.65%, one further marginal boundary, exact remaining full-market deficit 172 across this full window, cohort 540/572 directions; original 4,083 remains unchanged. At fixed breadth 50/60/65 thresholds: hybrid 500/0/0 proxy passing target slots, zero known false or unresolved passes in this partial sample; ordinary native close 1,750/0/0, 500 unresolved 50% passes. Native direction disagreement among recovered identified reference 918/4,733 (19.4%), hybrid 465/3,562 (13.1%), neither a valid missing minute or tested live strategy. Passing 75% alternative support is not proven correctness, nor a qualified trade. Keep range hybrid for independent testing; reject treating ordinary native closes as exact minute replacement.

**Broad quote experiment actually completed all 36/36 batches in 36 of 48 max GETs**, no error or truncation, fixed samples 8:55, 9:45, 10:40 CT, six unique endpoint windows, all 501 roster names including DIA per timestamp. Universe 1,001/3,000 fresh within five seconds and <=0.2% spread, 869 wide, 1,098 no prior quote, 32 ambiguous. Cohort 119/156 fresh, 21 wide, 14 no quote, two ambiguous; DIA 5/6 fresh one ambiguous. No future or stale quote used, no raw retained. 982/1,500 missing original direction pairs; 597 with one original anchor, 385 neither. Among missing originals 163 pairs both fresh, 95 separated strict bands, 89 agreed with SIP and six reference unknown (zero observed disagreements on this both-fresh stratum). Mixed exact-anchor/quote band hybrid gains 158 (145 agree, 3 disagree, 10 unknown), midpoint hybrid gains 224 (189/18/17), so stricter interval reduces error but coverage alone insufficient. Neither quote-only route clears unchanged peer-coverage requirement in any sampled boundary.

| Same three sampled boundaries (CT) | 8:55 | 9:45 | 10:40 | Full coverage boundaries |
|---|---:|---:|---:|---:|
| Original IEX minute | 161 | 195 | 162 | 0/3 |
| Native range hybrid | 319 | 378 | 375 | 1/3 |
| Quote band hybrid | 183 | 251 | 242 | 0/3 |
| Combined range OR quote band with conflicts abstaining | 326 | 390 | 398 | **2/3** |
| Strict range AND quote band agreement | 176 | 237 | 219 | 0/3 |

Combined adds 596 distinct proxy observations vs original (453 agree, 70 disagree, 73 reference unknown) and +42 vs native-range hybrid on identical sampled times; 50-name deficit remains at opening sample, other two pass 376. This raises sampled full gate 0/1,500 original target slots to 1,000/1,500 (cohort 0/78 to 52/78). Combined nine *additional conditional prequote-data-complete* target stock/time slots (five cohort) when also using validated fresh DIA quote-band context; no unrelated minute/prior/native/quote requirement removed. All nine failed fixed 50/60/65 breadth passing conditions, so zero new signals or trades claimed; all variants zero observed proxy breadth passes in sampled times. Narrow both-source consensus is more accurate among identified reference (1 disagreement/106, 8 unknown) but 0/3 coverage. Do not optimize on this one day. Next scheduled captures repeat exact code/thresholds, partial vs regular closed separated.

**DIA follow-up:** IEX 37/130 eligible bars, distinct route recovered zero, 82 of 93 missing minutes no IEX print, 11 solely price-excluded, no known eligible trade. Eight of eight time-sampled missing original DIA quote pairs matched SIP (previous 7/8); 14 other boundary pairs untested. Three exact decision-time samples common to the original 8-pair plans; first had 2–3 confirmed on shared times, now all 3, change 0–1; do not pool overlapping receipts or claim 15 independent confirmations. Broad simultaneous quote-band DIA alternate has 2/3 fresh and separated, both match SIP; combined headroom above uses only matched three samples. Not prospective decision-time evidence.

**Additional no-call research and verification:** two offline modules/tests only, not sparse/live pin: `bot2_peer_market_review.py` authenticated aggregate partition and same-session time-intersection repeatability verifier; `bot2_peer_wide_band_shadow.py` tests a distinct quote-interval hypothesis for otherwise valid wide quotes solely as directional *context*, never changing execution spread, freshness, original minute, or other trading gates, never midpoint from a wide quote. Existing archive has 869 wide quote endpoints; using disjoint six sample times and original-missing/strict-quote-recovery margins, **153–869 wide endpoints** occur in the 824 unresolved original-missing pairs (at least 77 such pairs contain a wide endpoint, at most 824); potential additional proxy directions **0–824**, not actual recovery or evidence they address 50 opening names. Cohort corresponding 0–6. The synthetic wide interval experiment again demonstrates false pass even after coverage improves. Raw wide intervals not retained, cannot measure real incremental support; defer any further collector integration/pin until separately authorized and actual upcoming receipts reviewed. Existing current data-only pin unchanged. **487/487 full regression tests passed** on final files (79.528 seconds); no second diagnostic requested. No equity order, credentials, other bot, paid data, schedule, strategy change, or new prospective holdout day. Keep quote/range alternative and unchanged control separate; repeat at 12:27 CT actual slot (20–35 minutes active review after artifact), then 15:35 closed (30–50 minutes, 24 fixed arms/provenance/cost grid, history and independent day). Follow with decision-time available quote/native context timing and cross-session error/concentration review if promising. Original 24-arm fixed prospective holdout 1/20 regular days pending first verified Dec28 closed. Zero trades or unobserved inputs never profit.

### December 28 · 11:03 a.m. Central — market-wide recovery experiment prepared and authorized (research-only)

User requested the market-wide coverage problem be addressed, not the DIA gap in isolation. Latest verified partial capture through 10:04 CT: 2,870/7,500 actual distinct IEX minute directions, 2,770 more required for the unchanged 75%-of-499 peer gate at every boundary (376 unique stock directions needed for all 500 target exclusions). That's 59.83% of the 4,630 originally missing stock-boundary directions. Native range support and authentic quote alternatives are separate hypotheses, not automatically usable observed minute prices.

**New isolated diagnostic:** add no-extra-request native range evaluation for the entire matched window, plus the official [Alpaca multi-symbol historical quotes GET](https://docs.alpaca.markets/us/reference/stockquotes-1). The [Basic plan](https://docs.alpaca.markets/us/docs/about-market-data-api) supplies IEX real-time access, limited venue coverage and 200 historical calls/min; do not assume full consolidated or 500-symbol websocket access. Time-only first/middle/last eligible boundary plan, 500 frozen stocks plus DIA (no price/outcome-based name selection), aligned 15-minute endpoint pairs, balanced batches <=100, deduped endpoint times. 48 additional paced GETs maximum/100-second wall budget, <=3 pages/batch, 15-second HTTP allowance, no retries, abort on error; no partial pagination counted as observed. Each requested endpoint must use latest strictly preceding quote within 5 seconds, positive bid/ask size, uncrossed <=0.2% spread, reject ambiguity and invalid latest rather than select older. Explicit unrequested, truncated/error and no-quote counters; no raw prices/names persist. Observed minute anchors stay unchanged; compare separation of bid/ask envelopes and separately midpoint signs on missing endpoints, hybrid range or quote sign only when no contradiction, stricter both-confirmed alternative. Native and quote measurements are not generated bars. Exact full-market target-excluded 75% coverage and fixed 50/60/65% breadth bounds, retrospective SIP reference disagreement, unknown and false-pass, distinct support/additional/lost and per-boundary aggregates; actual joint DIA/peer conditional completeness only if all unrelated original inputs remain intact. No trading outcomes inferred. Original strategy quote plan, 24-arm holdout, all trading logic and safeguards unchanged. The prospective observation's necessity is >=376 genuine direction proxies per boundary; passing this engineering criterion does not prove original minute coverage, profitability, actual live reception, or authorize execution.

**Verified regression before authorized pin:** 482/482 full tests and 156/156 credential-free tests of the exact 37-file collector sparse checkout passed. Ten new tests including multi-symbol pagination, missing/error/stale/ambiguous response, budget/429/time fail-closed, route restrictions, synthetic 500-name direction coverage, false passing against SIP, preservation of existing anchors and joint-gap requirements. 31/37 sparse files byte-identical to prior authorized pin; six tested files changed, no new sparse paths needed. Shared conservative native-range helpers now in existing peer breadth module. Synthetic example 200 observed + 300 quote directions met the coverage gate yet all 500 target breadth passes contradicted SIP; do not equate novel coverage with correctness. User explicitly authorized isolated data-only pin plus one separate push diagnostic, no schedule, credential, cost, Bot1, orders, rules or other workflow edits. Actual receipt pending; record exact pin and result below once verified.

### December 28 · pre-midday engineering batch — exact peer recovery requirements, DIA joint headroom, and fixed-holdout intake

**Research-only implementation (not collector or trading deployment).** Added five offline modules and five test files on Bot 2 research branch. All use existing authenticated aggregates or synthetic fixtures; no new requests to market-data providers, no credentials, scheduled workflow or main changes, no orders. Latest actual [authorized diagnostic 52336282729 / aggregate 18065219839](https://github.com/sjar1/swing-trading-radar/actions/runs/52336282729/artifacts/18065219839) matched through 10:04 CT (95 minutes, partial), published 10:28:01 CT; [morning fallback receipt 18064976777](https://github.com/sjar1/swing-trading-radar/actions/runs/52329238278/artifacts/18064976777) through 9:24 CT (55 minutes, partial). Neither is a new closed session. Both validated against actual frozen roster; diagnostic pin remains `3756b8692019f7e0a46d47503f5d924101b25f62`. Existing live closed/prospective rules and collector sparse checkout unchanged.

**1. Exact distinct peer-data recovery budget (`bot2_peer_recovery_budget.py`).** A single stock-boundary direction occurs in N-1 full-universe target-excluded pair counts; invert them, and the overlapping subset's pair counts, to count unique directions exactly. 75% of 499 other peers requires 375 known peers; to pass for every target at one boundary requires 376 distinct stock directions, with the original gate unchanged. Tested sharp recovery-budget bounds by exhaustive small-population enumeration, including marginal-boundary and impossible-count cases.

| Partial matched sample | Entry boundaries | IEX minute directions / distinct slots | IEX native directions | SIP minute directions | IEX additional genuine directions required across all boundaries |
|---|---:|---:|---:|---:|---:|
| Dec24 morning (shortened session) | 7 | 1,415 / 3,500 | 3,108 | 3,166 | 1,217 |
| Dec28 morning | 7 | 1,311 / 3,500 | 2,976 | 3,127 | 1,321 |
| Dec28 10:25 diagnostic | 15 | 2,870 / 7,500 (38.27%) | 6,519 | 6,765 | 2,770 |

At latest cutoff, 26-name prior-only cohort has 336/390 IEX minute directions (86.15%), 390/390 native, 390/390 SIP minute. Native universe 86.92% and SIP 90.20% are distinct measures, not original IEX minute direction coverage. All 15 full-market boundaries fail the unchanged original peer coverage gate; exact aggregate deficit 2,770 genuine stock-boundary directions, 184.67 per boundary on average. Conditioning on actual matched IEX/SIP direction presence partitions and disjoint cohort/remainder, **3,649–4,363** of 7,500 observations may have native direction but no minute direction (morning 1,665–2,035 of 3,500). This is a bound on separate proxy support, not actual recovered minute direction, proof of per-boundary coverage or trading opportunities. Do not replace IEX with delayed SIP. Distinct inputs rather than repeated peer-pair counts prevent overstating usable recovery.

**2. Conservative native range envelope experiment (`bot2_peer_range_shadow.py`).** For two completed five-minute blocks, strictly disjoint observed price ranges imply direction of their observed trade sets; use exact minute anchor only where available, reject malformed/conflicting ranges, overlapping or touching nonpoint ranges abstain. Separate original minute, ordinary native-close, pure envelope and hybrid direction measurements, all at existing target-excluded 75% coverage and fixed 50/60/65% breadth thresholds. Audit directional agreement, joint unknown and false-pass relative to delayed SIP, not trading signal or imputed OHLCV. Synthetic test demonstrates even strict hybrid separation can still false-pass vs SIP. Raw per-symbol/minute highs/lows not retained in aggregate archives; empirical result unavailable, do not claim improvement. Candidate for separate data-only prospective diagnostic within existing capture inputs, subject to explicit authorization before any pin or integration change. No extra provider requests needed for hypothetical calculation.

**3. DIA quote alternative, repeatability and joint-gate limits (`bot2_dia_repeatability.py`).** Latest authenticated diagnostic: 15/15 boundaries missing original DIA minute pair; 7/8 sampled missing pairs confirmed fresh quote direction and agreed with delayed SIP, one unavailable, seven untested. Full-window confirmed 7, theoretical 7–14 if unsampled pairs tested, not 14 confirmed. Both other-benchmark context completeness and confirmed quote agreement jointly forced seven boundaries. Native DIA context also possible at seven, joint quote/native overlap unknown 0–7. Prior morning collector lacks this new DIA section, so independent same-session replicated diagnostic not established. No measured closed regular days yet. Reviewer admits first published closed capture regardless of result, flags later same-window conflict instead of selecting best, excludes shortened and partial sessions; equal same-day receipts never independent days. First Dec28 diagnostic is development evidence; for independent subsequent replication use the remaining 18 regular dates in the fixed existing manifest from Dec29 through Jan25, one first verified closed receipt per registered date, missing/conflicts explicit, no post-hoc substitutions. This is a diagnostic repeatability plan, not a new efficacy holdout or trading criterion. Distinguish retrospective snapshot quotes from actual decision-time received quotes.

Actual strict joint-gap patterns imply the seven confirmed DIA quote-context boundaries alone yield **0** additional prequote-complete slots (both groups). Under hypothetical authentic peer coverage restoration as well, conditional new complete target-slot bounds 0–308 universe and 0–130 cohort; also restoring necessary minute data: 951–3,500 universe and 182/182 cohort. These are sharp margins conditioned on the specified repair sets, still not decisions, signals, fills, or profit. Do not infer a DIA-only fix solves the market-wide gate.

**4. Snapshot batching feasibility (`bot2_quote_peer_budget.py`).** Own-batch versus final common-cutoff IEX quotes within five seconds: morning 328/500 vs 275/500 (53 extra aged names), diagnostic 277/500 vs 206/500 (71); even removing only post-receipt age penalty, holding observed response ages unchanged, short 48 and 99 names respectively versus necessary 376. Common-cutoff deficits 101 and 170. Disjoint cohort/remainder intersection gives 21–206 common-fresh names over these two actual receipt times, cohort 21–22; receipts 2,317.69 seconds apart, not the 15-minute direction pair. Thus do not claim faster batching alone recovers existing gaps; different fresh messages, request times or streaming are not bounded by this retrospective calculation. Actual decision-time quote coverage requires separate validation; not switching source or trading gates.

**5. Closed-session result provenance (`bot2_holdout_intake.py`).** Authenticated ZIP admission verifies exact artifact ownership, name, SHA-256, size and member, rejects duplicate JSON keys, partial/shortened, wrong workflow/revision, post-open frozen timestamp, ambiguous rerun, and missing actual pinned checkout/upload evidence. Existing fixed 24-arm manifest unchanged. Independently re-admitted actual [Dec23 original closed artifact 17707387306](https://github.com/sjar1/swing-trading-radar/actions/runs/51437061306/artifacts/17707387306) SHA-256 `bdf586626a207a02a320345af8f372fdc188815c25da91d6627eaef9b05733e5`, immutable workflow blob `42827fe4852bb78f3c6b70f9c0c103af93a284b1`, registered revision `1defdc2589c14bd909666708cfe44958ab58c50e`, exact collect job log checkout/upload. Valid first regular day: all 24 original core variants 0 completed trades / 0 unknown / $0 net at 0/1/2/3/5c additional round trip (2c primary); net/trade, best name/day and incremental inference unavailable, not profit. Fixed prospective holdout remains 1/20, Dec24 separately shortened, Dec28 closed report not yet available. Bridge, legacy, exploratory and altered native/quote hypotheses remain distinct. No missing outcome counted as a win.

**Regression/next:** 18 additional tests across the five new files, **472/472 full regression tests passed** on final files (66.538 seconds); exact collector sparse test suite unchanged at 146 previously verified. Engineering completed before midday, not claiming new data from a future scheduled slot. At 12:27 CT after actual completion (~20–35 min active review), verify collector slot/attempt/duplicate/actual cutoff and new DIA receipt, repeat 14 prior-session fingerprints and exact peer/quote budget with new receipt. At 15:35 CT after actual closed artifacts (~30–50 min active review), verify second regular prospective day if valid, 24 fixed arms with cost grid, concentration and realized daily drawdown, and closed SIP commitment for next independent session. Further work on range hypothesis/decision-time reception requires raw in-run inputs and separately authorized collector integration; no extra diagnostic or pin requested in this batch. Do not loosen data confidence, fill missing bars, deploy strategy, modify Bot 1, purchase data, change credentials, order or trading authorization.

### December 28 · 10:29 a.m. Central — DIA root cause verified, genuine quote-direction alternative (partial)

**Authorized diagnostic completed.** [Main commit faa42ca](https://github.com/sjar1/swing-trading-radar/commit/faa42cad27b4b768eb44919592216c3bfd8bdcc2) changed precisely one pin line in the isolated collector workflow to research revision `3756b8692019f7e0a46d47503f5d924101b25f62`; actual blob b73db1b87b909ef2fba8734d21f81537e21aa8f6, 37/37 exact sparse hashes validated. [Push run 52336282729](https://github.com/sjar1/swing-trading-radar/actions/runs/52336282729) completed success, exact checkout and 146/146 credential-free Actions tests confirmed in job log. GET-only collection and upload completed, schedule-slot attempt step skipped (push is explicitly not another morning or midday delivery). [Artifact 18065219839](https://github.com/sjar1/swing-trading-radar/actions/runs/52336282729/artifacts/18065219839) ZIP SHA-256 9459e6284a0789032765d61f0090847d254dade59c9db793f0a8904b7a9908de matched Actions metadata. Captured 10:25:22 CT, through 10:04 CT (95 minutes, partial), artifact 10:28:01 CT. Frozen identity, exact roster, both feed aggregate bounds, and zero orders verified. New `bot2_dia_review.py` independently validated actual partition, chronology, quote endpoints and request cap. Two new audit tests (legacy unavailable and malformed partitions/quote/budget/cutoff rejection); **454/454** full local regression tests passed. Offline-only reviewer, no further pin needed.

**Decisive provider-side evidence, for this window.** IEX DIA 29/95 valid (30.53%), delayed SIP 95/95. Distinct official single-symbol bars route returned all 29 identical and zero of 66 missing. Complete one-page IEX trade census, 79 trades: 58 known price-updating, 21 price-excluded. All 29 existing bars had a known price-updating trade. All 66 missing bars accounted for: **60 minutes no IEX trade reported (90.91% of gaps); six minutes solely price-excluded trades (9.09%); zero minutes with known price-updating trade or unknown condition**. This matches [Alpaca's documented aggregation rules](https://docs.alpaca.markets/us/docs/market-data-faq#how-are-bars-aggregated): the feed lacks eligible minute prints, not a demonstrated pagination, parsing, or batch-route issue. Confine claim to verified sample, not every historical gap. Do not spend further time on repetitive identical bar retries or synthesize trade bars.

**Real alternative tested successfully, not deployed.** Of 15 eligible aligned decision boundaries, original IEX DIA price pair present 0, native five-minute DIA pair present 7. Eight time-prespecified boundaries (7 untested) all had missing IEX minute pair. 16 historical IEX quote endpoints requested; 15 fresh within five seconds with positive size, uncrossed, <=0.2% spread; one ambiguous latest timestamp rejected. **7/8 sampled missing IEX pairs have genuine fresh quote-midpoint direction; 7/7 agree with matched delayed SIP trade-direction reference**, zero observed disagreements/unknown references; one quote pair unavailable. Other three IEX benchmark contexts complete at all seven, so seven DIA-only context observations possible (not trades). No claim of exactly which coincide with seven native pairs, or that unsampled seven would agree. Total 18/20 bounded additional GETs. This is a retrospective alternative measurement, not recovered OHLCV or a live executable receipt. Current strict IEX prequote still zero of 7,500 universe and 390 cohort target slots, benchmark and market-wide peer gaps on every slot. Quote repair alone cannot make a trade qualify. No strategy modification/approval.

**Other quality:** IEX/SIP universe minutes 26,880/44,805 of 47,500, cohort 2,246/2,470 of 2,470; native 8,740/9,476 of 9,500 universe, 494/494 of 494 cohort. Both benchmark and cohort quote freshness changed since morning (all four benchmarks within 2s, cohort 22/26 and universe 206/500 within 5s at common receipt). Independent morning vs new same-session SIP prior receipt **matched** all 14 per-day fingerprints and 2,028/2,028 fully supported slots; zero changed days. Not an independent regular session or rollover verification. No closed 24-arm result or changed profitability conclusion.

**Disposition:** keep all original trade-bar and peer/risk gates; prioritize the separate quote-direction hypothesis, not switching to SIP live, stale carry, removing DIA, or loosening market breadth. The proven bar root cause is venue sparsity/non-price-updating conditions in this matched sample, so additional actual ticks from IEX cannot be manufactured. Use existing newly pinned data-only diagnostics at next midday/close for reproducibility, report all missing/ambiguous pairs, agreement/disagreement/unknown against SIP, and same-time benchmark context gap headroom. Only compare independent closed regular dates; no echoing cumulative intraday receipts as additional days. Proposed research-only acceptance criteria before considering a different DIA context implementation: prespecify robust coverage of missing IEX pairs, confirm decision-time received fresh quotes (not historical retrieval), measure both direction and actual strategy-context false-pass/missing risks for fixed thresholds, independent sessions including stressful regimes, quantify incremental score/qualified signals/trade outcomes and 0/1/2/3/5c costs against unmodified reference. Do not alter the original prospective 24-arm holdout. No trading rule change without separate approval and evidence. Prior Fintel schema review already identified sampled IEX / internal intraday endpoint and unverified metered entitlement; don't repeat or assume independent source. Official [index data](https://docs.alpaca.markets/us/docs/historical-index-data) also requires a subscription. No further paid or credential-dependent route activated. Alternate future separate benchmark measurement (not the DIA instrument): price-weighted Dow constituent basket per [S&P DJI methodology](https://www.spglobal.com/spdji/en/methodology/article/dow-jones-averages-methodology//) might be investigated if fresh DIA quotes fail; needs exact dated membership, synchronous full constituent observations, and independently validated equivalence, not an approved substitution. Current priority: 20–30 min midday actual independent receipt review, 30–50 min close/regular and strategy validation dependent on artifacts; independent future sessions and actual decision-time live data remain necessary. No orders or credentials, other workflows/bots, paid data, or trading authorization changes.

### December 28 · 10:23 a.m. Central — focused DIA root-cause investigation and new bounded recovery paths

**Why repeat requests are not a fix.** Verified actual archived morning receipts: Dec23 (95 minutes) IEX DIA 23/95, direct retry 0/72, latest required missing endpoint sampled no reported trade; Dec24 (55 minutes) 18/55, retry 0/37, sampled gap contained a reported trade (eligibility unknown); Dec28 (55 minutes) 22/55, retry 0/33, sampled gap no reported IEX trade. All three used prior multi-symbol route even for a single symbol; exact same-window rereads unchanged. Dec28 SIP DIA 55/55; all benchmark snapshot quotes fresh within two seconds at common receipt, but that does not prove historical endpoint coverage. Two currently missing DIA endpoints; IEX benchmark and peer gaps simultaneously block all 3,500/182 target windows. Prior closed and partial evidence remain separate; no pooling overlapping observations. [Alpaca market data FAQ](https://docs.alpaca.markets/us/docs/market-data-faq#how-are-bars-aggregated) documents single-exchange IEX, trade-condition eligibility, and bar non-emission when no price-updating trade occurred. Other-venue SIP prints cannot repair a live IEX bar. The confirmed no-trade sample and reported-trade sample warrant a whole-window census rather than extrapolation.

**New prospective diagnostic (research code, read-only):** extend existing `bot2_gap_retry.py` and `bot2_data_capture.py` after normal feed data capture. (1) Test the genuinely distinct [single-symbol DIA bars GET](https://docs.alpaca.markets/us/reference/stockbarsingle-1) vs prior multi-symbol route at exact original IEX cutoff; compare entire population, count compatible late gains, reject revised/lost/invalid overlaps, do not merge. (2) Whole matched-window IEX DIA [trade census](https://docs.alpaca.markets/us/reference/stocktrades-1), maximum 3 pages, validated order, identity, bounds and completeness; partition all valid/missing bar minutes into no reported trades, known price-updating trade, solely documented price-excluded conditions, or unknown conditions (conservative A/B/C mapping, strictest known condition). Unknown/truncated/error data never classified as no trade; no reconstructing OHLCV. (3) At most eight evenly spaced aligned entry boundaries selected on time alone, obtain authentic same-feed DIA [historical quotes](https://docs.alpaca.markets/us/reference/stockquotesingle-1) strictly preceding the two 15-minute comparison endpoints. Both must be positive-size, uncrossed, at most five seconds old, relative ask/bid spread <=0.2%, latest quote only, no stale/future/ambiguous/crossed fallback. Compare quote-midpoint *direction*, not prices or fills, stratified by original IEX pair presence vs absence, against observed IEX and delayed SIP DIA direction. Count quote pairs, reference unknown, direction agreement/disagreement, and only-DIA context headroom with the other three IEX benchmark inputs complete; do not change original entry gates or treat quote as trade bar. This is a distinct DIA-focused test of a research hypothesis: direction observation improves without false-pass risk; actual prospective validation still required. Benchmark quote fallback in prior bridge research does not validate this exact matched decision sample. Results only aggregate counts, never price, raw rows, or signals. Bound to 20 additional GETs/65-second request-start budget, stop further requests on auth/rate limit; no retries/backoff or any broker route; no additional paid data or credentials. Use only no-cost existing data access. Authorization for **isolated data-only pin update and one push diagnostic** received after targeted tests; live pin and actual receipt to be recorded in follow-up entry after verification.

**Alternative access:** [Alpaca free IEX and stream](https://docs.alpaca.markets/us/docs/about-market-data-api) cannot synthesize non-existing IEX trades. [Streaming](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data) may improve timely quote observation but requires actual decision-time reception and cannot generate absent trade bars; don't claim historical quote availability = live reliability. [Fintel public API reference](https://api.fintel.io/) lists intraday endpoints, but API-key access is metered and endpoint/real-time entitlement not established; user already has subscription, so verify entitlement before any use, never assume free or create credentials without authorization. [Finnhub free tier](https://www.finnhub.io/pricing) and [API documentation](https://finnhub.io/docs/api) require token and permitted use/verified provider timestamp and coverage; no existing authorized key here. [Tradier sandbox FAQ](https://docs.tradier.com/brokerage-api/overview/faq) states delayed sandbox data; [Massive Basic](https://massive.com/pricing?product=stocks) provides end-of-day free data, not live consolidated minute coverage. Do not add a paid subscription, hidden data source, credential or scraping workaround. If direct bar and trade census confirm venue sparsity, authentic quote-based context is a separately tested research alternative, or separately authorized existing entitled data source; do not drop DIA or weaken safeguards.

**Tests:** 6 added DIA tests (complete census classification/half-open bounds/duplicates, alternate route agreement, latest quote selection and ambiguity, synthetic matched real API shape, budget/truncation, fixed sampling), existing data guard and integration tests expanded. 452/452 full Bot 2 regressions, 146/146 exact 37-file credential-free sparse suite passed. Verified all other 33 sparse file hashes equal previously authorized pin. Synthetic tests not actual coverage evidence. No regular closed report yet. Continue with actual diagnostic and midday/closed scheduled data as available; prove direction coverage and error counts across subsequent independent sessions, never declare profit/launch readiness from proxy or zero-trade samples.

### December 28 · 10:16 a.m. Central — morning collection, same-cutoff roster-adjusted audit (partial)

**Actual automated capture verified.** [Run 52329238278](https://github.com/sjar1/swing-trading-radar/actions/runs/52329238278) trusted overdue workflow_run fallback (upstream 52329190760, gate `bounded_attempt_allowed`, attempts 0, 18-minute delay); 140/140 exact configured tests passed. One attempt marker [18064846139](https://github.com/sjar1/swing-trading-radar/actions/runs/52329238278/artifacts/18064846139), and [aggregate 18064976777](https://github.com/sjar1/swing-trading-radar/actions/runs/52329238278/artifacts/18064976777) verified against artifact SHA-256 metadata. Capture 9:46:46 CT, aggregate published 9:48:22 CT; matched through 9:24 CT (55 minutes, partial), exact Dec28 frozen snapshot and zero orders. [Later fallback 52329980912](https://github.com/sjar1/swing-trading-radar/actions/runs/52329980912) logged `verified_slot_already_captured`, attempts 1, original run 52329238278; skipped capture and upload. The earlier premarket push is separate, not another slot. Midday 12:27 and closed 15:35 CT not yet due.

**Descriptive equal-window comparison** against [Dec24 morning report 17780793159](https://github.com/sjar1/swing-trading-radar/actions/runs/51617719953/artifacts/17780793159) at the same 55-minute matched cutoff. Dec23 morning [17683243308](https://github.com/sjar1/swing-trading-radar/actions/runs/51381385597/artifacts/17683243308) covers 95 minutes, so do not compare directly or pretend to truncate its aggregate. Dec24 is shortened, excluded from regular holdout/history. Frozen populations validated independently; 496/500 names and just 8/26 *actual* cohort names overlap.

| Metric | Dec24 | Dec28 |
|---|---:|---:|
| IEX universe minute | 16,487/27,500 (59.95%) | 15,347/27,500 (55.81%) |
| IEX cohort minute | 1,234/1,430 (86.29%) | 1,304/1,430 (91.19%) |
| IEX universe native five-minute | 5,133/5,500 (93.33%) | 5,013/5,500 (91.15%) |
| IEX cohort native five-minute | 284/286 (99.30%) | 286/286 (100%) |
| SIP universe minute | 26,090/27,500 (94.87%) | 25,905/27,500 (94.20%) |
| SIP cohort minute | 1,424/1,430 (99.58%) | 1,430/1,430 (100%) |
| DIA IEX minute | 18/55 | 22/55 |
| IEX cohort quotes ≤5s at own receipt | 23/26 | 25/26 |
| IEX universe quotes ≤5s at own receipt | 338/500 | 328/500 |

New offline `bot2_same_cutoff.py` computes sharp shared-name presence/change bounds from validated aggregate margins, without assuming that coverage belongs to the same symbols. For the 496 common universe names the IEX minute change is **-1,360 to -920 slots** (negative under every allocation); native change -164 to -76. For 8 shared cohort names the minute change could be **-126 to +196 slots** (not identified), native 0 to +2. DIA +4 observed minutes is exact, but 33 missing on IEX vs zero SIP. Current priority-final quote batch: cohort 22/26 within 2s and 25/26 within 5s at the common cutoff; universe 87/500 and 275/500; all four benchmarks within 2s. Prior Dec24 has no comparable common-cutoff quote measure; don't compare its own-receipt metric to today's common-cutoff metric. Same-window reread IEX cohort: 1,304 identical valid and 126 both absent minutes, all 286 native identical valid; benchmarks 187 identical valid and 33 both absent minutes, 43 native identical valid and one both absent. SIP cohort/benchmarks all valid identical. Within-capture reproducibility does not mean complete data or independent days.

**Joint-gap/market context.** IEX strict prequote complete 0/3,500 universe and 0/182 cohort; benchmark and strict peer gaps at *all* 3,500/182, minute gaps at 3,326/117, native-volume missing 242/0, prior-volume incomplete 1,005/0. Single repair cannot unlock a slot. Exact hypothetical restoration of benchmark + peer coverage would leave 174/3,500 and 65/182 complete prequote slots; all three (minute, benchmark, peer) 2,388/3,500 and 182/182. These are engineering ceilings, not candidates or trades. Seven bounded IEX single-name retries recovered zero of 242 originally missing minutes (DIA 33, cohort 54, others 155); both DIA endpoint gaps remain. Native coverage gate passes all observations but strict native market breadth 50/60/65% passes only 750/0/0 universe slots (500 of 750 unresolved vs SIP), 34/0/0 cohort (26 unresolved). Native-cohort proxy alone false passes 500/522/1,000 universe slots vs known SIP failure; no sole-peer recovery headroom at any threshold. Retain strict gates; do not replace IEX with delayed SIP or use the cohort or observed-only breadth as market-wide direction.

**SIP prior-only volume:** 14 correct regular dates, 28,392/28,392 positive day-slot observations and every 2,028/2,028 cohort slot has all 14 prior days. Receipt digest 2bb96d3b87ce63fd34db1beb859d2c6982261c6ba8b5d3a4561941ac80174e99 on exact current frozen roster. Premarket push had no receipt, so independent same-day repeat still pending. Closed full-roster and path fingerprints unavailable until regular close; original Dec23→Dec24 commitment mismatch remains failed, no retroactive pass. Dec28 prior-roster churn already documented below, new names not yet verified. No new closed 24-arm report at morning cutoff; no profit or incremental holdout inference. Dec24 shortened descriptive zero-trades result remains separate, prospective regular holdout 1/20.

**Engineering:** three newly added tests (exhaustive shared-population sharpness, churn uncertainty, validated chronology/equal cutoff/unavailable inputs); **446/446** full offline Bot 2 tests passed. Research-only comparator, no new pin/workflow edits or live requests. Next at midday: confirm marker/receipt/duplicate skip, compare same-session history digest and new joint/quote and coverage receipts (20–35 min active). After regular close: verify path-fingerprint and prior rolling commitment with bounded removed names, closed artifact and all 24 fixed variants with 0/1/2/3/5c extra round-trip stress, missing outcomes, net/trade, realized daily drawdown, symbol/day sensitivity; keep legacy/bridge separate (45–75 min active, dependent on actual artifacts). Repeatability and profit remain unproven. No paid data, credentials, orders, trading authorization, rule deployment, other bot or workflow changes.

### December 28 · 8:36 a.m. Central — matched-feed missing-data bounds (offline)

New offline `bot2_feed_overlap.py` audits a matched-cutoff frozen receipt and publication chronology, exact universe/cohort/benchmark denominators, valid-minute vs complete-block feasibility, and native-block partitions. It computes sharp marginal-only bounds on the four cross-feed presence cells (both usable, SIP only, IEX only, neither) with no independence assumption. Stratify by the disjoint prior-only cohort and remaining universe, and by each benchmark. This avoids claiming an exact symbol/minute match from aggregate totals. Waiting or unavailable feed inputs stay unavailable, and each capture remains separate. The new reader has no networking or live collector dependency.

Actual Dec23 regular and Dec24 shortened closed quality archives (previously verified exact ZIPs and frozen identities), **delayed SIP usable but IEX unusable**:

| Matched period / population | Individual minute slots | Native five-minute slots | Complete five-minute blocks built from minutes |
|---|---:|---:|---:|
| Dec23 regular, 500 stocks | 75,466–85,578 / 195,000 | 3,014–3,028 / 39,000 | 24,855–30,644 / 39,000 (stratified) |
| Dec23 26-name cohort | 1,969–2,007 / 10,140 | 12 / 2,028 | 1,083–1,120 / 2,028 |
| Dec24 shortened, 500 stocks | 37,815–42,933 / 105,000 | 1,334–1,345 / 21,000 | 13,224–16,857 / 21,000 |
| Dec24 26-name cohort | 912–941 / 5,460 | 4 / 1,092 | 539–564 / 1,092 |

DIA exact bounds: 298–300 of 390 regular minutes usable only on delayed SIP (IEX present 90, SIP present 388); 150/210 shortened minutes usable only on delayed SIP (IEX present 60, SIP present 210). Dec23 universe both-unusable minutes remain 0–10,112; cohort 0–38. Dec24 universe both-unusable 0–5,118; cohort 0–29. Separate stratification sharpened the Dec23 complete-minute-block upper SIP-only bound from 31,515 to 30,644 and lower joint-usable bound from 0 to 871. These counts quantify the minimum venue/feed coverage discrepancy even without raw matched identities; they do not prove why records were missing or promise that retrying IEX can recover them. Existing actual same-feed gap retry evidence remains unchanged. Delayed SIP is not live execution data. Do not replace IEX bars, relax entry checks, or infer trade outcomes.

Four new tests (including exhaustive binary populations through size four for sharp bounds, disjoint stratification, malformed partitions/denominators, frozen identity, cutoff, and explicit missing/waiting states) passed; **443/443** full Bot 2 regression tests passed. Applied reader to actual Dec28 8:28 CT pre-market push receipt; comparison correctly unavailable, no matched feed. Morning slot not yet due. Change is offline only, no pin needed; authorized live data-only pin remains 2dedbe7, no main/workflow, credential, paid data, order, strategy or other-bot changes. Use on today's morning/cutoff artifacts as they become available; next scheduled progress review will verify delivery, data coverage, prior SIP and peer context, keeping partial vs closed and regular vs shortened sessions separate. No new 24-arm P&L or holdout observation.

### December 28 · 8:31 a.m. Central — authorized data-only pin, frozen universe, and cohort lineage

**Authorized activation completed.** User approved isolated data-only diagnostics integration. Exact 37 sparse Git blobs matched research revision `2dedbe7c2b79bba14f819c4e7a195c50f6dab0cf`; re-ran **140/140** exact configured tests. Reviewed four-commit diff from old pin (Bot 2 capture/commitment/offline diagnostics/tests/docs only). [Main commit 07f14a1](https://github.com/sjar1/swing-trading-radar/commit/07f14a1e6d7996c1a8893888b98ffe1fd2a8d4e4) changes exactly one line in `.github/workflows/bot2-data-quality.yml`: pin 4892574 → 2dedbe7. Non-force ref lease succeeded; verified main workflow blob dae186ad53fb46d6253a57af3e8af8c89b4fc5a4. No schedule, credentials, storage, paid data, trading rules, other workflows or Bot 1 changes.

[Actual push run 52315226508](https://github.com/sjar1/swing-trading-radar/actions/runs/52315226508) checked out the exact new revision, passed all 140 credential-free Actions tests and downloaded the verified frozen snapshot. [Aggregate 18056794271](https://github.com/sjar1/swing-trading-radar/actions/runs/52315226508/artifacts/18056794271) SHA-256 9610fdc007cae4d996ff34260d70f846989b6e26cbf510af09b29bbf13beb950 matched metadata. Captured 8:28:46 CT (before open), `waiting_for_matched_feed`, through null, no feed rows or temporary capture files, zero orders, snapshot ID eea9d0a79cf453b160ab0a9cdf77bdbbbc52b5ce3d478fc1e5a7c36efdc495b0. Push is a separate diagnostic, not scheduled slot delivery; attempt step skipped. All three exact Dec28 slot-marker names have zero artifacts as of 8:30 CT; scheduled 9:27/12:27/15:35 slots not yet due. Actual new SIP volume-path probe intentionally does not run before a full regular delayed close.

**Today's frozen data verified.** [Frozen artifact 18044576332](https://github.com/sjar1/swing-trading-radar/actions/runs/52281193335/artifacts/18044576332) from trusted successful expanded main workflow_run, frozen 5:05:18 and published 5:05:19 CT, exact digest 71a5b1f0975a638ebf321947d158b2998e2f20bb7d9cf5c70fbb3f0e4d5cccdf matched. 500 stocks, 26 prior-only diagnostic names, full 390-minute regular day, exact 14 dates Dec4,7–11,14–18,21–23. Dec24 early close and Dec25 holiday excluded. All five frozen/old aggregate ZIP hashes revalidated. Prior IEX five-minute availability: 515,234/546,000 positive rows (94.37%) over 500 names; 24,243/39,000 slots (62.16%) supported across all 14 dates, 18,805/32,000 entry-boundary slots (58.77%), 322/500 opening slots. Selected cohort 28,392/28,392 positive historical rows, 2,028/2,028 full and 1,664/1,664 entry slots fully supported, 26/26 opening. These are historical volume counts, not today's live minute coverage, SIP verification or trade eligibility.

| Original prior roster | Current overlap | New names unverified against old SIP commitment | Removed |
|---|---:|---|---|
| Dec23 universe | 493/500 | ANGX CSIQ JEF KDK METC RLX XIFR | AM BWA CUBE GAU LULU PRGO RSKD |
| Dec23 cohort | 15/26 | CORZ NVTS ONON PL PTEN PURR QBTS RGTI RIOT SLS SMR | AG APTV BMNR COLD CPB FHB FIG GLXY HBM MOS NCLH |
| Dec24 universe | 496/500 | CYTK KDK METC XIFR | PMT PRGO RSKD VGZ |
| Dec24 cohort | 8/26 | FPS FRVO GAP HIMS HL INFQ IREN LYFT NVTS ONON PL PTEN PURR QBTS RGTI RIOT SLS SMR | AA ABSI AG AMPX APTV ASST AUR AVTR BB BMNR BRBR BTDR CLSK COLB COLD COMP CRGY CTVA |

Dec23 is the last regular session and both published commitments specify today's prior dates. Seven removed names fit existing 26-name bounded recovery; no actual SIP reread or certified overlap yet. Dec24 is a separate shortened-session commitment; original Dec23-to-Dec24 mismatch remains failed. Do not substitute a new roster or count new names as verified.

**New engineering/actual evidence: separate cohort window effects from true history changes.** Added offline-only `bot2_cohort_lineage.py` and three regression tests. Audit exact supplied prior dates, pre-open publication times, frozen identities, original rank reconstruction, cutoff tie counts, paired IEX equal-positive vs equal-unusable/revision counts, and descriptive projection onto the fixed 64 regular entry bins. No collector or cohort selection change. On actual three frozen archives:

| Comparison | Actual selected overlap | Common regular-window rank overlap | Equal positive / equal unusable historical slots | Changed positive/presence |
|---|---:|---:|---:|---:|
| Dec23 → Dec28 | 15/26 | 15/26 | 472,677 / 27,225 (493 × 13 × 78) | 0 |
| Dec24 → Dec28 | 8/26 | **26/26** | 511,177 / 30,455 (496 × 14 × 78) | 0 |

Dec23 had 40 names tied at maximum 896/896 entry-volume observations, Dec24 76 at 392/392 shortened-window observations, today 30 at 896/896. All selected names were at the tied maximum. The actual 18-name Dec24-to-Dec28 difference disappears with a common regular-window diagnostic on the pre-open history. This is evidence of ranking geometry/tie effects, not live data recovery. The original roster and rank stay untouched; equal missing is not coverage. Prior-only Dec23 cohort re-evaluated from earliest Dec24 receipt and independent Dec28 archive remains **1,652/1,664** positive entry native slots (99.28%), identical counts; universe 28,941/31,616 observed slots (384 unobserved) vs 28,879/31,552 (448 unobserved). Same Dec23 observation, not a second independent session. **439/439 full Bot 2 tests passed** after adding the offline diagnostic; existing collector's 140 sparse tests unchanged. No additional pin needed for offline code.

**Current blocker and plan.** Market just opened; no new matched morning or closed-session quality artifact at this checkpoint. The 9:27 CT slot and its trusted fallback/marker must be observed when due, then compare IEX minute/DIA/peer/quote coverage and delayed SIP receipts. Current cohort's 100% historical native availability does not resolve live minute gaps. The live historical endpoint probe and new per-day commitment require full regular close plus SIP delay; the first later independent full-session reread is still necessary to resolve rollover. No new 24-variant trade outcome, cost grid, net/trade or concentration inference; prospective fixed holdout remains 1/20 regular days. Dec24 shortened results and bridge/legacy remain separate. Next active time after artifacts: 15–25 min morning audit; 20–40 min later independent SIP/peer/rollover check; 25–45 min closed fixed variants at 0/1/2/3/5¢ round trip (2¢ primary); 10–15 min close-slot marker/delivery. No extra paid data, orders, credentials, Bot 1, strategy deployment or unauthorized workflow edits.

### December 28 · 4:04 a.m. Central — premarket SIP volume-path diagnosis (research only)

**Verified on entry.** Research head `0e27d0852a7ffb7663ef0942c61b83fde3bedb88` matched the Dec24 checkpoint; original 431 Bot 2 tests passed after restoring exact Git blobs. No intervening branch changes. Main data-only workflow remains pinned to `4892574e1cc2b48a7a2ec933787864fee081fa0c`; actual [premarket fallback 52270742848](https://github.com/sjar1/swing-trading-radar/actions/runs/52270742848) log confirmed that checkout and gate `before_first_slot`, with tests, frozen download, market-data GET, attempt marker and upload skipped. Its [expanded upstream 52270706284](https://github.com/sjar1/swing-trading-radar/actions/runs/52270706284) also skipped data collection; neither run has artifacts. A subsequent premarket query still found zero Dec28 frozen artifacts and zero morning/midday/close attempt markers. Correct pre-open behavior, not evidence of collection delivery. All three market-time slots remain not due. No new diagnostic dispatch.

**Frozen lineage / exact prior dates.** Downloaded the two actual frozen archives [Dec23 17654794843](https://github.com/sjar1/swing-trading-radar/actions/runs/51315839700/artifacts/17654794843) and [Dec24 17760369996](https://github.com/sjar1/swing-trading-radar/actions/runs/51570859657/artifacts/17760369996) and the two closed aggregates [Dec23 17720169067](https://github.com/sjar1/swing-trading-radar/actions/runs/51468312135/artifacts/17720169067) and [Dec24 17804037316](https://github.com/sjar1/swing-trading-radar/actions/runs/51673274174/artifacts/17804037316); all four ZIP SHA-256 digests matched Actions metadata. Offline exact-roster audit independently confirmed both Dec23-to-Dec24 SIP verifications remain **mismatch** (494/500 universe overlap, six new and six removed; 11/26 cohort overlap, 15 new and 15 removed; zero certified overlap in either). Previously recorded exact additions/removals unchanged; remove-name recovery was bounded, not new verification. Both closed 500-stock and 26-stock commitments specify the same 14 regular prior calendar dates: Dec 4, 7–11, 14–18, 21–23. The Dec23 close added Dec23 and the shortened Dec24 close added no date; Dec25 was closed per [NYSE calendar](https://www.nyse.com/trade/hours-calendars). These are the expected 14 dates for Dec28, not a verification of the absent Dec28 frozen archive. Old published commitments have no per-day fingerprint, so no localization of the failed cross-day SIP digest is possible. The Dec24 cohort receipt on its own roster has all 14 per-day fingerprints and 2,028/2,028 support at every date; cannot compare a different earlier roster using these digests. **New negative control:** comparing the actual IEX frozen archives' 494 common symbols and 13 common historical dates gives 500,916/500,916 identical five-minute volume slots, zero presence/value changes (including equal absent values). IEX history was stable on this overlap; this does not demonstrate SIP stability or live minute completeness.

**New diagnostic, branch only.** The actual source explains two falsifiable alternatives: `bridge.five` requests through final minute (15:59 ET) and retains valid OHLCV, while `expansion.history` requests through the final bin start (15:55 ET) and extracts volume without price validity checks; both use raw adjustments and normalize commitments to positive numeric volume. The original Dec23 difference could involve these policies, batch membership, elapsed retrieval time or later provider revisions. No retained raw SIP evidence can identify the cause. Added `sip_volume_path_probe` after original closed SIP commitment/verification in the data-only capture. Regular full closed sessions only; exact frozen prior-only up-to-26-name cohort; two extra bounded existing five-minute GET-reader invocations if separately authorized for live collection. Compare the original strict native projection, repeat strict native, identical-response volume-only and actual historical-window volume-only; separate same-window instability, filter-only gain, endpoint/time difference, overall change; partition all 78 bins into first 77/final bin, loss/gain/changed/equal positive/both unusable and joint differences. The identical-response comparison isolates validity filtering; repeated requests may differ in batch membership/time, and distinct end bounds and elapsed time are confounded. Publish counts and same-format aggregate single-day fingerprints only. No raw retention, no replacement of original history, no change to a commitment or trading input. Offline audit binds denominator, exact frozen roster, cutoff, disjoint counts, positive margins, digest equality and the original native projection to the current-day cohort commitment fingerprint when present. Missing/unavailable evidence remains explicit. The existing collector cannot run this unpinned code.

**Tests and synthetic evidence.** Using the actual existing `bridge.five` and `expansion.history` with injected identical payloads, the new projection fingerprints matched the existing per-day digest contract; integer/float normalization, invalid price with positive volume, boolean volume, absent and duplicate/off-grid rows covered. In a controlled combined example the same-response filter restored one positive volume, a distinct final-bin endpoint/time difference changed one volume, overall original-to-history had two changed positive slots and one lost positive slot. Counts reconciled for all/first-77/final groups; entirely missing endpoints remained zero coverage; corrupted fingerprint/roster rejected. The mock reader test proved exactly two bounded requests and no requests on partial, early-close, IEX or insufficient-delay cases. No actual SIP endpoint comparison has run. **436/436 full Bot 2 tests, 140/140 exact sparse workflow-invoked tests passed** (25 targeted SIP/peer audit tests passed). Only Bot 2 research code/tests/docs changed. No collector pin, main workflow, strategy, credentials, paid data, orders or Bot 1 changes. New pin requires separate explicit authorization.

**Data and strategy disposition.** Latest closed evidence remains the documented Dec24 shortened session (IEX/SIP minute 59.1%/95.1% universe; 82.8%/99.5% cohort; DIA 60/210 vs 210/210; native 93.6%/99.9%; strict IEX peer 0/14,000), not a new run. Prior exact/native bounds and zero strict prequote remain unchanged; no threshold relaxations. No Dec28 regular closed artifacts at premarket, so no new 24-arm stress/frequency/net/trade/drawdown/concentration result; all 24 fixed original variants remain at 1/20 regular prospective days, no trade profitability evidence. Dec24, bridge and legacy stay distinct. No pooling duplicate captures nor missing/no-trade samples as a profitable day.

**Next active work, when evidence exists:** 15–25 min verify today's actual pre-open frozen archive, full regular dates, roster/churn and current cohort, after expected preparation window; 15–25 min validate morning matched cutoff, fresh IEX quotes, peer/DIA/minute coverage, marker/fallback and cohort history receipt after slot becomes due; 20–40 min verify independent later receipts and old-roster SIP rollover (against actual prior roster; Dec23 failed evidence preserved; Dec24 commitment is separate). For the new diagnostic and per-day closed fingerprints, separately approve only an isolated data-only pin to this tested revision if desired (roughly 10–20 min to validate exact diff and sparse pin; market-data results require regular close and actual capture). After regular close and sufficient SIP delay, 25–45 min validate all 24 fixed core arms at extra 0/1/2/3/5¢ per share round trip (2¢ primary), net and incremental costs, completed/no-fill/unknown counts, realized daily drawdown and best day/symbol dependence; bridge/legacy separate. Close-slot verification 10–15 min after actual delivery. No promise of trading profitability.

### December 24 · Afternoon closed-capture repeatability checkpoint

**Delivery:** [close fallback 51673274174](https://github.com/sjar1/swing-trading-radar/actions/runs/51673274174) started 3:51:11 CT after trusted expanded upstream 51673248170, overdue_primary_fallback delay 16 minutes, bounded_attempt_allowed attempts=0. No primary scheduled data-only run in exact 3:30–3:52 CT query (55 results). Exactly one close attempt marker [17803641917](https://github.com/sjar1/swing-trading-radar/actions/runs/51673274174/artifacts/17803641917), actual capture 3:51:59 CT, through 11:59 CT (full shortened 210-minute session), [aggregate 17804037316](https://github.com/sjar1/swing-trading-radar/actions/runs/51673274174/artifacts/17804037316) published 4:00:29 CT. 134 credential-free Actions tests passed; GET-only capture/upload succeeded, raw temporary, zero orders. [Later fallback 51674645037](https://github.com/sjar1/swing-trading-radar/actions/runs/51674645037) logged verified_slot_already_captured, attempts=1, original 51673274174; download, attempt, capture and upload skipped, zero artifacts. [Late scheduled 51675102504](https://github.com/sjar1/swing-trading-radar/actions/runs/51675102504) at 4:04:30 CT was rejected as dst_counterpart (midday), not a close primary or duplicate capture; no artifact. Exact slot marker queries confirm morning/midday/close 1/1/1. All six used ZIP digests matched published metadata (including prior frozen audit from midday).

**Independent closed same-day repetition:** the midday and close quality reports share exact frozen snapshot ID, final cutoff, 26-name selection, strategy quote plan and peer data. IEX/SIP entire quality objects are identical except each SIP commitment's creation timestamp, verified separately. New offline comparator found 45 matched diagnostic sections and one unchanged unavailable section (SIP confidence core requires frozen same-feed prior); zero changed or missing sections. Both 500-stock/26-stock closed SIP commitment digests exactly match across captures (fb2da9d75649acda0a144816c7f9a07b89721c1e386a8cbec2f2a98a5adf36cf / 5fa02928bd1310a17e95632f6365895b9b3efbfe9d02c6c7a049d9aa96bc425f). Fourth independent same-day cohort receipt matches all 14 prior dates/roster/digests and 2,028/2,028 slots. This is one shortened day, not four independent sessions. The repeat verifies archived aggregate equality, not raw-data equivalence or execution quality.

Coverage unchanged from the audited midday close: IEX/SIP 62,067/99,882 of 105,000 universe minutes, 4,519/5,431 of 5,460 cohort minutes; native five-minute 19,655/20,989 of 21,000, cohort 1,088/1,092 of 1,092; DIA 60/210 vs 210/210. IEX strict peer 0/14,000 vs SIP 14,000/14,000; exact native bounds confirmed 3,750/500/0 at 50/60/65%, zero identified false or unresolved passes and 4,000/4,500/3,000 SIP-reference unknowns. Sole-peer headroom 12 universe/1 cohort at 50%, no trades. Same historical quote pairs 24/28 IEX, 26/28 SIP, no post-close live freshness claim. Benchmark reread still 154 missing/invalid; strict prequote zero both feeds; no planned quote keys. No relaxed criteria.

**Cross-day blocker remains:** exact original Dec23 frozen roster verification reported mismatch on both independent Dec24 captures (universe overlap 494/500, six additions/removals; cohort overlap 11/26, 15 additions/removals; no verified overlap). Roster, dates and prior artifact metadata passed provenance, and same-day full commitments are reproducible; this does not prove cross-day values match. Earlier commitment lacks per-day fingerprints, so no changed date or symbol can be inferred. Previous new date-level diagnostic remains research-only; no workflow pin change.

**Engineering:** added `bot2_closed_repeat_review.py` and three regression tests, independent of collector sparse files, to compare frozen-bound closed receipts with chronological publication evidence, validate each commitment before normalizing only commit creation timestamp, distinguish unavailable from changed/matched fields, preserve negative prior verification and count a single distinct session. Tested actual two independently captured published artifacts and all **431/431** Bot 2 regression tests passed. Collector still pinned at 4892574; no changes to workflow, strategy, paid data or orders.

**Strategy record unchanged:** exactly one Dec24 expanded closed artifact, already assessed at midday (24 core variants zero completed, missing outcome or no-fill; $0 all 0/1/2/3/5-cent stresses, no net/trade, drawdown or concentration estimates). No second strategy sample from repeated quality capture; truncated bridge separately zero, full bridge and legacy unavailable, prospective 1/20 regular days unchanged. Dec25 market holiday; next regular session Dec28. Next active work 20–40 min: audit actual new regular-session history/collector receipt after availability; date-level mismatch localization requires independently collected evidence from separately authorized new data-only pin. Investigate same-day native vs volume-only historical endpoint on valid regular session as a testable alternative, not an assumed cause. No trading changes.

### December 24 · Midday closed review — rollover mismatch localized in future receipts (branch only)

**Collection and provenance.** Today's early close was noon CT; [midday fallback 51646116287](https://github.com/sjar1/swing-trading-radar/actions/runs/51646116287) started 12:42:46 CT after trusted expanded upstream 51646085770. No primary schedule appeared in the exact 12:20–12:43 CT Actions query (60 runs total; data-only results all workflow_run). Gate overdue_primary_fallback, delay 15, bounded_attempt_allowed attempts=0; exactly one midday attempt marker 17792299233 at 12:43:34 CT. Actual capture 12:43:35 CT, through 11:59 CT, aggregate [17793001984](https://github.com/sjar1/swing-trading-radar/actions/runs/51646116287/artifacts/17793001984) published 12:50:35 CT. Checked immutable checkout 4892574e1cc2b48a7a2ec933787864fee081fa0c, 134 Actions tests passed, GET-only/upload success, both feeds usable, zero orders. [Duplicate 51647351407](https://github.com/sjar1/swing-trading-radar/actions/runs/51647351407) logged verified_slot_already_captured, attempts=1, original run 51646116287; no capture, attempt or uploaded artifact. Morning still one marker, close not yet due/no marker. The prior 10:58 push diagnostic remains separate. Eight archive SHA-256 values (closed quality/marker, expanded closed, push/morning quality, both frozen rosters, prior Dec23 quality) matched published metadata. No existing workflow modified this batch.

| 210-minute closed matched coverage | IEX | Delayed SIP |
|---|---:|---:|
| 500-stock minute rows | 62,067/105,000 (59.1%) | 99,882/105,000 (95.1%) |
| 26-stock minute rows | 4,519/5,460 (82.8%) | 5,431/5,460 (99.5%) |
| 500-stock native five-minute blocks | 19,655/21,000 (93.6%) | 20,989/21,000 (99.9%) |
| 26-stock native blocks | 1,088/1,092 | 1,092/1,092 |
| DIA minutes | 60/210 | 210/210 |

IEX native-only blocks 15,512 (560 cohort), complete-minute/native agreement 4,143 (528 cohort); SIP 3,622 native-only (25 cohort), 17,367 agreement (1,067 cohort), no comparable conflicts. Benchmark rereads 154 missing/invalid stayed missing, no late/endpoint recovery. Closed historical quote pairs 24/28 IEX, 26/28 SIP; no live post-close freshness measurement. Earlier 10:58 diagnostic quote freshness remains separate. Full strict prequote complete zero on both feeds (14,000 universe, 728 cohort); IEX strict peer gate zero, native count gate all; SIP strict peer all. Exact native market breadth 50/60/65% versus SIP: 3,750/500/0 confirmed passes (198/26/0 cohort), zero false or unresolved passes in this sample; reference unknown 4,000/4,500/3,000 slots (not a pass). Among sole-peer-gap slots 58/13, native+SIP-confirmed 12/1 at 50%, zero at 60/65%. Not trades, no threshold changes. Exact hypothetical IEX joint data repairs: benchmark only 0/0; minute only 0/0; peer only 58/13; benchmark+peer 514/100; minute+peer 919/78; benchmark+minute+peer 8,715/725 (universe/cohort). SIP hypothetical structural prior+quote-excluded 7,943/666, delayed research only.

**History repeatability and new blocker.** Three independent same-day SIP cohort receipts (morning, push, closed) match exact roster, dates Dec4–23, all 14 per-day fingerprints and full digest 5fa02928bd1310a17e95632f6365895b9b3efbfe9d02c6c7a049d9aa96bc425f, 28,392/28,392 positive rows, all 2,028 slots 14/14 supported. Closed retrospective universe prior support at eligible entry times 13,932/14,000. However the exact earlier frozen roster digest comparisons to the Dec23 18:03 CT published commitment both report **mismatch** despite correct chronology, dates and bounded removed-name recovery. 494/500 universe overlap, six additions ANGX CSIQ JEF PMT RLX VGZ and six removals AM BWA CUBE CYTK GAU LULU; 11/26 old cohort overlap, 15 additions (AA ABSI AMPX ASST AUR AVTR BB BRBR BTDR CLSK COLB COMP CORZ CRGY CTVA); zero matched overlaps certified in either group. This cannot identify which specific symbols/days changed; not proof every stock changed. No raw SIP retained and old commitments lack per-day digests. Current same-day receipt success does not establish cross-day reproducibility. Dec24 shortened session correctly not appended to next prior history.

**Engineering:** add aggregate per-day fingerprints and usable-row counts to rolling commitments; verification localizes changed dates, validates whole-digest vs per-day consistency and matching-day coverage; legacy commitments remain auditable with explicit unavailable day localization. Offline rollover audit binds changed-day counts to exact prior dates, roster and old published aggregate. No extra network requests, no raw values, no new workflow pin. Potential provider revisions or different closed-native validity filtering vs history's volume-only extraction remain hypotheses, not proven causes; next regular-session capture can compare the same-day native/volume-only historical retrieval under separate authorized data-only revision if needed. New branch changes passed 428/428 full Bot 2 and 135/135 exact sparse collector tests; targeted 20/20 passed; actual older pin remains 4892574. Existing historical mismatch is not retrospectively repairable from public aggregate evidence. Do not use this SIP history as verified cross-day volume until mismatch resolved or a new independent prior commitment passes.

**Closed strategy comparison, separate early-close descriptive day.** [Expanded artifact 17789982429](https://github.com/sjar1/swing-trading-radar/actions/runs/51639619887/artifacts/17789982429), trusted main workflow_run, immutable expanded pin 1defdc2589c14bd909666708cfe44958ab58c50e, original prior roster/timestamp and 11:59 CT cutoff validated. All 24 original core arms: zero completed, unknown, no-fill or observed trade days; net and incremental modeled $0 at 0/1/**2**/3/5 extra cents round trip, no net/trade, drawdown or best-symbol/day statistic available. Zero planned quote keys; 280 checks over 10 opening-watch names, first failures at 125% RVOL: missing current volume 104, low volume 72, missing prior 35, price 31, market 30, coverage 8. At RVOL 125→0, passing volume checks 69→141 but still no quote keys. Do not relax criteria. Bridge full unavailable (cutoff 12:40 ET, 20 min before close); truncated 24 bridge variants all zero completed/unknown/no-fill at every stress level, separate retrospective family. No Dec24 legacy quote-screen artifact found (latest legacy archive Dec23 evening CT). Dec23 1/20 regular holdout remains, no early-close inclusion. Zero trade counts do not establish profitability; no study re-selection or deployment.

Next active estimates (excluding wait for artifacts): 10–15 min 15:35 collector/duplicate check, 15–25 min compare second closed same-day fingerprints and verify commitment stability; 20–40 min review next actual regular session and isolate date-level history revisions when tested new pin/receipt is authorized. Dec25 market holiday, next regular holdout Dec28. No order, credentials, paid data, trading-rule or other-bot changes.

### December 24 · 11:00 a.m. Central — authorized pin and successful separate diagnostic

User approved the isolated data-only revision update. [Main commit 0cd95d6](https://github.com/sjar1/swing-trading-radar/commit/0cd95d6f14e1a7c06b58d9eaa1eb314a3bfb340f) changes exactly one line of `.github/workflows/bot2-data-quality.yml`, pin fe7bfd0 → 4892574e1cc2b48a7a2ec933787864fee081fa0c. Verified actual main workflow blob b817355c7f3a1e347679b011315d33adb8337258; no schedule/other-workflow, credential, order or strategy changes. First ref update raced main's ordinary snapshot update; rebuilt on newer main, no force or overwrite. [Push diagnostic 51629509245](https://github.com/sjar1/swing-trading-radar/actions/runs/51629509245) completed successfully (checkout, credential-free tests, frozen snapshot, GET-only capture, aggregate upload), with scheduled slot-marker step skipped as intended. [Artifact 17786850514](https://github.com/sjar1/swing-trading-radar/actions/runs/51629509245/artifacts/17786850514) SHA-256 b32ec08263cb89e7364f8f02f1f57aa9652b4f9409e6acde693f534a56f2bc70 verified. Frozen identity, exact pattern partitions and peer/path audit passed. Actual captured 10:58:04 CT, matched through 10:34 CT (125 minutes, partial); this is not a scheduled-slot receipt.

**Common-cutoff live quote measurement:** six requests for 504 names, policy priority_final_single_response_v1, 30 priority instruments, common cutoff status ok. At each batch's own receipt, 311/500 within five seconds, 203/500 within two; at common completion 257/500 and 66/500, respectively. Priority cohort 20/26 within five seconds and 16/26 within two, unchanged at common completion; all 4/4 benchmarks within two seconds. This establishes synchronized measurement, not improved underlying venue availability or decision-time eligibility; morning and later timestamps differ.

| 125-minute matched coverage | IEX | Delayed SIP |
|---|---:|---:|
| 500-stock minute rows | 36,316/62,500 | 59,187/62,500 |
| 26-stock minute rows | 2,696/3,250 | 3,232/3,250 |
| 500-stock native rows | 11,649/12,500 | 12,492/12,500 |
| Cohort native rows | 647/650 | 650/650 |
| DIA minutes | 35/125 | 125/125 |

IEX benchmark retries: 93 missing/invalid still missing/invalid, no consistent late recovery. Strict complete prequote 0/10,500 and 0/546 (both feeds). New exact IEX pattern repair sets validate: benchmark alone 0/0, minute alone 0/0, peer alone 58/13, benchmark+peer 433/85, minute+peer 919/78, benchmark+minute+peer 6,798/544 (universe/cohort), conditional math not fills. SIP structural prior-only hypothetical 6,043/502, retrospective only. Same-day SIP receipts from morning and push diagnostic are exactly equal (all 14 by-day fingerprints, roster digest, history digest, 2,028/2,028 supported slots). Independent repeat across captures, not across days. Prior full-roster rollover still awaits closed receipt. No new closed strategy results, no holdout increment. Midday and close slots remain due as scheduled; run separate shortened-session descriptive review after a valid closed report. No paid data or orders.

### December 24 · 10:42 a.m. Central — joint input recovery and common-cutoff quote engineering (research branch only)

No new closed Dec24 artifact, midday/close markers or independent same-day SIP receipt yet (latest Actions metadata at 10:42 CT; expanded artifacts still partial). Reused and revalidated frozen identities and aggregate archives [Dec23 closed directional 17720169067](https://github.com/sjar1/swing-trading-radar/actions/runs/51468312135/artifacts/17720169067) and [Dec24 morning 17780793159](https://github.com/sjar1/swing-trading-radar/actions/runs/51617719953/artifacts/17780793159); the ZIP digests and snapshot-bound peer/history audits matched. No rerun of the already verified retry/duplicate tests against live data. The new question is whether hypothetical genuine same-feed repairs of *multiple* missing inputs could unlock structural decision coverage without relaxing any screen.

| Idealized repair set (IEX; prequote counts, not trades) | Dec23 closed 500 / 26 (32,000 / 1,664 slots) | Dec24 partial 500 / 26 (3,500 / 182 slots) |
|---|---:|---:|
| None | 0 / 0 | 0 / 0 |
| Benchmark only | 0 / 0 | 0 / 0 |
| Minute prices only | 0 / 0 | 0 / 0 |
| Peer coverage only | 62 / 16 | 24 / 6 |
| Benchmark + peer | 62–801 / 163–175 | 24–198 / 43–44 |
| Minute + peer | 62–3,000 / 144–156 | 24–500 / 25–26 |
| Benchmark + minute + peer | 16,488–19,219 / 1,652 | 2,276–2,495 / 181 |

These are conditional conservative bounds from archived marginal, sole and multi-gap counts; a mathematical repair set is not evidence that the repairs are attainable, especially where actual eligible IEX trades never occurred. The same-day noon session is partial and is not pooled with the full prior session. If every true SIP prior input could be supplied for offline work, structural counts would be 16,708 / 1,540 and 2,115 / 172 respectively; SIP is delayed and cannot be used live. Individual benchmark remediation alone cannot unlock these samples. No P&L or trade conclusion.

**Engineering.** `bot2_gap_headroom.py` evaluates all repair subsets separately per capture and feed, no assumptions of independent missingness. Added aggregate-only canonical missing-input patterns to the existing entry-window audit and cross-validated exact partitions/roster subset against previous marginals; future receipts can measure exact joint headroom, without storing raw stock/decision rows. Old receipts remain readable. Tests exhaustively enumerate small missing-pattern histograms and verify all archived bounds contain the exact result. The existing IEX quote collector now puts the 26 prior-only quality names and four benchmarks into one final batch (six total GETs for 504 names, unchanged), measuring both per-response ages and common-completion ages, retaining missing/future/invalid/request-error classifications. A backward clock makes common-cutoff unavailable. This improves synchronized measurement, not underlying IEX print coverage; no extra calls, no raw retention, no fills or execution decisions. A final-batch error is explicitly missing for the affected names. Compare future receipts only after revision/policy identification, without treating receipt-time quotes as decision-time quotes. No claim of live improvement before an independent capture.

**Tests:** 427/427 full Bot 2 regression tests and 134/134 exact sparse workflow-invoked tests passed. A broad sparse discovery experiment included a test requiring a module intentionally excluded from the collector sparse checkout (bot2_collection); the actual explicitly configured collector suite passed. All changed files isolated to Bot 2 research; existing data-only workflow remains pinned at fe7bfd0, main and all other workflows untouched. No paid data, zero orders and no trading authorization or strategy changes. Pending review/separate authorization for a new pin if desired. Next: verify 12:27 and 15:35 Central slots after due; compare exact old-roster SIP rollover and same-day fingerprints independently, review all 24 shortened-session arms at 0/1/2/3/5 cents (2 primary), bridge/legacy separate; no regular holdout increment. Active time after artifacts exist 35–60 min, depending on availability. Dec23 1/20 regular holdout remains; no new closed trades/outcomes or cost result.

### December 24 · Morning IEX/SIP capture — partial through 9:24 a.m. Central

[Morning run 51617719953](https://github.com/sjar1/swing-trading-radar/actions/runs/51617719953) used the overdue trusted workflow_run fallback after [expanded upstream 51617683987](https://github.com/sjar1/swing-trading-radar/actions/runs/51617683987) completed on main. No primary scheduled collector appeared in the queried 9:20–10:18 CT window. The 9:27 slot had exactly one attempt (artifact 17781616518, 9:46:07), capture began 9:46:07, and aggregate 17780793159 published 9:48:04. Captured-through 9:24, partial 55 minutes. The workflow at the immutable run head pinned fe7bfd0. [Later fallback 51622965472](https://github.com/sjar1/swing-trading-radar/actions/runs/51622965472) logged verified_slot_already_captured, attempts=1, original run 51617719953, capture/upload skipped. The premarket push was a separate no-capture diagnostic. Verified five ZIP hashes against Actions metadata (morning aggregate/attempt, both frozen snapshots, prior closed report). 12:27 and 3:35 slots were still pending.

| 55-minute matched coverage | IEX | Delayed SIP |
|---|---:|---:|
| 500-stock minute rows | 16,487/27,500 | 26,090/27,500 |
| 26-stock minute rows | 1,234/1,430 | 1,424/1,430 |
| 500-stock native five-minute blocks | 5,133/5,500 | 5,496/5,500 |
| 26-stock native blocks | 284/286 | 286/286 |
| DIA minutes | 18/55 | 55/55 |
| Historical quote pairs valid | 11/14 | 12/14 |

Live IEX snapshot at 9:46: 338/500, 23/26 and 4/4 benchmarks within five seconds (232/500, 18/26, 4/4 within two seconds). Same-window rereads left all cohort and benchmark minute/native rows identical or still absent. Seven bounded gap retries recovered no missing rows, including DIA's 37 missing minutes. IEX benchmark-complete boundaries 1/7 (six DIA-only gaps, three with native pair); SIP 7/7. IEX strict peer gate 0/3,500; SIP 3,500/3,500. Native count gate 3,500/3,500 on both. Exact native universe 50/60/65% breadth thresholds had 1,500/0/0 confirmed SIP-reference passes, zero identified false passes and zero unresolved native passes; SIP-reference unknown 1,000/2,000/1,000. At 50%, native bounds abstained on 500 SIP passes and 500 SIP failures. Among 24 IEX sole-peer-gap slots (6 cohort), zero confirmed joint native/SIP passes at any threshold. Strict prequote complete 0 on both feeds; IEX missing minute 3,302, peer 3,500, prior volume 1,005 and benchmark 3,000 of 3,500 overlapping slots. SIP structural coverage before same-feed prior requirement 2,115/3,500 and 172/182 cohort. At 125% RVOL 20/70 checks passed volume versus 46/70 at zero, both zero planned quote keys.

Verified frozen input identity and prior-only cohort rank with bot2_peer_history_review.py. Morning SIP receipt had all 28,392/28,392 positive cohort rows, 2,028/2,028 slots supported on each of the exact 14 full sessions Dec4–23; roster digest 446adc4cdd54f78f4342bd90a085296354b456978048f693be7dd87e3055bb49, history digest 5fa02928bd1310a17e95632f6365895b9b3efbfe9d02c6c7a049d9aa96bc425f. One same-session receipt exists. The previous published 500/26 commitments passed metadata audit. Universe overlap 494/500; additions ANGX, CSIQ, JEF, PMT, RLX, VGZ unverified against the previous commitment; six removals are within the collector's bounded recovery. Cohort overlap 11/26; 15 additions remain unverified against the previous cohort commitment. The narrowed early-close ranking window also differs. Later full-universe and old-cohort digest matches unavailable in this partial capture; validate against original roster after a closed artifact, compare same-session per-day fingerprints and distinguish evidence retrieved post-open from real-time eligibility.

38/38 targeted cohort, SIP, peer and rollover tests passed. No newly closed expanded report at check time. Dec23 regular holdout remains 1/20, Dec24 early close is a separate 24-arm analysis when available; no new realized outcomes, stress or best-day/symbol estimates. Next active work: 25–45 min audit the 12:27 capture and closed models at 0/1/2/3/5 cents (2 primary), with bridge and legacy separate; 10–15 min check 3:35 delivery and duplicate evidence when available. Data-only diagnostics, zero orders, no paid data or deployment.

### December 24 · 4:10 a.m. Central — completed premarket integration; shortened-session evidence isolation

**Authorized data-only integration complete.** Research checkpoint `fe7bfd076dadc195856d0be07ba05d0dac41ee8d` unchanged on entry. Recovered and verified 110 exact Git blobs, including all 37 sparse collector files. Re-ran **417/417 Bot 2 tests** and **130/130 tests using exactly the collector's sparse checkout**. Reviewed the prior-pin-to-current diff: only Bot 2 capture/commitment/offline audit code, tests and notes. Updated the isolated [data-only workflow pin on main](https://github.com/sjar1/swing-trading-radar/commit/4a6f5d5a097f6e08e28ed6f23a0f774ddc18a120) from 77b9dc6e35e64b6177dc9ad9db503c349a4f42fe to fe7bfd076dadc195856d0be07ba05d0dac41ee8d. Confirmed the single-file one-line diff and exact updated blob af0f96363fec331b63463dbaafa10ddd742a222c. No schedule, secrets, other workflow, strategy or trading change. [Actual new push run 51561594463](https://github.com/sjar1/swing-trading-radar/actions/runs/51561594463) succeeded, checkout log showed the exact new pin; gate succeeded, market-data, tests in Actions (pre-open gate), attempt marker and upload skipped, no artifacts. Local tests above were executed. No same-day frozen snapshot yet, so no market-data requests; this is not a scheduled collection receipt. [Earlier premarket fallback 51561098226](https://github.com/sjar1/swing-trading-radar/actions/runs/51561098226) also skipped all market-data and upload steps; its upstream expanded run 51561053747 and legacy run 51561053758 had no artifacts.

**Actual prior evidence is available for the next closed collector.** Dec23 directional/rolling artifact [17720169067](https://github.com/sjar1/swing-trading-radar/actions/runs/51468312135/artifacts/17720169067) remains unexpired, published Dec24 00:03:52 UTC, SHA-256 as verified last night; original Dec23 [frozen artifact 17654794843](https://github.com/sjar1/swing-trading-radar/actions/runs/51315839700/artifacts/17654794843) remains unexpired, published Dec23 11:05:13 UTC, digest 0f1a035bacf6196db6f50c293ab7db8080362f790f49b38d5a81751f61912fb2. The latest successful Dec23 quality run created on that UTC date is 51468312135, so the existing bounded 20-run prior lookup can find the correct commitment for today's session, assuming API access remains available. Longer term, a day with many no-capture fallbacks after the last valid artifact could exhaust that first-page search; monitor and obtain separate workflow approval if a locator repair proves necessary. No new raw downloads or repeated Dec23 replay; published identity already audited. At 4:09 CT the exact Dec24 frozen/closed artifact names and all three attempt marker names each returned zero. Today's roster overlap, new symbols, history reread and P&L therefore unavailable, not zero-profit evidence.

**New branch-only offline engineering (not deployed or retuned):**
- `bot2_data_cohort.series`: shortened Dec24 and the next regular pre-open archive may have the same last full session Dec23. Select the earliest available receipt by chronological date irrespective of coverage; report later receipt as separate revision check, not a new data-quality observation. Explicitly exclude shortened source sessions from the regular archive evaluation and reject identical prior date ambiguity after an intervening regular archive. Retain missing symbols as unknown. Regression proves better later coverage does not overwrite earlier result and no duplicate day is pooled.
- `bot2_profit_robustness.shortened_review`: descriptive one-session 24-arm cost grid at 0/1/**2**/3/5 cents after baseline modeled costs, frequency, counts (unknown/no-fill), per-trade, realized close drawdown and symbol/day/joint concentration. Requires actual frozen open/close, original frozen timestamp and prior dates, exact final minute and no out-of-window trades. Separately report full bridge (one minute before close) and 20-min-truncated bridge; neither is pooled with core or legacy. No prospective inference or regular baseline eligibility. CLI: `python bot2_profit_robustness.py --shortened-frozen FROZEN.json --reports CLOSED.json`. Tests cover missing and partial reports (null net), wrong cutoff, out-of-window trade, wrong prior, regular session rejected, all 24 variants, two bridge cutoff types.
- `bot2_peer_history_review.audit_rollover`: explicitly bind old and new published receipt chronology, both prior-only frozen rosters and dates. Distinguish outer transport wrapper OK from inner verified match; validate the reported 14-session old digest verification, old/current overlap counts, actual new/removed names (derived from frozen roster already available to researcher), old snapshot ID, old artifact publication time and bounded removed-name condition. Unknown/mismatch cannot be marked matched. On an unchanged roster and shortened session, a reported match requires the next commitment to reproduce the prior commitment digest; reject contradiction. This audits the collector's aggregate claim, not independent raw SIP volume recomputation. CLI: `python bot2_peer_history_review.py CURRENT_FROZEN.json CURRENT_QUALITY.json --prior-frozen OLD_FROZEN.json --prior-report OLD_QUALITY.json --prior-published OLD_ARTIFACT_TIMESTAMP --current-published CURRENT_ARTIFACT_TIMESTAMP`. Tested matched, churn, unverified additions, missing/partial, false overlap, late publication and same-roster conflict. 

**Calendar and holdout:** [NYSE official calendar](https://www.nyse.com/trade/hours-calendars) confirms Thu Dec24 equity session 8:30 a.m.–noon CT (210 min), Dec25 closed. Today's final minute 11:59 CT; the collector's matched delayed-SIP close can first be fully known after 12:20 CT. Existing 9:27 morning slot is partial; 12:27 midday slot can be closed if actual artifact proves it; 3:35 closing slot remains distinct (two closed same-day receipts not independent two-day evidence). The expanded frozen-roster builder excludes shortened dates from its 14 full days; the collector similarly does not roll the early close into the commitment. Verify these on actual Dec24 artifact. `bot2_profit_holdout_v1.json` remains byte-for-byte unchanged, fixed main expanded pin 1defdc2589c14bd909666708cfe44958ab58c50e unchanged. One Dec23 regular holdout observation / 20 registered, 19 not yet observed; next registered Dec28. No fresh closed session at 4:09 CT, no new 24-arm executions to score. Retain last verified Dec23 24-arm zero completed across three descriptive days, with missing input flags; separate bridge quality +$15.55 at 2c, 11 observed / 1 unknown, worst joint removal -$5.11; no additional evidence or selection. Any shortened-session timing-profile history remains a separate timing diagnostic, not part of core holdout inference.

**Final regression:** 421/421 full Bot 2 tests, 132/132 sparse tests including the offline archive handling (pin's live exact test set was 130). New changes are research-branch-only; no need for another collector-pin push since the changed functions are offline review only; rank/capture behavior unchanged. Safe gates remain intact: PAPER_DRY_RUN, zero orders, no credential or subscriptions, no other bot/workflow or trading rule modifications.

**Next data-dependent work:** initial pre-open roster publication is expected after the existing pre-open window opens around 5:00 CT, not guaranteed. Inspect today's frozen receipt and compare old/new roster and cohort without using later selection for prior results (15–25 min). Verify morning data quality/quote freshness and SIP prior receipt versus later capture; audit actual scheduled/fallback marker and artifact (15–25 min). After noon close and 12:20 CT delayed availability, validate 12:27 closed-capable capture, exact 14-day prior digest match with old roster, benchmark/peer coverage and 24 shortened-session models using new offline helpers (25–45 min). Later 3:35 slot and actual skip/duplicate receipts (10–15 min). Do not count repeat same-day captures or shortened day in independent regular holdout; record only confirmed reports. If no artifact, retain unavailable status and continue on first actual subsequent data. 

### December 23 · 6:10 p.m. Central — completed directional audit and next-session verification gate

[Separate data-only diagnostic run 51468312135](https://github.com/sjar1/swing-trading-radar/actions/runs/51468312135) completed all tests, read-only capture and upload; captured 5:57:49 p.m. CT, published 6:03:52 p.m. CT, artifact 17720169067, SHA-256 de6ae85028a8fc0fbf6945fed3448958fd27f06aaec80beb14cd835bf9798450 verified. Same regular-session cutoff 2:59 p.m. CT. This was a push diagnostic, not evidence of on-time scheduled delivery or an independent session. Directional aggregates reconcile exactly with the earlier closed fallback's known marginals and the two rolling SIP commitment digests match exactly. Repeated 26-name prior receipt: all 14 prior daily fingerprints match. No next-session roster or re-retrieval exists yet.

**Exact directional data:** all denominators refer to one session (64 entry boundaries × 500 universe names), not independent trials. SIP reference has explicit unknowns; the proxy's unknowns abstain. For full-universe native exact bounds:

| Breadth threshold | Confirmed pass slots / boundaries | False pass slots | Unresolved pass slots | Sole-peer missing IEX slots with joint native-gate + native-breadth + SIP-reference pass |
|---|---:|---:|---:|---:|
| 50% | 7,750 / 16 | 0 | 0 | 26 / 62 (8 / 16 in quality cohort), two boundaries |
| 60% | 500 / 1 | 0 | 0 | 0 / 62 |
| 65% | 0 / 0 | 0 | 0 | 0 / 62 |

At 50% the other 36 of 62 sole-peer slots remain unresolved; zero false fails identified across thresholds, but unknown abstentions are not evidence of correct classification. Native **observed-only** universe estimates yielded 10,000 / 1,000 / 500 confirmed passes and 5,500 / 6,000 / 1,500 unresolved passes (thresholds 50 / 60 / 65%, respectively); unresolved passes at 11 / 12 / 3 distinct boundaries. At 60%, 6 of 7 candidate-pass boundaries contained unresolved passes, at 65% 3 of 4. Native observed-only **cohort** proxy on its own population produced 1,987 / 3,497 / 3,932 false-pass slots across 4 / 9 / 8 boundaries and 6,988 / 8,017 / 4,000 unresolved passes. Reject observed-only or cohort substitution for full-market conditions. Keep exact full-universe native bounds as a prospective diagnostic ONLY; neither thresholds nor live screens changed, and the 26 slots are not quote-validated candidates or trades.

Added independent-session aggregation that verifies matched receipt identity, cutoff, regular versus shortened duration and refuses contradictory same-day directional tables; deduplicates repeated reports, holds old sharp bounds separately from new exact risks and counts missing dates, adverse events and unresolved passes on each independent day (no pooling of correlated symbol slots as independent trials). Applied to both Dec23 closed receipts and explicit Dec21–23 expected dates: **one exact session, two dates missing exact data, no conflicts, no independent-session replication**. Tests include duplicate, conflicting, missing and legacy receipt handling. Also fail closed when prior frozen roster cannot be recovered, rather than revalidating a commitment using a new roster; no removed-name history requested absent the old roster. Shared one bounded recovery remains tested for old universe and old 26-name cohort.

**Bridge concentration correction/addendum:** delayed-SIP native quality stressed +$15.55, excluding the independently best day and best symbol together +$3.79, but worst leave-one-day-and-one-symbol combination (Dec23 and PL) yields -$5.11. Original roster worst joint removal -$9.67. Quality uplift vs original disappears removing Dec21 ($0). Three equally truncated windows are not independent full-session execution validation. Keep candidate for prospective comparison, no selection or deployment. Legacy Dec23 had ten unscored trial rows and one rejected BOX trial; separate unadmitted UPST payoff row. No trade ledger inferred from them.

**Regression:** 417/417 full Bot 2 tests, 130/130 exact collector sparse tests, both passed on the final source. The current main collector has the previously proven directional pin; only the newer branch capture repair awaits the morning isolated pin update.

**Next independent gates:** confirm 4:00 a.m. CT Dec24 engineering handoff, pin newer tested data-only capture/history repair before open only (avoid another redundant same-day push), verify branch and isolated workflow change; verify frozen Dec24 roster & old published commitments before using any new evidence; explicit unverified additions, exact previous-cohort fingerprint match or fail closed. Early-close Dec24 evaluation is separate, not included in 14 regular-session histories or 20-regular-session holdout. Maintain 19 regular holdout sessions still missing, no guaranteed profit. Active work estimates: 15–25 min pre-open pin/regression/Audit, 20–35 min later frozen roster/receipt verification when available, 20–40 min shortened-session review after collection; repeatability depends on future distinct closed sessions. No orders, credentials, paid data, Bot 1 or other workflow changes, no trading deployment.

### December 23 · 6:03 p.m. Central — verified closed collection, first prospective session and roster-recovery hardening

**Collection delivery:** [3:35 CT close slot](https://github.com/sjar1/swing-trading-radar/actions/runs/51446329509) accepted a trusted workflow-run fallback at 3:50:08 CT (15 minutes late); capture started 3:50:54, matched complete regular session through 2:59 CT, published 4:00:19. Attempt artifact 17710766275, aggregate 17712061310; both SHA-256 matched metadata. Both GET-only feeds OK, PAPER_DRY_RUN, orders=0, raw temporary. [Actual later duplicate check](https://github.com/sjar1/swing-trading-radar/actions/runs/51467145330) logged verified_slot_already_captured, attempts=1, prior run 51446329509, all collection/upload steps skipped. Thus midday and closing fallback deliveries and duplicate prevention are independently verified for one day, not on-time primary delivery or cross-day repeatability.

| Closed coverage | IEX | Delayed SIP |
|---|---:|---:|
| Universe minute rows | 109,422/195,000 (56.11%) | 184,888/195,000 (94.81%) |
| Prior-only 26 names minute rows | 8,133/10,140 (80.21%) | 10,102/10,140 (99.63%) |
| Universe native 5m | 35,972/39,000 | 38,986/39,000 |
| Cohort native 5m | 2,016/2,028 | 2,028/2,028 |
| DIA minutes | 90/390 | 388/390 |
| Benchmark-complete entry boundaries | 6/64 | 64/64 |
| Strict minute peer gate | 0/32,000 | 32,000/32,000 |
| Native peer count gate | 32,000/32,000 | 32,000/32,000 |
| Sampled valid historical quote pairs | 43/56 | 49/56 |

No historical quote pair is an assertion of live execution. Same-window repeated reads of all 26 stocks and four benchmarks: identical valid and unchanged absent rows, no recovered/revised/lost data; IEX DIA direct retry recovered 0/300 missing minutes, sampled gap no IEX trade reported. IEX 62/32,000 slots (16/1,664 cohort) with solely peer coverage missing; 31,199 minute gaps and 29,000 benchmark-gap slots (overlapping); 0 strict prequote passes. Delayed SIP 16,708/32,000 structurally complete excluding missing same-feed prior (1,540/1,664 cohort), not live eligibility. IEX and SIP prior are never interchanged.

**SIP history:** full closed receipt matches immediately previous independent prior-only 26-name receipt across 14/14 day fingerprints, 28,392/28,392 positive rows and 2,028/2,028 fully supported slots. Retrospective 500-name prior-session native support 31,841/32,000 entry slots with all 14 prior sessions, 159 without full support. Both published rolling commitments pass new frozen-roster/date/receipt-time metadata checks: 500 and 26 symbols, exact 14 regular sessions Dec 4–23, universe digest 7adac3edd9d22a4df830034973a8a7ac5a8313d39864f547a069c68c512aecdc, cohort digest 3866c723f95a1ad246c1310bb6c12eb0abd50aff57047814e394fa9d6c4a05da. This establishes pre-next-session publication, NOT a verified re-retrieval of those committed volumes. No previous closed commitment to verify Dec23. Prior frozen roster churn Dec21→22 and Dec22→23 each 497/500 overlap, three new symbols unverified; Dec24 roster not yet available. Added frozen-source metadata validator and shared bounded recovery for the exact old cohort when a member leaves the next universe; one removed-name GET-history batch at most, reused by both populations, no new provider route/order behavior. Synthetic integration: 499/500 universe and 25/26 cohort overlap matched, newly selected one remains unverified in each population, one recovery for removed name. Early close Dec24 does not roll into the full-session baseline.

**Peer risk:** closed report's 64 entry boundaries reproduce earlier matched native/SIP counts; not additional independent market observations. New retrospective integer-table solver computes sharp slot bounds from old known-reference agreement and row/column marginals; exhaustive total-three-slot contingency tests confirm all cells and event ranges. Universe native exact-bounds vs SIP: at 50%, confirmed passes 7,250–7,750 and unresolved passes 0–500 (tightens earlier loose bound); at 60%, confirmed 0–500, unresolved 0–500; at 65%, zero passes; zero identified false pass/false fail for all three. Actual time-boundary risk and sole-peer intersection require new diagnostic receipt, not inferred. Cohort observed-only disagreement persists. No native price substitution or gate change. [Recovered tested directional-risk source](https://github.com/sjar1/swing-trading-radar/commit/77b9dc6e35e64b6177dc9ad9db503c349a4f42fe) and [authorized data-only pin](https://github.com/sjar1/swing-trading-radar/commit/5af8adfd6e127ae193139e488c531d61d0199ee1), [separate diagnostic push](https://github.com/sjar1/swing-trading-radar/actions/runs/51468312135) subsequently completed (see newer checkpoint); do not count as another scheduled delivery. The additional shared-history repair is branch-tested, not yet pinned to avoid another duplicate evening diagnostic; carry into morning pre-open work.

**24 expanded strategies:** [Dec23 IEX original closed run](https://github.com/sjar1/swing-trading-radar/actions/runs/51437061306), artifact 17707387306 SHA-256 verified, full 2:59 CT cutoff. Verified workflow at immutable run head 1db7bd7c1d9cfeecfc756662278bc0d4120bec73 pins pre-registered 1defdc2589c14bd909666708cfe44958ab58c50e. First prospective regular session independently accepted (1 of 20, 19 not yet available, no family inference). Retrospective three-day Dec21–23 descriptive comparison only: every one of 24 variants 0 completed, 0 reported unknown, 0 no-fill, $0 observed net and incremental at 0/1/**2**/3/5 cents; 0 trades/day, profit/trade, realized drawdown and symbol/day dependence undefined. Zero reported outcomes does not resolve missing data, and no test demonstrates profitable execution. Closed confidence shadow 24 paired arms baseline/trial 0 events, 0 requested keys, 0 net at all costs, no meaningful veto effect. 960 watch-symbol checks, 314 missing current volume, 196 missing prior, 125% threshold admits 332 volumes vs 350 at 100%, 372 at 75%, 450 at zero, all zero prequote keys. Across three closed sessions 5,696 checks, 1,195 pass 125% vs 2,249 at zero (+1,054), all zero prequote. Reject mere RVOL relaxation; prioritize prices, benchmarks, breadth and execution-quality evidence.

**Separate bridge:** matched delayed SIP/IEX replays in all three outer closed reports end 20 minutes before close at 2:40 CT, NOT closed replay. 24 alternative feed/watch/model combinations audited; native, full-minute and quote-free SIP rows match exactly, not independent evidence. Cost grid in dollars:

| Bridge arm | completed / unknown / no-fill | 0c | 1c | **2c** | 3c | 5c | Without best symbol / day (2c) |
|---|---:|---:|---:|---:|---:|---:|---:|
| SIP native, original | 10/1/0 | 12.09 | 9.51 | 6.93 | 4.35 | -0.81 | -1.71 / -7.71 |
| SIP native, quality | 11/1/0 | 20.93 | 18.24 | 15.55 | 12.86 | 7.48 | 6.91 / 0.91 |
| SIP ADX, original | 10/0/0 | -3.89 | -6.46 | -9.03 | -11.60 | -16.74 | -12.15 / -11.98 |
| SIP ADX, quality | 12/0/0 | -1.51 | -4.57 | -7.63 | -10.69 | -16.81 | -13.65 / -10.58 |
| SIP compression, either roster | 2/0/0 | -2.44 | -2.88 | -3.32 | -3.76 | -4.64 | -3.15 / -3.15 |
| IEX native original | 1/6/2 | -6.46 | -6.84 | -7.22 | -7.60 | -8.36 | 0 / 0 |
| IEX native quality | 0/7/2 | 0 | 0 | 0 | 0 | 0 | n/a |
| SIP/ IEX sector, either | 0/0/0 | 0 | 0 | 0 | 0 | 0 | n/a |

Quality/native SIP 3.67 completed/window, mean stressed P&L $1.41, 269 shares, $5.38 extra stress cost; realized window-end drawdown $1.64 (not intraday risk or true closed-session). Quality daily stressed +$2.55,-$1.64,+$14.64. Best CORZ, best Dec23; removal of both leaves $3.79, worst joint removal -$5.11 (Dec23 and PL), verified in the subsequent directional checkpoint. Incremental quality vs original $8.84/8.73/**8.62**/8.51/8.29, one extra trade, improvement entirely Dec21 (without best day $0; without best symbol $1.40; joint $0). Dec23 native original and quality identical: two completed (CORZ/GPK), 75 shares, 0 unknown, net $16.14/15.39/**14.64**/13.89/12.39. No selection of later winner, no promotion; keep this as a forward candidate only with known execution costs and independent sessions.

**Separate legacy:** [final quote-screen artifact](https://github.com/sjar1/swing-trading-radar/actions/runs/51446249712) 17710364609 verified SHA-256, Dec23 both feeds closed to 2:59 CT. Current 54/54 each, IEX shared usable 3/54 vs SIP 31/54; DV/RAMP absent. Four recovery portfolios zero completed/unknown/share/net (all stress levels); no best symbol/day. SIP payoff-filter UPST trial row 18 shares $1.08/.90/.72/.54/.18, not admitted; BOX rejected payoff trial negative, ten unscored trial rows and one rejected BOX trial; UPST is a separate unadmitted row, no inference about profitability. No pooling with core or bridge.

**Regression:** 416/416 full, 130/130 exact collector sparse tests. Only Bot 2 research files, documentation and isolated data-only pin; no orders, credentials, paid data, Bot 1 or trading strategy changes. Next: confirm separate push artifact and exact risk cells; pin shared-history repair pre-open (avoid additional redundant evening run), verify Dec24 new roster and prior commitment, audit shortened session separately, continue prospective holdout; prior/history verification requires actual subsequent session evidence. Active estimates 15–25 min artifact audit, 20–35 min pre-open integration/receipt checks (after later frozen manifesto exists), 20–40 min shortened closed session only when available. Morning automation remains confirmed at Dec24 4:00 CT; no all-work-before-open guarantee.

### December 23 · 2:56 p.m. Central — directional breadth risk and actual prequote headroom (research only)

Implemented an aggregate 3×3 SIP-reference pass/fail/unknown versus each IEX proxy pass/fail/unknown for the predeclared 50/60/65% thresholds, exact full-population bounds and observed-only estimates, separately for all frozen names and the prior-only quality cohort. Keep both symbol-decision counts and counts of distinct five-minute boundaries with any false pass, false fail, unresolved pass or confirmed pass. A whole market boundary is correlated across stocks; 32,000 slots are not 32,000 independent trials. Delayed SIP's own unknowns remain explicit. Candidate cohort thresholds characterize that cohort only and are not assumed representative. Native bars retain different endpoint semantics.

New aggregate-only intersection: IEX slots with peer coverage as the *sole* missing prequote input (using the identical existing confidence audit) are compared with exact native-universe breadth, delayed SIP reference and native peer-coverage gate. Record native-gate-and-reference-pass/false-pass/unresolved-pass counts. This is diagnostic headroom, not candidates, trades, quotes, or profit. All symbol-level sidecars are temporary memory only; no additional provider requests, no changes to screen, strategy, executions, safeguards or credential use. Validated backward compatibility with both prior Dec 23 aggregate artifacts; the older reports do not contain the exact directional partitions or boundary counts and are marked unavailable for that diagnostic.

Retrospective bounds from [second diagnostic](https://github.com/sjar1/swing-trading-radar/actions/runs/51433647274), 64 aligned boundaries, 32,000 universe slots: there were zero identified full-native-bound disagreements at 50/60/65%. With 10,000/1,000/500 SIP-pass slots and 3,000/2,800/2,000 unidentified native bounds on known SIP slots, and 7,750/500/0 native-bound passes overall, missing joint cells permit **0–750 / 0–500 / 0** native passes against *unidentified* SIP references respectively (arithmetic bounds, not measured counts); 65% produced no exact native pass at all. Do not interpret zero observed disagreement as proof of correctness. Earlier report had 62 sole-peer-missing universe slots, but native-pass/ref-pass intersections cannot be established from marginals alone. No new closed report from [2:49 CT expanded run](https://github.com/sjar1/swing-trading-radar/actions/runs/51434891059); latest [fallback](https://github.com/sjar1/swing-trading-radar/actions/runs/51434957426) skipped collection. Dec 21–22 expanded matrix remains zero qualified trades, no profitability conclusion. Dec 23 partial is not a closed session.

Validation: 412/412 full tests, 127/127 exact data-only sparse checkout tests, including constructed false-pass, false-fail, unresolved-pass, same-boundary correlation, sole-peer intersection, invalid count rejection and legacy compatibility. Next: pin only the separately authorized data-only workflow after tests and verify artifact; evaluate 3:35 CT closed receipt separately, all 24 expanded variants at 0/1/2/3/5 cents (2 cents primary) and legacy/bridge separately, no cumulative partial pooling. Establish across-session evidence, including missing DIA and same-feed prior SIP overlap; do not loosen 75% minute peer gate or promote proxy without independent held-out session validation. Active review estimate 25–45 min once closed inputs exist; roster/history follow-through 30–60 min when subsequent frozen manifests exist. No PAPER order authorization or Bot 1 changes.

### December 23 · 2:46 p.m. Central — independently repeated SIP history and direct native/SIP comparison

[Second separately authorized push diagnostic](https://github.com/sjar1/swing-trading-radar/actions/runs/51433647274) completed successfully, artifact 17705089578 (SHA-256 verified), captured 2:43:23 CT, matched cutoff 2:19 CT, uploaded 2:46:10 CT. Both data-only captures used the identical pre-open frozen snapshot and prior-only cohort. `bot2_peer_history_review.repeated` returned **matched** for 14/14 exact day fingerprints, 2,028/2,028 fully supported symbol/time slots and 28,392/28,392 positive volume observations per retrieval, zero changed days. This establishes repeatability of post-open prior SIP retrieval for this cohort **on December 23 only**; it is not a pre-open commitment, full 500-stock history verification or evidence of live SIP execution. Commit full 500-stock rolling prior after actual closed slot and compare against next session; no prior closed commitment found for today's evaluation. Native/map endpoint differences remain.

Direct IEX native vs SIP minute comparison across the same 64 entry boundaries and 500 target names (32,000 slots, not independent samples): 21,536/25,084 jointly observed directions agreed, 3,548 differed; 6,916 missing one or both. For SIP-identified 50/60/65% full-universe thresholds, native IEX finite bounds agreed 19,250/18,500/25,000 of 22,250/21,300/27,000 respectively, zero identified disagreements, remainder 3,000/2,800/2,000 unknown. Observed-only native breadth agreed on all SIP-identified threshold slots in this one partial session, but this is not proof on SIP-unknown cases, missing prices, quote availability or trades, and thresholds share correlated observations. Native cohort-only observed breadth disagreed 2,000/22,250, 3,497/21,300, 3,932/27,000. IEX minute peer gate still 0/32,000 and native count gate 32,000/32,000. Do not substitute native prices/market breadth or relax qualification; prospective multi-session agreement, explicit false-pass rates, independent quote/price and cost-checked outcomes required before considering a shadow strategy change. Same-window cohort rereads unchanged (IEX 7,174/9,100 minutes valid, 1,926 missing; SIP 9,062/9,100 valid, 38 missing). 3:35 CT closed capture and regular-session holdout still future. Prior Dec21–22 quality/native delayed-SIP bridge (separate 20-min-before-close windows): 9 completed, 1 unknown, +2c $0.91, without best symbol -$5.11 / without best day -$1.64. Today's positive partial CORZ observation cannot be pooled until matched close-window evaluation; no strategy promoted. Final tested source `858339710d0afc05c3de234f78463b5a72c3fd37`, workflow `36dc57c036c642d7cdb0a458304b76634d670ca6`, 409/409 regression and 125/125 sparse tests, no orders. The 4:15 CT progress and tomorrow 4:00 CT development tasks now explicitly carry closed-slot, rolling prior and 24 fixed-arm review forward.

### December 23 · 2:43 p.m. Central — midday delivery, live peer bounds, SIP history, and offline review

* **Delivery:** [12:27 slot fallback](https://github.com/sjar1/swing-trading-radar/actions/runs/51410520589) started 12:46, captured 12:46:56, published at 12:49:24; matched cutoff 12:24 CT (partial). Exactly one attempt marker (17694802537), aggregate 17696606356 (download SHA-256 matched). [Later real duplicate skip](https://github.com/sjar1/swing-trading-radar/actions/runs/51432764766) logged `verified_slot_already_captured`, attempts=1, prior run 51410520589; capture/test/upload skipped, no artifact. 2:00 scheduled job 51425386272 was the DST-counterpart morning cron (27 14 UTC), not an accepted midday primary. Close slot 3:35 CT is future at this checkpoint; no closed artifact yet.
* **Midday coverage:** IEX 63,810/117,500 minute rows (54.31%); 4,827/6,110 cohort (79.00%); DIA 52/235. SIP 110,663/117,500 (94.18%), cohort 6,081/6,110 (99.53%), DIA 234/235. Recent valid peer pairs 120/500 IEX vs 419/500 SIP, 375 peers required for 500-name target exclusion. IEX deficient at 21,500/21,500 aligned target slots; 62 solely missing peer coverage, 16 within cohort. SIP 11,288/21,500 structural prequote slots had only prior-history unavailability; no qualifying quote or trade inferred. Same-window reread unchanged (absent remains absent).
* **Engineering:** [data-only research source](https://github.com/sjar1/swing-trading-radar/commit/f6e33f519abcceb1a8a9257d25350ee4d2610162) + [authorized collector pin](https://github.com/sjar1/swing-trading-radar/commit/639165467292f58c5e218f2aae53b3b7de316dfd), then [direct native/SIP comparator and offline artifact validator](https://github.com/sjar1/swing-trading-radar/commit/858339710d0afc05c3de234f78463b5a72c3fd37) + [isolated pin](https://github.com/sjar1/swing-trading-radar/commit/36dc57c036c642d7cdb0a458304b76634d670ca6). 409/409 branch regression and 125/125 exact sparse checkout tests passed; shell syntax validated; code blob hashes checked. Only Bot 2 research branch and separately authorized data-only workflow changed. No trading or strategy deployment. Native bars are proxies with differing endpoint timing, never substituted minute prices. Exact bounds for 50/60/65% breadth use target-excluded finite population; missing directions can be all up or all down. Diagnostic only.
* **First live diagnostic:** [push capture](https://github.com/sjar1/swing-trading-radar/actions/runs/51432473240) aggregate 17703843080, matched cutoff 2:14 CT, captured 2:37:09 CT, artifact 2:39:36 CT (partial, push not schedule). Verified aggregate ZIP digest and frozen snapshot ID, 64 entry boundaries × 500 = 32,000 slots, 26 × 64 = 1,664. IEX 92,795/172,500 (53.79%), cohort 7,065/8,970, DIA 65/345. SIP 162,661/172,500 (94.30%), cohort 8,932/8,970, DIA 343/345. IEX minute peer-pair availability 32.97%, native 85.26%; native count gate 32,000/32,000 vs minute 0/32,000. SIP minute/native availability 89.40%/99.92%, both gates 32,000/32,000. At 50% and 60%, *all* IEX full-universe minute breadth bounds unknown; 65% 31,000 unknown, 1,000 identified failures. Native IEX bounds still unknown at 12,250/12,500/7,000 slots respectively. SIP minute bounds unknown 9,750/10,700/5,000 despite passing count gate. IEX cohort observed 50% threshold disagreed with identified SIP full-universe reference 3,488/22,250 (15.68%); at 60% 4,321/21,300 (20.29%), at 65% 4,985/27,000 (18.46%). Do not replace market-wide breadth with biased cohort. Of 10,549 jointly observed IEX/SIP minute direction pairs, 9,557 agree and 992 differ; 21,451 missing one or both. No gate relaxations. IEX/SIP fixed-window rereads unchanged, including missing rows. SIP 16,708/32,000, 1,540/1,664 cohort structural prequote complete but still no prior-at-open proof.
* **Prior SIP:** first post-open retrieval for the frozen 26 stock cohort: 14 regular closes Dec 3–22, all 28,392/28,392 positive native five-minute volumes, all 2,028 symbol/time-of-day slots supported across 14/14 days. Full and per-day SHA-256 receipts, no raw volume upload. Offline `bot2_peer_history_review.py` reconciled actual peer and prior receipt aggregates; second same-session independent receipt still required. Roster overlap 497/500 in both Dec21→22 and Dec22→23, 26/26 prior cohort members retained in later universe. Dec21→22 added ANNX/DOCN/TROX; Dec22→23 added DNOW/MTCH/SHC, removed CTRE/KDK/TROX. These are roster additions, not verified SIP history. Closed commitment verification now binds previous frozen roster to older aggregate digest, recovers at most 26 removed names using same prior dates and flags new unverified names. No prior closed SIP commitment was available for Dec23; no backdating or mixing IEX prior with SIP. Second push diagnostic [run 51433647274](https://github.com/sjar1/swing-trading-radar/actions/runs/51433647274) pending at this checkpoint for independent prior receipt and direct native versus SIP comparison.
* **Profitability and repeatability:** [offline descriptive diagnostics](https://github.com/sjar1/swing-trading-radar/commit/6abbaff6738791dbbc0131c6fa36e261ae4e3245) add completed per closed day, trade days, shares, additional cost, net per trade, realized end-of-session drawdown at 0/1/**2**/3/5 extra cents/share, and missing-outcome flags, no alteration to frozen prospective protocol. Dec21 and Dec22 archived closed original expanded IEX reports: all 24 arms zero completed, unknown=0, net and incremental grids $0 across all cost levels, no basis for P&L/trade, drawdown or best-day/symbol. Missing pretrade coverage persists; no-trade is not evidence of profitability. Dec23 latest [expanded partial](https://github.com/sjar1/swing-trading-radar/actions/runs/51431589772) artifact 17705595403, through 2:31 CT: all 24 zero completed and unknown, 500 available; skips missing current volume 314, missing prior 196, missing market 56, coverage 18. **Not a closed holdout result.** Bridge separately through 2:11 CT: overlapping SIP native/complete-minute/quote-free arms (original and quality) each same one CORZ 36-share hypothetical trade, unknown 1 each, costs grid $12.24/$11.88/$11.52/$11.16/$10.44; both best symbol and day removal leaves $0, quality-minus-original $0. Do not sum overlapping arms. Legacy [read-only quote-screen partial](https://github.com/sjar1/swing-trading-radar/actions/runs/51431589844) artifact 17704388483: Dec23 SIP 1 UPST hypothetical payoff-filter row 18 shares $1.08/$0.90/$0.72/$0.54/$0.18, IEX no completed row, not admitted cost-comparison recovery books; independent trials include stop and unscored outcomes. Separate models/feeds, no cross-family aggregation or profitability inference.
* **Carry forward:** retrieve 3:35 closed slot after due, validate primary/fallback receipt and duplicate skip; compare same-day SIP history fingerprints and full 500-stock closed commitment. Obtain Dec23 regular-session core closed report at verified registered revision; run prospective manifest separate from Dec21–22 development, all 24 arms and costs/drawdown/concentration, independent partial bridge and legacy. Dec24 shortened session separately; no rollover of shortened session into full-day 14-session prior. If new data only after open, report unavailable rather than presume. Active additional effort ~20–35 min closed delivery and coverage review, 20–35 min receipt/commitment and peer audit, 25–45 min core/bridge/legacy closed reviews, 10–15 min documentation (dependent on artifact availability). 4:15 CT progress automation and 4:00 CT Dec24 development already configured; no guarantee of delivery or all engineering pre-open. All PAPER safeguards unchanged.

### December 23 · 10:28 Central — first live automatic backup validated

[Fallback run 51381385597](https://github.com/sjar1/swing-trading-radar/actions/runs/51381385597) automatically invoked by successful [expanded upstream 51381336982](https://github.com/sjar1/swing-trading-radar/actions/runs/51381336982), created 10:25:54 CT. Trusted source gate, slot-marker upload 17683521973 at 10:26:25, credential-free tests, frozen snapshot and GET-only collection all passed. Aggregate 17683243308 uploaded 10:27:50 CT, archive SHA-256 verified. Actual matched cutoff 10:04 CT, captured 10:26:25 CT, morning slot 59 min late relative to original 9:27 due. Frozen digest and 26-stock rank identical to original pre-open archive, both feeds usable, PAPER_DRY_RUN, zero orders, raw temporary only. New exact auditor validates as a **fallback**, primary still missing; no on-time receipt implied. Latest 95-minute partial: IEX 28,543/47,500 universe, 2,130/2,470 cohort, 493/494 cohort native (215 native-only); SIP 45,333/47,500 universe, 2,464/2,470 cohort, 494/494 native (6 native-only); DIA 23/95 IEX and 95/95 SIP. All 3,420 same-window repeated slots/feed unchanged; IEX cohort minute 340, cohort native 1, benchmark minute 74, benchmark native 4 still absent; SIP 6 cohort minute absent. Single-symbol retry again returned zero recovered on eight requests, including both missing DIA required endpoints. IEX benchmark windows strict all four complete 1/15, DIA-only gap 12, other proxy gap 2, native pair available in 6 DIA-only gaps. SIP 15/15 all benchmarks. This confirms recovery of automated delivery via backup, not permanent primary cron repair, valid real-time IEX minute repair, or cross-session closed validation. Subsequent unsuccessful upstream event skipped as expected; live dedup for successful upstream after receipt to be checked separately. One cumulative partial per date when comparing coverage; no independent trade outcome or profitability claim.


### December 23 · 10:25 Central — authorized delivery fallback, genuine DIA retry and cohort repeatability

**Engineering and isolation.** [Collector source](https://github.com/sjar1/swing-trading-radar/commit/3a80c9051e5f5554c80c19b6219555adcbf071c4) and [authorized dedicated workflow update](https://github.com/sjar1/swing-trading-radar/commit/3e34d10d40d07ef84d2a094012b84a54d6ec0e6f) preserve original cron, exact DST gate, 500-stock frozen universe, read-only permissions, disabled orders and pinned sparse checkout. New workflow_run fallback listens only to completed successful same-repo/main Bot 2 expanded workflow ID 462557323, checks event identity, freshness/same-day and 15 minute grace, picks newest due slot, uses the existing frozen snapshot. Job concurrency serializes market-data capture. A small aggregate-only attempt marker precedes data requests; query and validate prior marker/run/summary metadata before another attempt. At most two attempts/slot, 20 min cooldown on missing/failed result; valid same-slot scheduled or fallback matched capture prevents duplicates. No marker for manual/push diagnostics; those remain separate. API/listing uncertainty fails closed. Event fallback depends on actual upstream completion; it cannot guarantee delivery if events stop; GitHub pending jobs may be replaced under concurrency ([GitHub docs](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)). [Offline audit](https://github.com/sjar1/swing-trading-radar/commit/3cb2c860a3d540d217f1d16b93f3121e2d5a3112) labels fallback receipts separately without converting them to primary successes. Tests 395/395 on pinned source, 118/118 exact sparse isolated suite, six stubbed shell-gate cases (including successful receipt, cooldown, wrong source, missing snapshot and failed metadata), 29/29 focal fallback/audit tests after branch-only audit addition. Candidate YAML and shell parsed; no other workflow edits, credentials, strategy deployment, paid feed, private storage or order changes.

**New separate diagnostic observed.** [Configuration push run 51380539401](https://github.com/sjar1/swing-trading-radar/actions/runs/51380539401), artifact 17682487317 upload 10:24:19 CT, SHA-256 verified, captured 10:22:26 CT, matched partial through 9:59 CT (90 minutes), zero orders. Frozen snapshot digest and prior-only cohort order match Dec 23 archive exactly. IEX 27,147/45,000 valid minutes (60.33%), 2,025/2,340 cohort (86.54%), 467/468 cohort native blocks (200 native-only); SIP 42,984/45,000 (95.52%), 2,335/2,340 (99.79%), 468/468 cohort native (5 native-only). DIA IEX 23/90 vs SIP 90/90; direct single-symbol GET of raw same-feed bars (no pagination, no imputation) confirmed all 67 missing DIA and 2 missing QQQ rows; 3 selected cohort symbols had 104 gaps, 3 other universe symbols 257, all remained absent. Eight requests; zero recovered/lost/revised; no substitution. At this cutoff DIA's two exact endpoints happen to be present, but across 14 completed decision boundaries only one IEX has all four benchmark windows; 11 DIA-only gap, two other proxy gap, six of the 11 had native DIA pair available. SIP four complete 14/14. Alpaca [bar aggregation FAQ](https://docs.alpaca.markets/us/docs/market-data-faq) explains why trades with non-price-updating conditions may not emit bars. True IEX missing bars cannot be reconstructed as verified prices; current data recovery did not fix real-time DIA. Quote snapshot independent of historical window: cohort 25/26 within 5 s, 26/26 within 60 s. Fixed-cutoff reread IEX 315 cohort minutes, 1 cohort native, 69 benchmark minutes, 3 benchmark native remain absent; SIP 5 cohort minutes remain absent, no benchmark/native gaps. All 3,240 minute/native slots per feed unchanged; no recovered, lost, revised or invalid-either. This is within-session repetition, not independent sessions.

**A second blocker quantified.** New entry-window audit: IEX strict complete 0/7,000 universe and 0/364 cohort; 7,000/7,000 missing peer coverage, including every cohort slot. 6,500/7,000 benchmark gap, 6,642 minute-gap, 2,106 prior volume incomplete, 387 native volume missing (overlap, do not sum). Only DIA-gap native-pair headroom zero once all other conditions required. SIP structurally price/native/market/peer complete 4,292/7,000 universe and 351/364 cohort (96.43%), but both groups lack frozen prior SIP volume entirely: not qualified, cannot use delayed SIP as live IEX. Continue prior same-feed SIP commitment at genuinely closed capture; do not relax peer guardrail.

**Cross-session validation.** Recomputed from original pre-open Dec 21/22/23 frozen artifacts: Dec 21 and 22 prior-only cohort native block availability 1,663/1,664 and 1,661/1,664; universe 29,905/31,808 and 29,433/31,808 matched, 192 universe slots/day unobserved from roster changes. Dec 23 next snapshot unavailable. Two distinct available *partial* data-only session reports: [Dec 22](https://github.com/sjar1/swing-trading-radar/actions/runs/51142154267) IEX cohort 5,431/6,370 (85.26%), SIP 6,364/6,370 (99.91%), DIA IEX 93/245 vs SIP 245/245; today's latest IEX 86.54%, delayed SIP 99.79% above. Actual IEX cohort rosters exactly verified against prior-only archives both days. Each report repeats its own fixed window with no changes; different horizons, not independent minute observations or closed session proof. Do not pool the three Dec 23 cumulative captures. Selection based solely on prior native data, not returns, trades or later observations.

**Expanded scanner separately:** [partial report 51376558691](https://github.com/sjar1/swing-trading-radar/actions/runs/51376558691), artifact 17680198777 through 10:02 CT, 500/500 stocks, 210 watch-decision checks at 125% (59 missing current, 14 missing prior volume, 42 low volume, 80 price, 13 benchmark/market, 2 continuity). Each of all 24 expanded variants has 0 completed/unknown trades and $0 at 0/1/2/3/5 extra cents per share; best symbol/day dependence undefined. Bridge independently partial, both feeds original/quality zero outcomes. No new closed session or evidence of profitability. Today next confirm a genuine workflow_run fallback with usable artifact and correct gate, then primary noon and close delivery. No trading authorization changes.


### December 23 · 10:06 Central — scheduler delivery diagnosis and successful manual quality capture

**Two distinct failure modes.** The [dedicated workflow](https://github.com/sjar1/swing-trading-radar/actions/workflows/bot2-data-quality.yml) (464002220) is active on the default main branch. Winter cron 27 15/18 UTC and 35 21 UTC maps to 9:27/12:27/15:35 CT; 14/17/20 UTC counterparts are intentionally rejected. The repaired [gate](https://github.com/sjar1/swing-trading-radar/blob/63c2265d9934c560da7e9dce74c3d2f19eb2627f/bot2_data_schedule_gate.py) accepts the same-day intended morning event even at 10:04 CT (37 min late), rejects the delayed DST counterpart; 23/23 gate and audit tests passed. The [Dec 22 skipped run](https://github.com/sjar1/swing-trading-radar/actions/runs/51183597770) used the old wall-clock-hour gate; three late scheduled jobs had successful gate but skipped all collection steps. Today's 4:06 CT [push run](https://github.com/sjar1/swing-trading-radar/actions/runs/51305299003) preceded the 5:05 CT [frozen snapshot upload](https://github.com/sjar1/swing-trading-radar/actions/runs/51315839700) (artifact 17654794843); no collector artifact, expected safe skip. Today's repository schedule-event listing had 10 UTC-date runs, all before local midnight; most recent repo-wide schedule created 20:41 CT yesterday, and latest dedicated 18:40 CT yesterday. Current 9:27 intended slot has no visible run, independently confirmed on the dedicated Actions page before dispatch; no evidence this morning's gate ever executed. Event-driven expanded reports continue to arrive. [GitHub documentation](https://docs.github.com/en/actions/how-tos/troubleshoot-workflows) acknowledges delayed/dropped scheduled jobs; [status](https://www.githubstatus.com/) did not report an incident today at review. Likely trigger delivery interruption, not proven global outage or permanently dropped event.

**Manual diagnostic, not scheduler proof.** [Run 51376718350](https://github.com/sjar1/swing-trading-radar/actions/runs/51376718350), workflow_dispatch, main, created 10:04:25 CT, captured 10:04:50 CT, completed successfully; artifact 17681451595 uploaded 10:06:11 CT, SHA-256 verified. Pinned code unchanged. Credential-free suite, frozen snapshot download, GET-only collection and upload all passed. Aggregate is partial through 9:39 CT (matched 70 minutes), PAPER_DRY_RUN, zero orders, raw observations temporary only. Universe minute coverage IEX 21,454/35,000 (61.30%), SIP 33,444/35,000 (95.55%); prior-only 26-stock cohort IEX 1,602/1,820 (88.02%), SIP 1,818/1,820 (99.89%). IEX native-supported cohort blocks 364/364 (144 native-only); SIP 364/364 (2 native-only). IEX DIA 18/70 minutes vs SIP 70/70, IEX both needed DIA endpoints absent, native and reported trade at sampled gap; all SIP proxies complete. IEX current-quote coverage 314/500 within 5s and 491/500 within 60s, cohort 22/26 and 26/26 respectively, all four benchmarks within 2s (quote snapshot distinct from earlier matched bars). Same fixed-window reread cohort and benchmarks: all 2,520 slots/feed unchanged (minute + native); IEX 218 cohort-minute, 54 benchmark-minute and 2 benchmark-native still absent; SIP 2 cohort-minute still absent; zero recoveries, losses or revisions. Exact-repeat evidence, not independent-session repeatability. Historical quote pairs 11/14 valid on each feed; zero planned strategy quote keys, closed matrix unavailable; no profitability inference.

**Next:** verify 12:27/15:35 CT scheduled deliveries and genuinely closed output. Consider a narrowly scoped, artifact-deduplicated event-driven fallback from the existing Bot 2 expanded report (same repository/main/success and frozen snapshot, safe fixed windows, no orders); require explicit separate authorization before altering the dedicated workflow trigger. Distinguish on-time, late, fallback, and manual receipts, with missing expected slots never counted as success. Manual capture salvaged partial evidence, not the missed real-time observation. No workflow edit, order/credential/trading-authorization change, paid sources, or other-bot modifications.


### December 23 · 9:59 Central — second opening partial and dedicated scheduler still unverified

Recovered [expanded partial run 51370272273](https://github.com/sjar1/swing-trading-radar/actions/runs/51370272273), artifact 17678382340, uploaded 9:36 CT, IEX replay through 9:33 CT. 500/500 available, 15 in frozen opening watch, 120 entry checks: 80 minute-volume valid, 34 missing current, 6 missing prior; native confirms 114/120, 34 native-only (5 above 125%), no conflicts or missing native with prior. At 125% 19 low volume, 51 price reject, 2 minute continuity, 8 missing market (all with missing proxy endpoints), no prequote keys, all 24 core variants 0 completed/unknown, $0 all five costs. Both bridge feeds partial through 9:13 CT, original and quality native arms zero outcomes, not closed.

Matched snapshot through 9:14 CT: IEX 26/500 full22, 216/500 peer pairs, DIA two endpoints absent; delayed SIP 306/500 full22, 471/500 peers, all proxies complete. IEX quote snapshot at 9:35 CT, 504/504 valid, 278/504 within 5s, 494/504 within 60s, all four proxies under 1s. This is not the dedicated 26-name capture and quotes are not synchronous with the matched earlier window. At 9:58 CT no local-day dedicated scheduled run or artifact visible; first intended 9:27 CT slot 31 minutes overdue. [Dedicated collector](https://github.com/sjar1/swing-trading-radar/actions/workflows/bot2-data-quality.yml) still enabled. The gate repair has not yet been exercised by a verified scheduled event; diagnose trigger delivery separately from gate logic. A safe manual data-only run can provide diagnostics but cannot demonstrate scheduler reliability. No live orders, workflow changes or strategy promotion in this status check.

### December 23 · 9:34 Central — opening partial report and scheduler check

Verified [expanded partial run 51363611932](https://github.com/sjar1/swing-trading-radar/actions/runs/51363611932), artifact 17675402205, through 9:03 CT, uploaded 9:05. 500/500 stocks with available bars, 15 opening-watch stocks, 30 decision checks over two boundaries. Minute volume 19/30 valid; 10 missing current and one prior; native confirms 29/30, 10 native-only, no disagreement or extra above 125%. At 125% RVOL 14 pass, 12 price stops and two missing market/proxy context; 0 prequote setups, all 24 variants 0 completed/unknown and $0 at 0/1/2/3/5 extra cents. Quote snapshot (9:05 CT, universe incl. four proxies) 504/504 valid, 327/504 within 5s, 497/504 within 60s, four benchmarks within 1s. Paired delayed SIP and bridge waiting in this early expanded report, not available. Latest fallback workflow-run jobs at 9:17, 9:22 and 9:27 CT had successful gate steps but skipped replay/upload; no later expanded artifact verified. No new closed session or profitability conclusion.

At 9:34 CT, dedicated [data-only quality capture](https://github.com/sjar1/swing-trading-radar/actions/workflows/bot2-data-quality.yml) active, initial 9:27 slot due seven minutes earlier, but no Dec 23 local-day scheduled run visible in the complete UTC-date schedule listing (10 events as of query; previous local-day event excluded). Thus scheduled repair not yet empirically verified; not proof of a failed or dropped invocation. No dedicated cohort minute/freshness report yet. No manual dispatch or workflow/trading changes in this status check.

### December 23 · pre-market engineering batch — filter bottlenecks, quote budgets and prospective profitability robustness

**Filter attribution.** [Dec 21 closed expanded](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167), [Dec 22 closed expanded](https://github.com/sjar1/swing-trading-radar/actions/runs/51168630243). Added [first-failure funnel reviewer](bot2_filter_funnel.py), validates full eight RVOL probes, nested thresholds, exact denominators and cost/unknown counts. 4,736 distinct symbol-decision slots on frozen opening watches (50 and 24; not unique trade opportunities). At 125%: 2,138 missing current volume, 799 missing prior volume, 936 low relative volume, 286 price reject, 268 minute continuity reject, 309 market context unavailable. Thus 3,514/4,736 (74.2%) first fail a missing data requirement, 936 (19.8%) RVOL, 286 (6.0%) price; no quote-eligible setups or completed trades. 231–309 of the 309 missing-market stops also had missing proxy endpoints (sharp aggregate overlap bounds, not DIA-only and not necessarily the only blocker).

| RVOL threshold | Volume pass | Price stops | Minute coverage stops | Missing market stops | Quote-eligible setups |
|---:|---:|---:|---:|---:|---:|
| 125% | 863 | 286 | 268 | 309 | 0 |
| 115% | 934 | 302 | 299 | 333 | 0 |
| 110% | 970 | 312 | 314 | 344 | 0 |
| 100% | 1,050 | 335 | 353 | 362 | 0 |
| 95% | 1,094 | 348 | 370 | 376 | 0 |
| 85% | 1,185 | 369 | 407 | 409 | 0 |
| 75% | 1,273 | 395 | 446 | 432 | 0 |
| 0% | 1,799 | 559 | 656 | 584 | 0 |

All levels zero completed/unknown/no-fill and zero cost net across 0/1/2/3/5c. At 110% another 107 pass relative volume, all stop downstream; even removing RVOL threshold adds zero quotes. No conclusion that these checks otherwise qualified, and no reason to relax volume now. Native recovery adds 2,118 usable volume checks including 428 above 125%, not minute price or market-context recovery. First-failure counts, not independent marginal effects. [Quote planning](bot2_strategy_quotes.py) now preserves per-level first-failure and prequote counts without any additional GET.

**Quote efficiency.** Added deterministic bounded two-feed request planner, uses exact preplanned keys and whether a prior record was observed (all observed statuses equal, no quote prices, outcomes or signal selection). Complete one-sided records first then common missing keys, preserve remaining IEX-only coverage, do not spend surplus SIP-only requests without potential matched counterpart. Spread ties over half-hour strata deterministically. Cap unchanged at 30/feed; no new network calls. Exact exhaustive small-state tests (1,024 combinations) verify maximum possible paired key coverage under caps; synthetic one-request/feed example improves theoretical matched keys from 1 to 2, not actual market quote coverage. Data-only capture computes shadow aggregate from samples before the unchanged chronological request sequence; not deployed or a claim of achieved savings. Last Dec 22 aggregate had 0 planned strategy keys on 1,080 checks, so empirical improvement unavailable; an empty plan is not success. Actual timeout/provider failures and partial quote records remain missing, not extrapolated to portfolios.

**Profitability robustness.** Added [joint concentration and fixed-family reviewer](bot2_profit_robustness.py). All 24 expanded core variants remain zero closed trades across Dec 21–22; no inference. Bridge separately at equal 20-before-close partial cutoffs: SIP quality native had 9 completed, 1 unknown, 0 no-fill, $4.79/$2.85/$0.91/−$1.03/−$4.91 net at 0/1/2/3/5 extra cents, and **−$1.64** removing union of best PL and Dec 21 (overlap removed once), worst symbol/day union **−$3.59** (AMKR and Dec 21). Original SIP native 8/1/0, −$7.71 at 2c, −$8.03 worst joint. On matched dates quality-minus-original incremental +$8.84/+$8.73/+$8.62/+$8.51/+$8.29; +$1.40 at 2c without best incremental symbol XE, $0 without Dec 21, $0 worst joint. No repeatable improvement; no strategy promotion. Legacy quote-screen replays unchanged and excluded from these matrices. The joint exercise is descriptive, dropping realized contributions without reallocating trades.

**Prospective protocol frozen before opening:** [manifest](bot2_profit_holdout_v1.json), all 24 fixed expanded IEX arms (23 comparisons vs reference), no winner selection, development through Dec 22 only. First 20 regular sessions Dec 23–Jan 25 2027; Dec 24 shortened session is separate ([NYSE calendar](https://www.nyse.com/trade/hours-calendars)). Original [expanded workflow](https://github.com/sjar1/swing-trading-radar/blob/main/.github/workflows/bot2-expanded.yml) checkout pinned to 1defdc2589c14bd909666708cfe44958ab58c50e; later reports must carry verified run/artifact/head/checkout provenance, same-named variant from different pin not pooled. Interim reports available, final diagnostic requires complete expected dates and zero unknown portfolio outcomes across family; explicit alternative-specific 20 completed and ten nonzero incremental days, positive absolute and incremental stress after worst joint exclusion, common two-session block sign randomization with family max statistic, adjusted threshold .05. Conditional on independent sign-exchangeable blocks, not proven for markets; exploratory screen, not trading rule or approval. Missing or no-trade data do not pass. All 20 dates unobserved at registration; no retrospective substitutions, no mid-window tuning of this experiment. Future research can be separate. No claim of return or operational profitability.

**Regression:** 378/378 local Bot 2 tests (+24), 101/101 exact isolated data-only test selection on development branch. New diagnostics, shadow budget and protocol are branch-only; existing main data-only pin and all workflows unchanged pending actual scheduled verification. No orders, trading authorization, credentials, paid data, strategy deployment or other bots changed. First scheduled collector 9:27 CT; no new closed trading session as of this batch.

### December 23 · 6:06 Central pre-market — exact scheduler evidence and independent coverage review

Found the existing [schedule evidence auditor](bot2_schedule_audit.py) still classified runs by the old wall-clock-hour gate. Added a separate exact-gate mode (CLI default, legacy explicit) using scheduled run ID, matching artifact metadata and downloaded aggregate `collection_trigger`/`schedule_gate` slot identity. Checks accepted due time, integer delay, actual capture time and upload chronology, expected matched 20-minute-delayed cutoff from session boundaries, zero orders, temporary raw retention, and IEX/SIP status. A successful job without verified aggregate remains unidentified, never assigned to a guessed slot; a late morning run is still morning even if it produces a closed capture. Manual/push runs and conflicting artifacts are not schedule proof. The [repaired workflow](https://github.com/sjar1/swing-trading-radar/actions/workflows/bot2-data-quality.yml) remains unchanged. Actual [repo schedule event listing](https://github.com/sjar1/swing-trading-radar/actions) at 6:06 CT contained 10 UTC-date events, no same-local-day data-only schedule runs; all three intended local slots (9:27, 12:27, 15:35 CT) still future. Dec 22's missed captures remain missing.

Added [entry-window aggregate reviewer](bot2_entry_window_review.py), separate from quote-sample shadow review. Validates schema, frozen input digest, matching IEX/SIP cutoff, universe and cohort denominators, exact joint missing-input partitions, native/minute matched direction and close discrepancies, and explicit DIA-only headroom. No use of missing SIP prior as known; strict prequote and a prior-excluded structural coverage diagnostic are separate. One latest nonconflicting matched cutoff per date, repeated cumulative captures not independent, conflicting cutoff excluded, closed-only pooling and missing closed dates explicit. Added a canonical SHA-256 frozen snapshot identifier to data-only capture and audit (same algorithm as existing confidence comparison) so changed histories or rosters cannot be silently merged. Aggregate only, no raw prices, extra GET calls, credential, workflow or trading changes.

Ran reviewer on [available Dec 22 partial data-only artifact](https://github.com/sjar1/swing-trading-radar/actions/runs/51142154267): new entry-window field not captured by its older pin, explicitly unavailable; no pooled result, no reconstructed data or profit. Synthetic regressions include delayed morning/closed capture, unknown slot on missing artifact, unavailable feed, wrong cutoff, duplicate and conflicting aggregate observations, shortened day, incorrect digest, missing prior, and generated DIA-gap coverage. **354/354 local Bot 2 tests (+18), exact installed data-only suite selection 93/93 on branch.** New code stays on research branch while initial live schedule verification remains outstanding. Dec 23 market has not opened; earlier closed cost-grid results unchanged. No orders, trading authorization, paid data, other bot changes or deployment.

### December 23 · pre-market follow-up — independent native coverage and full-window benchmark diagnostics

Verified the [December 23 pre-open frozen snapshot](https://github.com/sjar1/swing-trading-radar/actions/runs/51315839700), artifact 17654794843, uploaded 5:05 CT, with matching SHA-256 archive digest, 500 names, frozen at 5:05:12 CT, 14 prior sessions ending Dec 22. The successful snapshot job did not run intraday replay or order steps. No new Dec 23 market session data yet. This recovers **yesterday's independent native availability evaluation**, not yesterday's missing closed minute/quote capture.

| Evaluated day (cohort selected before its open) | Quality cohort valid / matched entry blocks | Universe valid / matched entry blocks | Universe unobserved blocks (roster changes) | Fully covered cohort stocks |
|---|---:|---:|---:|---:|
| Dec 21 (Dec 22 archive) | 1,663 / 1,664 (99.94%) | 29,905 / 31,808 (94.02%) | 192 | 25 / 26 |
| Dec 22 (Dec 23 archive) | 1,661 / 1,664 (99.82%) | 29,433 / 31,808 (92.53%) | 192 | 23 / 26 |
| Two distinct sessions | 3,324 / 3,328 (99.88%) | 59,338 / 63,616 (93.28%) | 384 | 48 / 52 stock-session slots |

Full-universe expected 64,000 slots across the two days: 4,278 observed absent, 384 unavailable due to later roster changes; do not relabel the latter as absent bars. All cohort symbols matched. Two overlapping historical archive comparisons each identical 503,958/503,958 slots (497 common names, 13 dates); these are pairwise checks, not independent samples. The previously specified worst-day-rank sensitivity picks the same 26 as the existing rank on each of Dec 21 and Dec 22; no incremental advantage. Dec 23 preselected cohort overlaps yesterday's by 23/26 and has 1,664/1,664 entry-block observations with all 14 prior volumes vs 19,219/32,000 across the full universe; 24/26 selected have all 14 prior opening volumes. **No evidence of quote completeness, executable timing, or profit from native availability alone.** Do not select a different strategy using these two days.

Branch-only development: [entry-window audit](bot2_data_confidence.py) enumerates every completed aligned entry decision, reports exact joint prequote completeness and marginal/sole/multiple missing reasons for the entire frozen universe and fixed prior-only quality cohort, and separately counts price/native/market/peer completeness where prior is unobserved. Explicitly tests DIA-only context gaps, same-feed completed native endpoint pair availability, matched native/minute direction and exact-close agreement or conflict, and advancing-count agreement; SPY continuous 16-minute requirement and all other inputs remain intact. Counts potential DIA-only coverage headroom only when every other prequote input is present, never calls it repaired minute price or an eligible trade. On unobserved minute endpoints, native direction could differ and exact receipt timing is unknown. No network calls, no new data requests, no quote/trade selection, no raw prices or symbol output. Integrated as an optional aggregate in [data-only capture](bot2_data_capture.py), but **not pinned to the current main workflow yet**: allow the newly repaired scheduler to be tested without another revision change. [Cohort series audit](bot2_data_cohort.py) pools explicitly requested independent dates, rejects conflicts, distinguishes unobserved membership from absent values, and preserves missing archives as unscored. New tests cover native disagreement, sole/multiple gaps, no SPY relaxation, SIP prior unknown, out-of-window bars, regular and shortened sessions, and missing/duplicate archives.

**Regression:** 336/336 local Bot 2 tests (+15); exact data-only test selection 93/93. Full-size synthetic 500-name grid using today's frozen prior (not real current prices), 64 entry decisions, 32,000 universe and 1,664 cohort slots; completed audit in 5.49s locally, including injected DIA endpoint gap affecting two decisions. No new live market/strategy outcomes or cost results before open; prior closed core and partial bridge/legacy results remain separate. Verify actual schedule and aggregate artifact first, then pin this tested diagnostic only when appropriate and continue matched closed-session comparisons. Main workflow remains at the previously installed schedule-gate revision, no changes to orders, credentials, authorization, paid sources, other bots, or trading strategy rules.

### December 23 · 4:05 Central — December 22 closed-session review, partial bridge sensitivity and scheduler diagnosis

Recovered [Dec 22 expanded closed](https://github.com/sjar1/swing-trading-radar/actions/runs/51168630243) artifact 17593353573, [Dec 21 expanded closed](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167) artifact 17481185135, final [Dec 22 legacy](https://github.com/sjar1/swing-trading-radar/actions/runs/51211244671) artifact 17611529547 (same day data as 17599102865), and [latest data-only](https://github.com/sjar1/swing-trading-radar/actions/runs/51142154267) artifact 17582367483. All zero-order dry runs. As of pre-open Dec 23 no new session. Do not count repeated daily replays as independent days.

**Expanded core — genuinely closed, 24 arms evaluated separately.** Dec 22 through 14:59 CT, 500 scanned/available, 24 in opening watch, 0 quoted events; 1,536 volume checks, 572 minute-supported vs 671 missing current/293 missing prior, 662 native-only extra (145 above 125% RVOL), 1,234 native confirmed, 9 missing native, 0 conflicts. Dec 21 3,200 checks / 1,227 minute valid / 1,467 current and 506 prior missing / 1,456 native-only / 283 above 125% / 2,683 confirmed / 11 native missing / zero conflicts. Across two closed sessions every one of the 24 expanded variants has 0 completed trades, 0 outcome unknowns, $0 at every 0/1/2/3/5 extra cents-per-share round-trip cost, $0 incremental versus reference, best day/symbol and ex-best undefined. No qualifying sample, not evidence of profitability. Missing price/volume/market input counts are distinct from missing outcomes. Paired benchmark quality only through 14:39 CT Dec 22, IEX full22 26/500, peer pairs 245/500, DIA both endpoints missing; SIP 380/500, 481/500 and all four proxies complete. 

**Bridge research — NOT closed even inside the outer closed artifact.** Both days' bridge cutoff 14:40 CT, 20 minutes before close. Added [bridge window audit](bot2_bridge_window_review.py) that keeps equal relative cutoff/feeds/cohorts distinct, verifies 0/1/2/3/5c grids and counts, deduplicates identical days, reports missing sessions and best-symbol/day dependence, never labels these partial results full-session performance. Two-day window totals in dollars (extra 2c primary); multiple variants overlap and must not be summed:

| Bridge arm | Completed / unknown / no-fill | 0c | 1c | 2c | 3c | 5c | 2c ex-best symbol | 2c ex-best day |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| IEX original native / complete_minutes | 1/6/2 | -6.46 | -6.84 | -7.22 | -7.60 | -8.36 | 0 (XE) | 0 (Dec21) |
| IEX quality native / complete_minutes | 0/7/2 | 0 | 0 | 0 | 0 | 0 | n/a | n/a |
| SIP original native / complete_minutes / quote_free | 8/1/0 | -4.05 | -5.88 | -7.71 | -9.54 | -13.20 | -9.67 (ONON) | -6.07 (Dec22) |
| SIP quality native / complete_minutes / quote_free | 9/1/0 | 4.79 | 2.85 | 0.91 | -1.03 | -4.91 | -5.11 (PL) | -1.64 (Dec21) |
| SIP original ADX | 8/0/0 | -8.32 | -10.15 | -11.98 | -13.81 | -17.47 | -13.94 | -6.07 |
| SIP quality ADX | 10/0/0 | -5.94 | -8.26 | -10.58 | -12.90 | -17.54 | -16.60 | -5.91 |
| SIP compression (either roster) | 1/0/0 | -2.97 | -3.06 | -3.15 | -3.24 | -3.42 | 0 | 0 |

Other IEX ADX arms one completed/0 unknown/1 no-fill, same -$7.22 stress; quote-free IEX original 0/3/2 and quality 0/5/2. Sector and IEX compression no outcomes. Dec 22 SIP original and quality native both 5 completed, no missing outcome, +$0.62 base / -$0.51 1c / -$1.64 2c / -$2.77 3c / -$5.03 5c; no incremental cohort benefit Dec 22. Quality native/complete_minutes/quote_free had positive pooled +$0.91 under stress driven by Dec 21 and PL, fails both leave-best tests, negative 3c/5c, one unknown, delayed retrospective and truncated windows. Retain for diagnosis, reject promotion and no profitability assumption; need truly closed matched independent sessions. Do not select a winning arm on these two evaluated dates.

**Legacy quote-screen separate:** Dec22 final IEX 52/54 current, 2 shared usable; SIP 54/54 current, 37 shared usable, both closed 14:59 CT. No baseline admitted rows, no completed or missing portfolio outcomes, $0 at all costs, ex-best undefined. Exploratory all-trial-tags portfolio via actual risk allocation IEX 0 qualified completed/unknown; SIP 1 qualified completed HIMS, 1 no-fill GTLB, 1 missing_update ZETA, net -$3.75/-$4.00/-$4.25/-$4.50/-$5.00 at 0/1/2/3/5c, best symbol HIMS/day Dec22, ex-best 0 because only one outcome. RIOT IEX missing-market rejected hypothetical -$3.22/-$3.68 stress excluded. No pooling with core or bridge and no inference from no trades.

**Data-only and actual schedule failure:** final push capture 12:34 CT (245 minutes), IEX 68,912/122,500 minute rows and 5,431/6,370 cohort; SIP 116,053/122,500 and 6,364/6,370. Native universe 22,698/24,500 vs 24,492/24,500; cohort 1,271/1,274 vs 1,274/1,274. Full22 cohort 0/26 vs 26/26; cutoff peer pairs 134 vs 436/500; DIA missing both IEX endpoints. At 12:30 CT shadow known prequote 6/26 IEX and 8/26 SIP, both 0 full complete; SIP prior entirely unavailable. IEX live freshness 322/500, 25/26 within 5s; historical quote pairs 11/14 vs 13/14, not joined across timestamps. Fixed repeat 17,640 slots unchanged including absences, zero recovered/lost/revised/invalid. 1,080 planned volume checks, no prequote-eligible keys, zero extra requests, no actual positive quote plan; matrix unavailable partial. No closed data-only report or prospective SIP commitment for Dec22, no confidence-conditioned net. The repository schedule listing has 23 total Dec22 scheduled events; two distinct data-only runs [51161923567](https://github.com/sjar1/swing-trading-radar/actions/runs/51161923567) and [51183597770](https://github.com/sjar1/swing-trading-radar/actions/runs/51183597770) started 14:28 and 16:13 CT, success but checkout/data/upload skipped (confirmed job steps/log timestamps). Wall-clock NY gate accepts only hours 10/13/16, actual NY hours 15/17, so scheduled collector missed both; neither generated an artifact. Exact old cron occurrence not exposed in archived logs. [GitHub schedule documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) documents delays and trigger expression. Added [pure gate](bot2_data_schedule_gate.py) tests accepting correctly identified same-day late winter/summer event while rejecting DST counterpart, early, overnight and weekend; proposed isolated workflow splits existing combined UTC cron strings into equivalent six individual occurrences (same intended NY 10:27,13:27,16:35 and no extra cron times), reads exact schedule identity and run creation, accepts same-day correct event until 20:00 NY, still requires today's pre-open snapshot, records actual delay and trigger metadata; no credentials or market-data request scope changes. Push/manual do not prove scheduled repeatability. No attempt to reconstruct unseen Dec22 data or retrospective SIP commitment. 

**Installation verification (Dec 23 pre-open):** [main a251cb7](https://github.com/sjar1/swing-trading-radar/commit/a251cb7d916c0fe5ffc09df0fa54c5996fdc4122) changed only `.github/workflows/bot2-data-quality.yml`, using tested branch revision `63c2265d9934c560da7e9dce74c3d2f19eb2627f`. [Push run 51305299003](https://github.com/sjar1/swing-trading-radar/actions/runs/51305299003) completed successfully: checkout and schedule/snapshot gate ran; setup, collection and artifact upload skipped, no artifact. This is expected pre-open without the verified same-day snapshot and is not confirmation of a live scheduled capture. The next valid scheduled capture is the actual prospective verification; no dispatch or retroactive snapshot substituted.

**Regression:** 321/321 local Bot 2 tests (+13), exact isolated sparse gate suite 78/78, YAML and shell syntax validated. Next: verify actual scheduled capture and full delayed close, prior commitment created before next evaluation day; if no frozen snapshot or positive quote keys, flag unavailable, then evaluate cost grids and dependency. No orders, trading authorization, credentials, paid subscriptions, strategies, other workflows or other bots changed. 

### December 22 · 12:55 Central — cross-session aggregate attribution and latest capture (partial)

Isolated [workflow commit f368fd2](https://github.com/sjar1/swing-trading-radar/commit/f368fd2febcafc4350ccf036f98c63e3f74c79f7) installed tested SIP commitment/verification support, only data-only file, unchanged schedule and permissions. [Run 51141339469](https://github.com/sjar1/swing-trading-radar/actions/runs/51141339469) job and all steps successful including prior-artifact lookup (partial so no prior lookup needed) and data-only tests, aggregate artifact 17582611852. Cutoff 12:29 CT (240 minutes), two feeds OK, zero orders, no raw retention. 1,056 volume checks on opening watch 24, zero prequote keys; zero extra requests, completion now null. Actual first positive planned-key capture and closed matrix still pending.

IEX 67,657/120,000 minute rows, 5,329/6,240 cohort, 22,239/24,000 native, 1,245/1,248 cohort native; SIP 113,730/120,000, 6,234/6,240, 23,992/24,000, 1,248/1,248. Cutoff peer pairs 148/500 IEX, 446/500 SIP, full22 cohort 0/26 and 26/26. Historical diagnostic quote pairs 8/14 IEX vs 11/14 SIP, live IEX 294/500 and 24/26 within 5s distinct receipt times. Same-window reread groups 17,280 slots, zero changed/recovered/lost/invalid; IEX 5,329/6,240 minute, 1,245/1,248 native, 801/960 benchmark minute, 181/192 benchmark native, SIP 6,234/6,240, 1,248/1,248, 960/960, 192/192. No new independent day. Shadow decision 12:25 CT: IEX DIA two missing and IWM one missing, both three/four sign unknown; SIP both advancing, 26/26 prior unknown. IEX 6 and SIP 7 known cohort prequotes, 0 full complete. Across three aligned shadow stamps (12:00,12:20,12:25) 21/78 vs 23/78 known cohort quotes, 0/78 fully verified both, 2/2 matched three-proxy observed agreement plus one unknown, 1/1 matched four-proxy observed agreement plus two unknown. Within SIP 3/3 observed three/four agreement. Coverage vs profitability remain distinct.

Added [public aggregate paired matrix attribution](bot2_confidence_public.py) so future closed in-run paired 24-variant output retains compact per-symbol **simulated** trade count, total net cents and shares only, no individual decision times, prices, quotes or raw data. Reconciles against all five extra cost grids and counts, deduplicates matched IEX closed sessions, pools baseline/trial separately, net and incremental stress excluding best symbol/day, no-fill and unknown, net/trade, missing sessions explicitly unknown. Prior selection fixed and explicit evaluation dates. CLI accepts data-only artifacts, returns null variants for current two expected sessions (no matching closed confidence matrices). Cross-session concentration cannot be derived from daily best-symbol names alone; aggregate symbol attribution solves that without raw archiving. Seven new tests incl. tamper rejection, two-day concentration, no data and no closed result. Full local **308/308**, exact sparse suite **71/71**. Deploy only into isolated data-only workflow after tests; all trading/other bots unchanged. Need closed delayed capture and independent session reread; no profitability inference and no strategy promotion.

### December 22 · 12:51 Central — first bounded collection and prospective SIP history commitment (partial)

Authorized isolated workflow [commit b771265](https://github.com/sjar1/swing-trading-radar/commit/b7712658963a0463b08b32895f49380f47d02be2) changed only pin, sparse modules and unittest target, not schedule or order/credential permissions. [Run 51140263919](https://github.com/sjar1/swing-trading-radar/actions/runs/51140263919) succeeded; artifact 17582176771 matched through 12:24 CT (235 minutes). No orders, both feeds OK, exact core planner evaluated 1,032 volume checks across 24-stock opening watchlist and found **zero** prequote-eligible keys; zero additional GETs, zero matched requests, no percentage of observed planned keys meaningful. Fixed empty plan completeness field to null rather than vacuous true. No actual positive request test yet; synthetic test covered one real planned key (mocked provider), budget and rate limits. Closed core replay deliberately unavailable in partial capture.

| 235 minute cutoff | IEX | delayed SIP |
|---|---:|---:|
| Universe valid minutes | 66,395/117,500 | 111,391/117,500 |
| Cohort valid minutes | 5,229/6,110 | 6,104/6,110 |
| Universe valid native five-minute | 21,797/23,500 | 23,492/23,500 |
| Cohort valid native five-minute | 1,219/1,222 | 1,222/1,222 |
| Cohort continuous recent 22 | 1/26 | 26/26 |
| Cutoff peer pairs (universe) | 146/500 | 445/500 |
| Historical diagnostic quote pairs OK | 10/14 | 12/14 |

At 12:20 CT decision, IEX DIA both endpoints absent, SIP all four present. IEX cohort 25/26 missing required minute continuity, 26/26 peer and benchmark fail, 18 unsampled, one no prior quote; 7 known prequotes and 0 complete. SIP cohort 26/26 continuous but 18 unsampled and all 26 same-feed prior unknown; 8 known prequotes, 0 full complete. Latest IEX receipt quote freshness 314/500 and 21/26 within 5s, distinct timestamp. Across noon and 12:20 decisions, exact matched three-proxy advancing-sign comparison 2/2 agreement, four-proxy 1/1 observed agreement with second unknown, not independent sessions. 15/52 and 16/52 known cohort quote slots, 0/52 full complete both. Fixed same-window repeat 16,920 slots identical incl. absences, no changes: IEX 5,229/6,110 cohort minute, 1,219/1,222 native, 784/940 proxy minute and 177/188 native; SIP 6,104/6,110, 1,222/1,222, 940/940, 188/188. Repeated cumulative same-session observations not independent reliability or profitability. No new strategy return, no closed Dec 22 at check.

**Prospective SIP history:** [commitment utility](bot2_sip_commitment.py) now tests SHA-256 digest of same-feed, roster-fixed, 14 regular-session native volume history (positive volume or null). At completed delayed close, existing SIP history + just-finished regular session rolls the baseline forward, shortened session excluded consistent with existing prior calendar. No raw bars or per-stock volumes exported, only digest, exact earlier dates, roster hash/count and creation time. Both 500 universe and frozen 26 cohort commitments. Later verification requires prior artifact creation strictly before evaluation open, exactly same 14 dates and roster, and matched reread values; changed/missing roster or dates explicitly unavailable, changed volume mismatch. A prior cohort can be tested even when today's roster changes if its symbols remain in today's universe. Proposed workflow reads only earlier closed aggregate artifact from the same data-only workflow (bounded 20 runs on last prior regular session), reuses existing SIP history requests at close; no new market-data calls or extra permissions. A verified digest is retrospective reproducibility of already committed data, not live SIP entitlement, nor proof data was received at historical trade time. Today's first commitment cannot be created until closed delayed feed is available; no later independent verification yet. No strategy rule changes, no SIP confidence promotion, no raw retention, no orders.

301/301 full local Bot 2 regression tests (+8 since previous 293), exact updated sparse checkout 64/64. YAML and bash syntax validated. Includes prospective close, shortened session, roster/date mismatch, changed/missing value, numeric stability, future artifact and wrong feed rejection, no raw output, no planned-key coverage null. Existing expanded/bridge and legacy reporting maintained separately; prior latest partial cost grids remain no-trade and no profit inference. 
### December 22 · 12:46 Central — bounded strategy-specific quote capture (partial)

User authorized extra read-only requests within existing no-additional-cost data access, temporary raw only and aggregate output. Implemented [strategy quote planner/collector](bot2_strategy_quotes.py) and integrated into isolated [capture](bot2_data_capture.py). Planner runs exact expanded core scan with same frozen IEX prior and completed matched minute data, explicit no-network placeholder reader, excludes separate timing family, enumerates all prequote keys (including volume sensitivity setups), deterministic chronological then symbol order, no quote or outcome-based ranking. For IEX and separately delayed SIP use identical IEX-planned keys; SIP is quote-coverage comparison only (IEX prior not relabelled). Reuse valid observed rows from existing sample; up to 30 additional requests per feed, 50-second target budget per feed, paced 0.55s, one guarded GET per key (existing 15-second network timeout), no retry on errors/429, truncated responses explicitly unobserved. Request cap/time cap and exact planned/observed/uncaptured counts; timing budget checked before each request, not a hard wall-clock guarantee on socket I/O. No new paid services, feeds, credentials, orders or storage. Aggregate matched counts only. Full closed IEX paired 24-arm comparison in runner, no public paired trade ledgers or raw quotes. Partial or SIP core evaluation marked unavailable. Missing quote records (budget/provider) remain unavailable, never zero profit; historical observed missing pre or post retained. Existing independent confidence scoring and repeat checks remain. Actual new workflow capture pending.

Offline 293/293 full regressions (+9 new), exact expanded sparse checkout 56/56, including synthetic closed capture with one planned key shared by feeds, full 24-arm comparison, no public ledgers, capped/reused keys, 429 no retry, truncated/out-of-window quotes, observed missing update. Fixed shared test window fixture to avoid short-session test order contaminating new tests; first full run exposed this, rerun green.

New expanded [run 51137325404](https://github.com/sjar1/swing-trading-radar/actions/runs/51137325404), artifact 17580539231 partial through 12:32 CT, all 24 expanded variants zero completed/unknown/net at 0/1/2/3/5 extra cents (2 primary), best day/symbol undefined. 1,056 volume checks, 428 minute valid, 455 current missing, 173 prior missing; 449 extra native-only (100 pass 125%), 877 native confirmed, 6 missing native, 0 conflicts. Bridge separately partial through 12:12, 24 portfolios incl. minute references zero completed/unknown and net. New [legacy run 51139126393](https://github.com/sjar1/swing-trading-radar/actions/runs/51139126393) cutoff 12:40 CT IEX / 12:20 CT SIP, 24/54 and 45/54 current, 0 vs 22 shared usable, no admitted portfolio rows. Trial RIOT rejected missing market -$3.22/-$3.68 stressed, HIMS qualified stop -$3.75/-$4.25 stressed, ZETA missing update unchanged; no inferred profitability. All separate from confidence test; no newly closed session yet. At 12:45 Central repository schedule event listing still 8 with no data-only schedule event; 12:27 slot within gate, not verified. Need next closed IEX capture to exercise full paired real comparison, and prospective same-feed SIP prior design preserving no raw historical storage; do not claim retrospective same-day SIP history is frozen.

### December 22 · 12:35 Central — authorized confidence capture and paired research harness (partial)

User authorized wiring the existing shadow scorer and regression tests into the isolated data-only workflow. Main [commit 6c46c0f](https://github.com/sjar1/swing-trading-radar/commit/6c46c0fc926c78d22bedef51b6aacfd9aa29bb57) changes only .github/workflows/bot2-data-quality.yml: new tested pin c92cf8603b20621ee9f0df162f3f1734b1134143, two sparse-checkout files and confidence unittest target. Exact sparse set 41/41 local tests; [push run 51136489897](https://github.com/sjar1/swing-trading-radar/actions/runs/51136489897) succeeded, all jobs/steps success including tests, GET-only collection and artifact upload. Recovered aggregate artifact 17578794101; zero orders, temporary runner-only raw, both feeds OK. No schedule, credentials, order permission, paid data, strategy implementation or other workflow modified.

Capture started 12:29 CT, matched through 12:04 CT (215 minutes). **Actual historical shadow decision 12:00 CT**, not the latest cutoff. In that decision, four proxies complete on both feeds; fixed three- and fixed four-proxy all-advancing indicators both false in each feed (one comparable observation, 1/1 agreement each within and across feeds, not repeatability). Cutoff four minutes later again missing DIA two endpoints and IWM one in IEX; bounded queries for latest missing minutes no reported trades. No benchmark removed. IEX cutoff peer pairs 134/500, SIP 441/500; recent full22 2/26 and 24/26. Live IEX receipt snapshot 307/500 and 23/26 within five seconds, not joined to earlier decision.

| Matched coverage, 215 minutes | IEX | delayed SIP |
|---|---:|---:|
| Universe minutes | 61,547/107,500 (57.25%) | 102,136/107,500 (95.01%) |
| 26 cohort minutes | 4,832/5,590 (86.44%) | 5,584/5,590 (99.89%) |
| Universe native five-minute bars | 20,013/21,500 | 21,492/21,500 |
| Cohort native | 1,115/1,118 | 1,118/1,118 |
| Quote pairs OK (all 14 samples incl. benchmarks) | 13/14 | 13/14 |
| Shadow decision stocks with known prequote, universe | 10/500 | 10/500 |
| Shadow decision stocks with known prequote, cohort | 8/26 | 8/26 |
| Complete shadow decisions, cohort | 0/26 | 0/26 |

Decision failures overlap: IEX cohort minute gaps 26, broad-market peer failure 26, quote not sampled 18, native volume missing 1; 7 observed scores in 1–79 bin, 1 zero, 18 null. SIP cohort prior same-feed unavailable 26, quote not sampled 18, minute gaps 3; all 26 null. Quotes were not assessed for remaining 18; this is not a declaration that none could be valid. Cohort IEX 26/26 prior observed at this timestamp; SIP prior still not relabelled. Across entire universe IEX minute gap 497, peer failure 500, 265 prior incomplete, 62 native missing, 490 unsampled; SIP 242 minute gap, one native missing, 500 prior unknown, 490 unsampled. Price continuity, quote freshness and full input eligibility must remain distinct.

Exact-window repeat for both feeds: identical valid 4,832/5,590 IEX cohort minutes, 1,115/1,118 native, 723/860 proxy minutes, 163/172 proxy native; SIP 5,584/5,590, 1,118/1,118, 860/860, 172/172. All other rows absent on both reads; zero recovered/lost/revised/invalid across 15,480 slots, second overlapping same-day run not independent days. Existing data-only schedule listing at 12:34 still eight repo schedule events, no data-only schedule run; 12:27 slot awaits runner until 1:00 CT gate ends. Push-triggered success is not scheduled repeatability. Closed after 3:00 CT and delayed feed holdback; no closed Dec 22 evidence.

**New offline research** [confidence audit](bot2_confidence_review.py) reconciles score buckets/quote and failure denominators, deduplicates exact timestamps, excludes conflicts and compares matched feeds only when signs known. Four available Dec 22 captures, three pre-score, one comparable shadow decision, Dec 21 missing shadow capture; both closed shadow sessions unavailable. [Paired confidence experiment](bot2_confidence_experiment.py) uses the same frozen, complete IEX session and all 24 expanded strategies; baseline vs added confidence veto independently replays capital allocation, fills, risk and all 0/1/2/3/5c extra cost cases, +2c primary, missing/no-fill counts, per-trade net, incremental and ex-best day/symbol. Missing requested quote key stops evaluation and reports unavailable (first detected key, not exhaustive missing count). It excludes ancillary timing family from core replay; no production scan change. Synthetic positive control, native veto, missing pre-observation, missing post-update, wrong cutoff/feed, and pooled matched-day accounting passed. Real confidence-conditioned variants require same-feed raw minute/native bars and strategy-specific quote records; aggregate public artifacts lack symbol/decision join, so no real incremental estimate. No raw bundle retained or published. Existing expanded Dec 21 closed [run 50897985167](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167) all 24 0 trades/0 unknown/0 cents at every stress, ex-best undefined; Dec 22 partial latest [run 51130945844](https://github.com/sjar1/swing-trading-radar/actions/runs/51130945844) independently 24 same, bridge partial separately 24 reported portfolios incl. minute references all zero/unknown zero; no profitability. New [legacy](https://github.com/sjar1/swing-trading-radar/actions/runs/51136471718) through 12:28 CT IEX, 12:08 CT SIP, 28/54 vs 48/54 current, 0 vs 22 shared usable, zero admitted portfolio rows. Separate trial observations unchanged: RIOT rejected missing market hypothetical loss -$3.22 base/-$3.68 stress (23 shares); HIMS qualified trial stop -$3.75/-$4.25 stress (25 shares), ZETA missing update; no pooling with admitted portfolios or expanded and no new outcome. No inferring profit.

**Next decision:** retain all present hard checks and delayed SIP as retrospective measurement only. Freeze proposed thresholds before subsequent independent sessions; require complete scheduled captures, denominator-specific coverage and cohort stability before evaluating confidence effects. A proposed safe next block is data-only in-run paired core experiment at close (aggregate results only; explicit missing quote keys), plus prospectively frozen same-feed SIP history analogue. Existing authorized collector only samples ten stocks plus proxies, so true strategy-specific coverage potentially needs extra no-cost read requests; measure request budget and get separate authorization before changing live collection scope or workflow. Do not promote strategies absent sufficient untouched closed trades, positive stressed net after costs and ex-best symbol/day, realistic missing outcomes and repeated data checks. 284/284 local Bot 2 regression tests, +16 since previous block. No orders, other bots, strategy deployment, paid data or private-store changes.

### December 22 · data confidence shadow prototype (partial; 12:26 Central)

Implemented [data confidence](bot2_data_confidence.py) as a read-only, same-feed, decision-time research diagnostic; no trading eligibility or orders, no deployment. Fixed aligned 5-minute decisions require 22 completed valid minute prices, the immediately previous completed native 5-minute volume bar, 14/14 prior IEX native observations for that slot, complete four-proxy context (SPY 16 minutes plus QQQ/IWM/DIA endpoints), at least 75% of other universe members with matched price endpoints (375 of 499 for 500), and a valid uncrossed positive-size quote strictly before the decision and at most five seconds old. Research index is 100 times the minimum measured component fraction; absent native bar or invalid/stale quote is a hard zero, unobserved quote or same-feed prior history is null; any missing requirement fails the separate completeness flag. Score is a proposed data-quality diagnostic, not a probability, return forecast, or replacement for strategy risk gates. Native volume cannot fill minute prices. SIP prior is unknown until correctly frozen same-feed inputs exist. Historical quotes sampled only for a subset; no forward-fill, post-decision quotes, live later quotes, or cross-feed substitution. Fixed-three vs four-proxy 15-minute advancing sign agreement is shadow-only and null when any necessary endpoint absent. Collector integration produces only aggregate buckets and failure counts, reuses already fetched data, and adds no data requests. Score timing is retrospective replay, not proof of actual historical receipt latency.

**Replay of available data-only aggregate artifacts (matched cutoff, not contemporaneous live quote snapshots):** [11:14 CT](https://github.com/sjar1/swing-trading-radar/actions/runs/51125526314) artifact 17573738876; artifact 17573859748 [11:24 CT](https://github.com/sjar1/swing-trading-radar/actions/runs/51126942879); artifact 17577103750 [11:49 CT](https://github.com/sjar1/swing-trading-radar/actions/runs/51132902681). All from same partial session, not independent days. These are cutoff-aligned coverage diagnostics, not earlier historical quote sample stamps.

| Cutoff Central | IEX cohort full22 /26 | IEX full-universe peer pairs /500 | IEX four proxies | IEX possible complete inputs | SIP cohort full22 /26 | SIP universe pairs /500 | SIP four proxies | SIP upper bound (not verified complete) |
|---|---:|---:|---|---:|---:|---:|---|---:|
| 11:14 | 3 | 194 | incomplete | 0 | 25 | 457 | complete | 25 |
| 11:24 | 3 | 151 | incomplete | 0 | 25 | 439 | complete | 25 |
| 11:49 | 1 | 134 | incomplete | 0 | 24 | 428 | complete | 24 |

SIP upper bound is for price/context prerequisites only; complete decision count not identifiable, lower bound zero, same-feed prior unavailable and quote/native co-occurrence missing. Current prototype records no full SIP pass without frozen SIP prior. Cannot sum overlapping windows or match later live quote timestamps. No sign concordance can be reconstructed from historical aggregate-only artifacts. Latest dedicated run still 51132902681 at 12:25 CT; complete schedule event listing 8 total with no data-only event yet; 12:27 and 15:35 CT slots not yet due at check. No closed Dec 22 evidence. Expanded partial 24 variants and legacy/bridge evidence remain as documented below, zero expanded outcomes and net at 0/1/2/3/5 cents additional round-trip stress (2 primary), no established profitability or concentration estimate. No new expanded artifact at check.

**Prior-only ranking sensitivity:** rank by worst prior daily native availability then total then symbol, versus existing total-only; both selected exactly same 26 using frozen Dec 21 pre-open vol archive. Dec 21 evaluated using the subsequent Dec 22 pre-open archive (which includes Dec 21 as latest history). Both 1,663/1,664 valid native slots (99.94%), 25/26 fully covered; broader selection 29,905/31,808 matched slots (94.02%), 497/500 matched and 192 unobserved slots from three missing symbols. Ranking alternative gives no incremental improvement on this one later archived session; retain existing cohort until multiple untouched sessions, do not infer executable minutes or profit. Method proposed after availability of these archives, so this is exploratory, not an independent final holdout.

**Regression:** 268/268 local Bot 2 tests, 19 added (including integrated mocked two-feed capture with only strictly prior quotes and public aggregate output). Fault injections stale/future/same-timestamp/crossed/missing quotes, missing price with native volume, prior/native missing, DIA, peer gaps, wrong-session cutoff, after-decision bars, no SIP prior substitution and unknown benchmark sign agreement; complete synthetic positive control also passes. Next authorized research: freeze scoring version, gather multiple scheduled closed sessions, measure coverage-by-reason, quote availability and matched three/four sign agreement, preregister holdout evaluation; compare all strategy combinations only on genuinely matched inputs and preserve missing outcomes. Main workflow unchanged; live confidence capture requires separate authorization to include new module in sparse checkout and update pin. No credentials, paid data, raw upload, trading rules, orders or other bots changed.

### December 22 · 12:15 Central fixed-window live validation and two-session benchmark isolation (partial)

User separately authorized **only** data-only workflow checkout-pin update. Main [commit 16d44da](https://github.com/sjar1/swing-trading-radar/commit/16d44daefe86442d345086a608b0e82326e73c9f) changed exactly one line, from prior pin to 9d3b0087b7668726688c28b9335d88ca14dddd10. No schedule, credentials, trading rules, other workflow or bot changed. [Push-triggered run](https://github.com/sjar1/swing-trading-radar/actions/runs/51132902681) successful, 22 pinned tests passed, both feeds OK, zero orders. Matched cutoff 11:49 Central, 200 minutes, same preselected 26, still partial. First genuine same-cutoff raw comparison performed in runner, only aggregate evidence retained.

| Feed / group / series | Identical valid rows | Absent on both reads | Expected |
|---|---:|---:|---:|
| IEX 26 minute | 4,522 | 678 | 5,200 |
| IEX 26 five-minute | 1,038 | 2 | 1,040 |
| IEX 4 benchmarks minute | 669 | 131 | 800 |
| IEX 4 benchmarks five-minute | 152 | 8 | 160 |
| SIP 26 minute | 5,195 | 5 | 5,200 |
| SIP 26 five-minute | 1,040 | 0 | 1,040 |
| SIP 4 benchmarks minute | 800 | 0 | 800 |
| SIP 4 benchmarks five-minute | 160 | 0 | 160 |

No recovered, lost, revised or invalid rows in any group; missing observations remain missing. Both reads identical in this one run, not general feed reliability or independent-session evidence. IEX DIA 77/200 valid minutes, two required endpoints absent; IWM 193/200, one required endpoint absent; SPY 200/200 and QQQ 199/200 required endpoints complete. Bounded exact-minute queries for newest DIA and IWM gaps each returned **no reported IEX trade** despite valid native five-minute bar. Delayed SIP all four 200/200. This is evidence of persistent single-feed sparsity in those sampled minutes, not proof about all gaps or permission to remove a benchmark. IEX full-universe minute coverage 57,794/100,000 vs cohort 4,522/5,200 (86.96%); SIP 95,105/100,000 vs cohort 5,195/5,200 (99.90%). Continuous recent 22-minute windows only 1/26 IEX, 24/26 SIP. Native 18,664/20,000 IEX, 19,993/20,000 SIP. Latest live IEX quote freshness 273/500 and 20/26 within five seconds; within 60s 481/500 and 26/26. Historical quote pair 10/14 IEX, 11/14 delayed SIP; not fill evidence. No paid feed, no raw retention.

**Cross-session coverage:** recovered all eight Dec 21 expanded snapshots from [first intraday](https://github.com/sjar1/swing-trading-radar/actions/runs/50860271654) to [closed](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167), and two new Dec 22 [11:58](https://github.com/sjar1/swing-trading-radar/actions/runs/51129938869) and [12:03](https://github.com/sjar1/swing-trading-radar/actions/runs/51130945844) partials. Seven Dec 22 cumulative reports and eight Dec 21 reports audited separately with fixed watchlists.

| Session / status | IEX four-proxy complete | IEX DIA gap windows | IEX fixed-three availability diagnostic | SIP four-proxy complete | Repeated aggregate blocks identical |
|---|---:|---:|---:|---:|---:|
| Dec 21 closed (matched bridge incomplete) | 1/8 | 7/8 | 8/8 | 8/8 | 347/347 |
| Dec 22 partial through 12:03 | 1/7 | 6/7 | 7/7 | 7/7 | 143/143 |

These historical matched endpoints exclude the later dedicated 11:49 Central cutoff (different diagnostic sample), where IWM also failed. Fixed-three test is a coverage-only sensitivity, **not a deployable rule**. No benchmark substitution or forward fill. Same source/watchlist within each day; repeated cumulative summaries count once, not independent prices. Latest expanded Dec 22: 390/912 minute-supported volume inputs (42.76%), 384 current missing, 138 prior missing; 379 native-only added including 85 above 125%, zero disagreements, native confirmed 769/912 (84.32%), five native missing. All 24 variants zero trades/unknown, zero net and incremental at 0/1/2/3/5 extra cents, +2c primary, best day/symbol undefined. Dec 21 closed independently zero; Dec 22 close unavailable at 12:15. Bridge partial separately native signals original/quality IEX 1/2 SIP 2/3, all entry-screen rejected, no trades/unknown, cost grids zero. [Newest legacy](https://github.com/sjar1/swing-trading-radar/actions/runs/51131808517) partial (IEX 12:07 CT, SIP 11:47 CT) 21/54 and 48/54 current, 0 and 21 shared usable, no portfolio rows, costs zero; previously documented RIOT/HIMS trial stops and SIP ZETA missing quote update unchanged, not pooled with expanded.

**Scheduling:** workflow active on default main, correct winter slots 9:27, 12:27, 3:35 CT (15:27,18:27,21:35 UTC); alternate UTC cron entries guarded by runner New York hour. Complete repo schedule-event listing available at 12:11 CT (8 runs, none for workflow 464002220); expected 9:27 capture not observed, other slots still future. Manual/push captures cannot prove scheduler healthy. [GitHub schedule behavior](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) permits queue delay/drop; current runner-hour gate can skip delayed starts past its hour, but reason for missing morning run unknown. New [schedule evidence auditor](bot2_schedule_audit.py) distinguishes manual/push, future, awaiting, not observed, failed, success without artifact, and artifact present, DST aware with explicit verified session. [Capture repeat review](bot2_capture_review.py) validates denominators, feed/cutoff, group counts and unavailable reports; neither tool changes execution. Full local Bot 2 suite **249/249** passed including 14 new tests. Next: confirm actual 12:27 schedule artifact and after-close capture; no schedule change authorized, no claim today closed. Keep current guards; test prospective benchmark availability + sign/regime concordance with frozen 3- vs 4-proxy shadow, strict missing-context veto, volume/executable minute separation, independent session holdouts and stressed net after costs. Consider explicit coverage and missing-outcome floors, no promotion from empty samples. No orders, credentials, paid data, raw archive or other bots altered.

### December 22 · 11:47 Central repeat capture (partial)

[Second isolated manual collection](https://github.com/sjar1/swing-trading-radar/actions/runs/51126942879) completed successfully, zero orders; same preselected 26 stocks, matched cutoff 11:24 Central (175 minutes/35 five-minute blocks). This is an overlapping later cumulative window, **not** independent-day evidence or an exact same-cutoff reread.

| Feed and population | Minute coverage | Native 5-minute availability | Latest 22 minutes uninterrupted |
|---|---:|---:|---:|
| IEX 500 | 51,485/87,500 (58.84%) | 16,410/17,500 | 13/500 |
| IEX 26 | 4,020/4,550 (88.35%) | 909/910 | 3/26 |
| SIP 500 | 83,368/87,500 (95.28%) | 17,495/17,500 | 283/500 |
| SIP 26 | 4,547/4,550 (99.93%) | 910/910 | 25/26 |

Again IEX DIA 67/175 minute bars and one missing required endpoint; SPY 175, QQQ 174, IWM 169 (last-window required endpoints otherwise present); SIP all 175 each. IEX gap sample six cohort (3 reported trades, 3 none) and six others (4 reported, 2 none); candidate groups still 26/472. Do not pool potentially overlapping samples. Latest IEX quotes 331/500 <=5s, 495/500 <=60s; cohort 22/26 <=5s, 26/26 <=60s; benchmarks 4/4 <=5s. Historical quote pairs at 11:20 Central: IEX 9/14 OK, 2 missing valid prior, 3 missing valid update; SIP 12/14 OK, 1 each missing. This confirms cohort coverage advantage across the two overlapping cumulative windows, but short-window continuity and quote freshness fluctuate, so no executable-price or risk-filter relaxation. Both feeds complete comparable native/minute blocks without conflicts. Temporary footprint 24,501,445 raw bytes and 3,812,502 estimated gzip, no raw upload. New exact-window reread branch code not yet deployed; live raw comparison remains unverified.

Fetched all Bot 2 modules/tests at the validation commit, added mocked end-to-end capture integration exercising benchmark and fixed-window diagnostics on both feeds (zero orders), ran full Bot 2 test discovery: **235/235 passed**. First capture's 15 pinned workflow tests also passed. No new session close yet; 24 expanded, bridge and legacy evidence remains separate as documented below.

### December 22 · 11:40 Central data-only capture and offline recovery engineering (partial)

**New matched evidence, not a closed session.** [Manual isolated data-only run](https://github.com/sjar1/swing-trading-radar/actions/runs/51125526314) completed successfully at 11:40 Central; 15 pinned tests passed, both feeds OK, zero orders. Workflow listing had only three earlier pre-open/early runs; the expected morning scheduled capture was not visible, so manually requested this exact existing workflow on main, without edits. Same-day frozen artifact verified; selected cohort exactly matches the prior-only rank from [December 22 pre-open](https://github.com/sjar1/swing-trading-radar/actions/runs/51040580653), 25/26 members overlap with Dec 21's cohort. Dec 22 closed cohort coverage still awaits next frozen archive. The prior 1,663/1,664 result is Dec 21 only.

Matched cutoff 11:14 Central, 165 minutes / 33 five-minute blocks per stock, excludes benchmarks in denominators:

| Feed and cohort | Valid minutes / expected | Valid native five-min blocks / expected | Continuous recent 22 minutes |
|---|---:|---:|---:|
| IEX 500 | 48,872 / 82,500 (59.24%) | 15,506 / 16,500 (93.98%) | 12/500 |
| IEX prior 26 | 3,820 / 4,290 (89.04%) | 857 / 858 (99.88%) | 3/26 |
| Delayed SIP 500 | 78,641 / 82,500 (95.32%) | 16,495 / 16,500 (99.97%) | 281/500 |
| Delayed SIP prior 26 | 4,287 / 4,290 (99.93%) | 858 / 858 (100%) | 25/26 |

IEX 12,305 native-only, 3,201 agreement, 994 missing both; cohort 317 native-only, 540 agreement, 1 missing both. SIP 2,810 native-only, 13,685 agreement, 5 missing both; cohort 3 native-only, 855 agreement. No discrepancies in complete-minute/native comparable blocks in either feed. **Native availability is not minute-price recovery.** IEX missing minute sample (one per distinct stock, selected deterministically among native-valid blocks): 26 cohort and 472 other candidate symbols; 6 per group queried, 3/6 and 5/6 had reported same-feed trades, 3/6 and 1/6 had no reported trades, respectively; no truncation/provider failures in this 12-query sample. Trade conditions can make reported trades ineligible for bars; do not impute, extrapolate sample to all gaps or conclude retrieval fault. [Alpaca bar eligibility and aggregation](https://docs.alpaca.markets/us/docs/market-data-faq). Native bars may cover a five-minute period with missing individual minute trades. Need endpoint-specific sample and same-window reread.

Benchmark minute counts SPY 165/165, QQQ 165/165, IWM 159/165, DIA 63/165 in IEX; each 165/165 delayed SIP. DIA lacked one required 15-minute comparison endpoint at cutoff. At 11:39 Central all 500 positive uncrossed size-valid IEX quote observations; 295/500 (59%) within 5 seconds, 481/500 within 60s; prior cohort 24/26 (92.3%) and 26/26; four benchmarks <=2s. Historical paired quotes 12/14 OK on each feed at 11:10, one missing prior and one missing update each; same candidate/time selection, not necessarily same individual failures. Raw temporary 23,166,329 bytes / estimated compressed 3,616,549 bytes for two feeds + snapshot; no persistent raw archive or extrapolation to full session.

**Repeatability and benchmark isolation.** [Offline snapshot audit](bot2_snapshot_audit.py) verifies fixed identity, matching cutoff, endpoint denominators, overlapping blocks and missing feeds. [10:03](https://github.com/sjar1/swing-trading-radar/actions/runs/51104056533), [10:29](https://github.com/sjar1/swing-trading-radar/actions/runs/51110180791), [11:02](https://github.com/sjar1/swing-trading-radar/actions/runs/51117687972), [11:30](https://github.com/sjar1/swing-trading-radar/actions/runs/51123935072) expanded and [9:59](https://github.com/sjar1/swing-trading-radar/actions/runs/51103120809): 14/14, 14/14, 20/20, 26/26 repeated aggregate block summaries identical in successive comparisons with same 24-stock watch; no deleted blocks, count cumulative session once. Not raw per-symbol equality. Five distinct matched cutoffs: IEX four-proxy coverage 0/5, missing DIA in 5/5 (8 missing endpoints), SPY/QQQ/IWM complete in all five, SIP four-proxy 5/5. Predefined SPY/QQQ/IWM subset is a **coverage-only sensitivity**, not permission to remove DIA or relax market filter; test price/regime decisions and costs on later matched data before any rule proposal.

Latest expanded report through 11:30: 351/768 (45.70%) minute-supported volume inputs, 312 missing current, 105 missing prior; native adds 308 including 69 above 125%, zero volume conflicts, 659/768 (85.81%) confirmed, 4 missing native with prior available. No price/exit recovery inferred. At matched 11:09 IEX 11/500 continuous 22-minute prices, SIP 276/500; no IEX DIA endpoints; SIP complete. Latest expanded all 24 variants report zero completed/unknown, zero net and increment vs reference at 0/1/2/3/5 extra cents per share (2 primary); best stock/day undefined. [December 21 closed](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167) independently zero across same grid. Dec 22 still partial. Bridge through 11:11 Central separately had native original/quality signals 1/2 IEX and 2/3 SIP, all rejected at entry screen; all bridge models zero completed/unknown and all cost nets zero. No promotion or profitability inference.

Separate [legacy quote-screen report](https://github.com/sjar1/swing-trading-radar/actions/runs/51123935277): Dec 17/18/21 closed SIP, Dec 22 IEX through 11:30 and delayed SIP through 11:10 partial. No portfolio rows, four recovery books zero closed/unknown, zero net/stress/shares. Today's partial IEX 31/54 current, 0 shared usable, SIP 49/54 current, 25 shared usable. Two absent tickers (DV/RAMP), no recorded recoveries at this check. Today's IEX one rejected RIOT missing-market trial stopped hypothetically (-$3.22 net, 23 shares, -$3.68 +2c). SIP six trials, three qualified: one ask outside limit, one missing quote update (unresolved trial), one HIMS hypothetical stop (-$3.75 base, -$4.00/+1c, -$4.25/+2c, -$4.50/+3c, -$5.00/+5c). Three filtered/unscored. These trial outcomes are not portfolio trades, not part of expanded or bridge nets. No meaningful symbol/day concentration with empty portfolio books.

**Engineering, validation branch only:** [capture code](bot2_data_capture.py) adds bounded benchmark missing/invalid endpoint sampling (up to one GET per benchmark), strict exact GET-only path allowlist, and fixed-window same-feed reread of prior cohort + four benchmarks (minute and native), separately counts identical valid, both absent, recovered, lost, revised and invalid rows, reports provider error as unavailable. No raw storage, no rule change; pinned workflow remains unchanged so these new diagnostics have only offline regression evidence, not production observations. Added [snapshot audit regressions](test_bot2_snapshot_audit.py) and expanded [capture regressions](test_bot2_data_capture.py). 79 targeted local regressions passed; 15 tests passed in the isolated actual capture. Next: confirm no-schedule cause and another matched capture, independent close/later archive, repeat same-window diagnostic on authorized runner when revision approved; never change workflow without authorization. No orders, credentials, existing workflow changes, paid data, private storage, other bots or strategy deployment.

### December 22 · 10:16 Central partial review

[Latest expanded snapshot](https://github.com/sjar1/swing-trading-radar/actions/runs/51104056533) through 10:03 Central and [earlier snapshot](https://github.com/sjar1/swing-trading-radar/actions/runs/51103120809) overlap. Count once. [Offline volume check](bot2_volume_reconcile.py) and [tests](test_bot2_volume_reconcile.py) reconcile the 24-stock watchlist across 14 blocks. Minute inputs supported 202/336 (60.1%). Missing current 110, prior 24. Native IEX added 108, including 21 passing 125%, with zero disagreements among 202 comparable volumes. Native coverage reached 310/336 (92.3%). Two native blocks absent. This does not restore minute prices, exits or market context. Nine targeted tests passed including the expanded close suite.

At matched 9:44 Central, 20/500 IEX and 324/500 delayed SIP had 22 continuous minutes, versus 25 and 338 five minutes earlier. DIA lacked both IEX endpoints. SIP benchmarks complete. At 10:05:52 Central, 504/504 positive uncrossed quotes including benchmarks, 273 within five seconds, 493 within 60 seconds using the expanded collector's batch-end clock. [Dedicated 8:44 capture](https://github.com/sjar1/swing-trading-radar/actions/runs/51085963489) had 25/26 within five seconds on the prior-only cohort, 358/500 overall by receipt time. No newer dedicated artifact visible. Cohort continuity, trade-gap causes and archive size remain pending.

All 24 expanded variants had zero trades, zero unresolved and $0 net and incremental at 0/1/2/3/5 extra cents per share, including primary 2¢. Best stock/day undefined. [December 21 closed](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167) independently reconciled to the same flat results. Separate partial bridge through 9:43 Central had two quality native signals per feed, all rejected by entry screen, no completed or unresolved trades and zero across costs. No new legacy replay included. No profitability or multi-session reliability conclusion.

### December 22 · Early-open data reliability and repeatability

Data priority, no strategy or order changes. [Updated authorized data-only workflow](https://github.com/sjar1/swing-trading-radar/actions/workflows/bot2-data-quality.yml) · [cohort study](bot2_data_cohort.py) · [source-capture code](bot2_data_capture.py). New prior-only diagnostic cohort ranks the 500 frozen stocks by observed IEX native five-minute history in eligible entry blocks, requires 12 observed prior opening blocks, selects 26 by coverage (alphabetical ties; four potential stream slots reserved for benchmarks). This is **only a data-collection comparison**, not trading eligibility or a new strategy.

[Dec 21 pre-open archive](https://github.com/sjar1/swing-trading-radar/actions/runs/50815623221) used for selection; [Dec 22 frozen archive](https://github.com/sjar1/swing-trading-radar/actions/runs/51040580653) contained the later native IEX observations of Dec 21. No later volume used for membership. Observed 64 entry blocks per stock:

| Group | Matching symbols | Native blocks present / matched | Missing matched | Unknown absent-symbol blocks | Fully covered symbols |
|---|---:|---:|---:|---:|---:|
| Prior quality cohort |26/26|1,663/1,664 (99.94%)|1|0|25|
| All frozen names |497/500|29,905/31,808 (94.02%)|1,903|192|200|
| First 26 names in frozen source order |25/26|1,560/1,600 (97.50%)|40|64|17|

This is one subsequent full-session native-bar availability test, not proof of continuous minute bars, executable quotes, or profitable signals. Both snapshots shared 497 stocks and 13 earlier days; all 503,958 overlapping five-minute volume slots were identical, including 476,782 positive and 27,176 missing/nonpositive slots. This is encouraging repeatability of retrieved history, not a live feed validation. Freeze the same rule from the Dec 22 pre-open history; prospective observations kept separate.

Live data-only pull now measures quote ages at each batch's response receipt, checks positive uncrossed bid/ask and sizes, and distinguishes invalid/missing, stale, future and request errors. During today's early market before delayed matched bars could be captured:

| Verified live IEX snapshot (Central) | 500-stock valid responses | 500 within 2s | 500 within 5s | 26-name cohort within 5s | Benchmarks within 2s |
|---|---:|---:|---:|---:|---:|
| [8:42:22](https://github.com/sjar1/swing-trading-radar/actions/runs/51085398427) |500|254|359 (71.8%)|24 (92.3%)|4/4|
| [8:44:29](https://github.com/sjar1/swing-trading-radar/actions/runs/51085963489) |500|248|358 (71.6%)|25 (96.2%)|4/4|

Both workflow artifacts contain only aggregate quality summaries and zero submitted orders. Second snapshot temporary raw latest quote file 112,403 bytes, estimated gzip 12,839 bytes; not a full-session archive estimate. Timestamp age is not actual order fill quality, a unchanged quote can still represent a valid market, IEX is one venue, and two early-open snapshots are not independent sessions. Matched closed-window IEX/SIP capture is not yet available. No actual trades or P&L inferred.

Bounded missing-minute diagnostic now scheduled: choose at most six distinct prior quality symbols and six other symbols where a native five-minute IEX bar exists but a minute is absent. Same-feed GET historical trades for exactly that minute; no reported trades vs reported trades vs truncated/provider failure. End inclusive API rows at next minute excluded. Reported trades do not prove bar eligibility due trade conditions. No imputation or revised trading rules. [Alpaca trade conditions and bar aggregation](https://docs.alpaca.markets/us/docs/market-data-faq) · [historical trades pagination](https://docs.alpaca.markets/us/reference/stocktrades-1) · [free data limits](https://docs.alpaca.markets/us/docs/about-market-data-api). Raw stays in temporary runner files; estimate compressed footprint before any storage plan. Existing private backup repo verified private via metadata only; cross-repo GITHUB_TOKEN is not sufficient ([GitHub scope](https://docs.github.com/en/actions/concepts/security/compromised-runners)). No credential or backup-repository change. Pending separate storage decision. Continue 9:27, 12:27 and 3:35 Central data quality checks. 148 available local tests passed; 15 data-boundary/cohort tests ran in the second successful GitHub job. Only authorized new data-only workflow updated on main; original collectors and Bot 1 unchanged.

### December 22 · Priority: reliable no-additional-cost market data

**User-authorized separate data-only collector, not execution.** [Workflow](https://github.com/sjar1/swing-trading-radar/actions/workflows/bot2-data-quality.yml) · [first successful run](https://github.com/sjar1/swing-trading-radar/actions/runs/51076915449) · [pinned capture](bot2_data_capture.py) · [tests](test_bot2_data_capture.py). Added only the new workflow on main (commit 044bc2dd8e08769fed9d17bf64270115c3be2c9b) and validation branch; no existing workflow changed. It uses existing Bot 2 market-data credential names, read-only permissions, a GET-only stock bars/quotes guard, same-day frozen universe and separate IEX and 20-minute-delayed SIP inputs at identical completed cutoff. It runs on weekdays around 9:27 a.m., 12:27 p.m. and 3:35 p.m. Central (GitHub schedules may lag); daylight-saving gates, no new subscription or account credentials. First pre-open run passed six data-only tests, restored the actual Dec 22 snapshot and returned waiting_for_matched_feed, zero orders. Actual intraday/closed feed capture remains to be verified. The repo is public: raw bars and sampled quote pairs are temporary runner files only, removed on exit; 14-day artifact contains aggregate diagnostics only. Persistent raw archives require a verified private storage destination and authorized access, or offline replay in the same runner. No order or strategy rule changed.

Recovered original [Dec 21 frozen 500-stock universe](https://github.com/sjar1/swing-trading-radar/actions/runs/50815623221) and [Dec 22 frozen snapshot](https://github.com/sjar1/swing-trading-radar/actions/runs/51040580653). Audited the actual 14-session five-minute histories before seeing today's outcomes.

| Prior coverage | Dec 21 | Dec 22 |
|---|---:|---:|
| Opening 14/14 |329/500|335/500|
| Opening at least 13/14 |411/500|410/500|
| Opening at least 12/14 |460/500|459/500|
| Entry blocks 14/14 |19,582/32,000|19,393/32,000|
| Entry blocks at least 13/14 |25,827/32,000|25,716/32,000|
| Entry blocks at least 12/14 |28,691/32,000|28,617/32,000|

Dec 21 actual 50-name opening watchlist: prior support 2,694/3,200 at 14/14, 3,040 at 13/14, 3,129 at 12/14. 12/14 permits 435 additional historical comparisons, not guaranteed current-volume availability or profitable signals. Dec 21 minute-based current/prior usable 1,227/3,200; native same-feed probe added 1,456 usable blocks with 283 over 125%, and no disagreement in 1,227 comparable volume blocks. Combined 2,683/3,200 (83.84%) native-volume candidates under unchanged strict history, not qualifying price/quote/exit coverage. No missing bars imputed; an absent IEX bar may reflect no eligible prints instead of a failed retrieval. Separate venue and trade conditions matter.

| Matched Dec 21 time (Central) | IEX continuous 22 min | SIP continuous 22 min | IEX proxy complete | SIP proxy complete |
|---|---:|---:|---|---|
| [11:19](https://github.com/sjar1/swing-trading-radar/actions/runs/50860271654) |14/500|282/500|No|Yes|
| [12:44](https://github.com/sjar1/swing-trading-radar/actions/runs/50875898228) |8/500|271/500|No|Yes|
| [2:44](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167) |47/500|420/500|No|Yes|

During market hours the original live IEX quote snapshots had 212/504 and 309/504 quotes aged five seconds or less; 497 and 494 aged at most 60 seconds. Two short 30-second stream observations each covered all 10 sampled symbols with at least one valid uncrossed quote, not continuous decision-window evidence. Post-close quote ages are reported separately, not interpreted as intraday failure.

Source policy: [Alpaca Trading API Basic](https://docs.alpaca.markets/us/docs/about-market-data-api) free real-time IEX (single venue), 30 websocket symbols, 200 historical reads/minute; consolidated history delayed at least 15 minutes; use 20-minute matching buffer. [Alpaca stream and corrections](https://docs.alpaca.markets/us/docs/real-time-stock-pricing-data) supports quotes/trades/late updated bars, cannot manufacture missing prints. [Historical bars](https://docs.alpaca.markets/us/reference/stockbars) paginates by symbol; complete pagination and explicit feed required. [Finnhub pricing](https://finnhub.io/pricing) and [trade stream](https://finnhub.io/docs/api) offer free personal 50-symbol stream/60 calls per minute, candidate cross-check only, no verified consolidated quote or volume entitlement; no key or new spend requested. [Fintel public docs](https://api.fintel.io/docs) describe metered endpoints; existing public schema flagged intraday bars as sampled IEX, not consolidated, and internal; no API credits consumed. FINRA previously 403, and prior daily short-volume data is not a live feed. Do not combine venue volumes, use delayed prices as real-time quotes or downgrade risk controls to force trades.

139 available local regression tests passed; six data-only tests also passed remotely in the first workflow. No fresh intraday P&L or expanded-variant promotion; prioritize verifying today's data after market open, then persistence and matched forward evaluation.

### December 22 · Trade-quality calibration and matched recovery review

[Quality study](bot2_trade_quality.py) · [tests](test_bot2_trade_quality.py) · [matched matrix review](bot2_matrix_review.py) · [tests](test_bot2_matrix_review.py). Research only, no change to live collector or risk limits.

**Falsifiable test:** use only previously closed shadow fills from the same legacy strict quote-screen portfolio. Normalize realized net after +2¢ by reserved dollars of risk; for calibration alone charge unresolved outcomes as full reserved-stop losses (a conservative stress scenario, not realized P&L). Group either by recorded pattern or by pattern and exchange-clock interval (before 11, 11–13, after 13 ET). Shrink average normalized return toward zero with 10 zero-return pseudo-observations. Require 8/12/20 observations, 3 symbols, 5 sessions, score above 0 or 0.10 and positive after removing best symbol and day separately. Fit on 85 earlier sessions through May 8; compare all 12 settings on next 85 May 11–Sep 16 before evaluating the 62 later reused dates. No same-session or evaluation-period fitting; original sizes and reservations fixed. Selection also requires preserved completed count, increased net and stressed average, no increased unknowns/drawdown, positive worst exclusions and missing-stop scenario.

[Historical archive](https://github.com/sjar1/swing-trading-radar/actions/runs/50066936977), [Dec 1–16](https://github.com/sjar1/swing-trading-radar/actions/runs/50066906823), [Dec 17](https://github.com/sjar1/swing-trading-radar/actions/runs/50167024897), [Dec 18](https://github.com/sjar1/swing-trading-radar/actions/runs/50396506142). All 12 settings had zero supported groups in first fit and zero validation trades. Validation baseline 78 completions, seven unknown, +$76.43 net, +$40.49 at 2¢, +$0.52 stressed per trade; only +$0.52 remained removing MARA and +$17.56 removing June 8; stop stress +$2.58. No model qualifies. Tied first pattern/8/0 configuration is diagnostic only; refitting on full prior 170 dates still supports no groups (opening range 9 observations, positive shrunk score 0.045, but best-symbol/day robustness fails). Later 62-date baseline and diagnostic:

| Legacy | Trades | Unknown | +0c | +1c | +2c | +3c | +5c |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline |24|4|10.54|3.90|−2.74|−9.38|−22.66|
| Quality diagnostic |0|0|0.00|0.00|0.00|0.00|0.00|
| Incremental |−24|−4|−10.54|−3.90|2.74|9.38|22.66|

Diagnostic rejected 32 candidate observations. Zero unknowns reflects zero trades, not improved data. Baseline +2¢ without WULF −$36.95; without Nov 6 −$14.21. Diagnostic exclusions undefined. Incremental +2¢ without RIOT −$34.94, without Oct 23 −$4.80. Paired five-session bootstrap range −$54.55 to +$65.35. Both recent dates zero trades. Reject as strategy; insufficient evidence, lost all frequency. Do not retune on reused evaluation dates.

**Engineering:** new matched-matrix reviewer compares the same variant across original, repaired reference and each of four experimental matrices for one feed, same frozen snapshot digest and identical closed cutoff; requires an explicit expected-session list, refuses mixed feeds, inconsistent snapshots and conflicting reports, excludes partial reports, and reports missing pairs as null rather than zero performance. Each of 24 variants in each available pair includes the five cost scenarios, net/stressed per trade, stressed winners, filled and unknown counts, incremental net, best-symbol/day exclusions for each ledger and the paired increment. Coverage reconciles actual inspected volume blocks; missing exits stay missing rather than assuming P&L. Recovery capture now records frozen snapshot digest, window and prior dates in each report, explicit expected volume checks, and normal/short-session coverage denominators. Conflicting same-feed minute re-fetches are quarantined in the repaired dataset (original reference preserved); complete native/minute OHLC inconsistencies are rejected in addition to volume conflicts. On [Dec 21 original IEX report](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167), only 1,227 of 3,200 watchlist volume observations (38.34%) were usable; 1,973 missing current/prior. No recovery matrices paired (missing inputs), not zero-dollar experimental results. 24 original variants still zero trades at every cost. Use `python bot2_matrix_review.py --feed iex --expected 2026-12-21 --reports REPORT.json` for an envelope containing recovery reports. Older original-only report can be audited as its own reference envelope. Future prospective comparisons must have full matching provenance and complete compatible inputs; do not pool bridge or legacy archives.

133 available local Bot 2 unit tests passed, including 15 new quality, matching and shortened-session tests. Compilation passed. No remote CI or fresh raw-data replay claimed. No orders, workflows, authorization, credentials or Bot 1 changed.

### December 22 · Engineering: same-feed recovery and frozen legacy cooldown experiment

**Scope: read-only branch development; no orders, workflow changes, credentials, or promotion.** [Dec 21 closed report](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167): all 24 expanded variants individually reconciled at $0 for each of +0/+1/+2/+3/+5 cents/share round trip; zero trades, zero unresolved exits, zero incremental net, and undefined best-symbol/day dependence. This is a coverage failure, not a positive backtest. Missing current volume 1,467, missing prior volume 506, missing market 195, bar coverage 179, and low volume 679. Native five-minute diagnostic identified 1,456 otherwise unusable volume blocks including 283 meeting 125% RVOL. Delayed SIP is a research feed, not real-time execution evidence. Separate partial bridge: four completed, one unknown, $4.17/$3.36/$2.55/$1.74/$0.12; without PL −$3.47 stressed; without sole day $0. No pooling.

**Engineering:** [recovery matrix](bot2_recovery_matrix.py) lets us archive exact frozen universe/prior-volume history, same-feed native five-minute and actual minute bars, and only requested quote pairs for deterministic offline replay. Original and bounded repaired reference plus four experimental matrices of 24 variants each: native 14/14 prior observations at 125%, 12/14 at 125%, 12/14 at 110%, and 12/14 at 125% with rising pressure. Watchlists are independently frozen on opening data (so coverage/cohort and threshold effects must not be conflated); no missing minutes fabricated, complete minute/native discrepancies rejected for volume, existing consistent observations retained on retry (conflicts counted), exact same-feed 15-minute breakout horizon, minute confirmation, actual minute outcome and quotes required. Missing/invalid inputs are explicit rather than losses/wins. Existing risk and order controls unchanged. [Expanded audit](bot2_expanded_close.py) reconciles separate feed/policy ledgers, rejects conflicting duplicate sessions, and reports paired incremental best-symbol/day exclusion at the main +2c stress. Synthetic tests pass; not a new live data result. Current available reports do not contain full raw bar/quote inputs or a usable data credential in this runner. Existing scheduled collector is not modified; a read-only capture from a credentialed environment is still needed. Capture after delayed close with explicit INTRADAY_PAPER_ORDERS=0 and existing frozen snapshot: `python bot2_recovery_matrix.py capture SNAPSHOT REPORT --bundle BUNDLE`; offline: `python bot2_recovery_matrix.py replay BUNDLE REPORT`. Require later frozen sessions and improved coverage, no increased unknowns, positive incremental stressed results with best symbol/day excluded before considering any promotion.

**Separate legacy risk experiment:** [cooldown](bot2_loss_cooldown.py) tests halving or skipping already-qualified trades after that symbol incurred a stressed loss or unresolved outcome in one or three previous archived sessions. No same-day lookahead; unknowns treated adversely for future selection, not assigned P&L. Proportional archived net scaling is an approximation, not a new fill model. [Historical archive](https://github.com/sjar1/swing-trading-radar/actions/runs/50066936977), [Dec 1–16 archive](https://github.com/sjar1/swing-trading-radar/actions/runs/50066906823), [Dec 17](https://github.com/sjar1/swing-trading-radar/actions/runs/50167024897), [Dec 18](https://github.com/sjar1/swing-trading-radar/actions/runs/50396506142). 170 earlier sessions for selection, then 62 later (Sep 17–Dec 16) and two recent untouched sessions. All earlier candidates failed eligibility (positive stressed, improvement in net and stressed, maintained trade count and positive exclusions); three-session skip was chosen by earlier stressed ranking solely as a diagnostic, not promoted.

| Legacy earlier policy | Trades | Unknown | +0c | +1c | +2c | +3c | +5c |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline |185|9|−97.56|−141.95|−186.34|−230.73|−319.51|
| 1 session half |185|9|−90.83|−133.02|−175.21|−217.40|−301.78|
| 3 sessions half |185|9|−62.22|−100.78|−139.34|−177.90|−255.02|
| 1 session skip |170|9|−94.76|−135.56|−176.36|−217.16|−298.76|
| 3 sessions skip |147|8|−45.35|−80.52|−115.69|−150.86|−221.20|

| Legacy later policy | Trades | Unknown | +0c | +1c | +2c | +3c | +5c |
|---|---:|---:|---:|---:|---:|---:|---:|
| Baseline |24|4|10.54|3.90|−2.74|−9.38|−22.66|
| Frozen 3-session skip |19|4|25.80|20.56|15.32|10.08|−0.40|
| Difference |−5|0|15.26|16.66|18.06|19.46|22.26|

At +2c baseline without WULF −$36.95 and best day (Nov 6) −$14.21; cooldown without WULF −$18.89 and without Nov 6 +$3.85. Incremental advantage without RIOT $0.00 and without Oct 28 +$11.10. Earlier three-session skip still −$149.90 without MARA and −$138.62 without June 8; both recent dates zero completed for both. Reject as promotion (earlier losses, lost frequency, symbol concentration); retain as diagnostic. Net and stress per completed later trade rose from $0.44/−$0.11 to $1.36/$0.81, insufficient evidence for a rule.

Regression: 118 local Bot 2 unit tests from available downloaded test modules passed (including new recovery, audit, cooldown checks); Python compilation passed. No claim of full remote CI or fresh raw-data backtest.

### December 22 · [December 21 expanded close](https://github.com/sjar1/swing-trading-radar/actions/runs/50897985167)

[Audit](bot2_expanded_close.py) verifies the newly available closed zero-order report without mixing it into legacy quote-screen replays. The engine screened 500 stocks and produced zero expanded events. All 24 expanded variants therefore completed zero trades, had zero missing outcomes and returned $0.00 at 0¢, 1¢, 2¢, 3¢ and 5¢ additional round-trip cost per share. Incremental results versus the expanded reference were $0.00. Best-symbol and best-day exclusions are undefined because no expanded trade existed. Keep the closed-session audit. Do not infer profitability.

Coverage explains why this session is weak evidence. The IEX snapshot had 47 of 500 stocks with 22 continuous recent minutes versus 420 of 500 on delayed SIP. IEX proxy coverage was incomplete. The expanded skip diagnostics recorded missing current volume 1,467, low volume 679, missing prior volume 506, missing market context 195, bar coverage 179 and price 174. These are observation-block counts and may overlap.

The separate five-minute bridge remained partial through 2:40 p.m. Central and is not part of the 24-variant comparison. Its quality SIP portfolio completed four simulations with one unknown, $4.17 net after modeled costs and $2.55 at the main +2¢ stress. The full 0¢/1¢/2¢/3¢/5¢ grid was $4.17/$3.36/$2.55/$1.74/$0.12. Removing PL before simple contribution accounting leaves −$3.47 stressed, while removing the only day leaves $0.00. Treat this as incomplete bridge telemetry, not an expanded-strategy profit result. Test the 24 variants again on later closed sessions with materially better IEX continuity.

### December 21 · [Shared portfolio](bot2_blend.py) · [Tests](test_bot2_blend.py)

Freeze the 13-stock prior quote cohort from 170 sessions through September 16. Reapply the existing quote and risk checks to one combined ledger. Preserve reference signals. For overlapping additions prioritize partial recovery with the previously studied stall exit over momentum. The breadth variant uses recovery below 60% advancing peers and momentum otherwise. First attempt allows one qualifying attempt per stock per day, including unfilled attempts. All six arms lost money at +2¢ on the earlier dates. These comparisons reuse 62 later sessions through December 16. Each has one unresolved bar.

| Arm | Trades | Net | +2¢ | +2¢ per trade |
|---|---:|---:|---:|---:|
| Reference | 3 | $8.35 | $6.57 | $2.19 |
| Partial recovery plus reference | 10 | $23.97 | $18.19 | $1.82 |
| Momentum plus reference | 21 | $11.78 | $0.02 | <$0.01 |
| Combined | 21 | $13.52 | $1.76 | $0.08 |
| First attempt | 20 | $21.02 | $9.86 | $0.49 |
| Breadth | 19 | $10.10 | −$0.62 | −$0.03 |

Reject the combined rule. Incremental +$5.17 net but −$4.81 stressed versus reference. Removing WULF or November 6 before allocation left −$32.45 or −$9.71 stressed totals, and −$30.11 or −$16.28 incremental. Scoring the missing bar at stop leaves −$4.96 stressed. Only two of four single-stock exclusions were positive. WULF and RIOT accounted for 19 of 21 completions. The first-attempt gain over combined disappears without October 26, when it skipped a single RIOT loss. Do not blacklist stocks from these outcomes. December 17–18 yielded no completions. Test exposure caps on fresh dates before any promotion.

### December 21 · [Reversal study](bot2_reversal.py) and [independent minute-bar detector](bot2_reversal_bars.py)

[Heston, Korajczyk and Sadka](https://arxiv.org/abs/1005.3535) link short-term reversal to liquidity imbalances and bid-ask bounce. Our proxy asks whether extra qualified setups after a deep intraday decline increase both completions and net per trade under the same execution checks. Undo the trailing 15-minute stock return from the current move since open. Require the earlier move to be at least one mean absolute same-clock move below open, measured over 14 prior observations at the decision clock, then a positive 15-minute recovery. Keep the existing reference and allow extra eligible symbols beyond its 13 names.

Compare partial recovery below open, reclaimed open or either with five exit rules. On 170 sessions through September 16, four of 15 settings improved activity, net totals and per-trade results, including stress, yet none passed all risk tests. Zero earlier extras reclaimed the open. The original sort picked either recovery and the tied partial-only setting is shown separately. Both use the minute-10 stressed mark to schedule a minute-20 exit if nonpositive, preserving earlier stops and targets. Results on 62 reused later dates, not independent forward evidence.

| Arm | Trades / active dates | Unknown | Net | Net/trade | +2¢ total | +2¢/trade | +5¢ total |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reference | 3 / 3 | 1 | $8.35 | $2.78 | $6.57 | $2.19 | $3.90 |
| Either | 11 / 9 | 1 | $16.47 | $1.50 | $10.09 | $0.92 | $0.52 |
| Partial only | 10 / 9 | 1 | $23.97 | $2.40 | $18.19 | $1.82 | $9.52 |

Reject promotion. Primary incremental +$8.12 net and +$3.52 stressed. Paired five-date block resampling gave −$25.82 to +$36.99 for the central 95% of stressed changes. Rerunning before allocation without WULF or November 6 separately left stressed changes of −$14.22 or −$7.95. Assigning the unknown a stop leaves $3.37 stressed total. Partial-only incremental +$15.62 net and +$11.62 stressed, falling to −$6.12 or +$0.15 stressed increment after the same exclusions. One RIOT trade explains the difference between tied settings. December 17–18 yielded zero completions.

The separate raw-bar detector requires continuous bars, prior volume, a partial recovery, a shift from nonpositive to positive volume-weighted close location and a close above the prior high. This measures a price-volume proxy. Synthetic tests only. Validate on new aligned minute bars and quotes before considering changes. No workflow or trading changes.

### December 21 · [Joint profit and frequency test](bot2_joint.py) · [Tests](test_bot2_joint.py)

Keep the same quote screen and position limits. Compare the reference with extra leaders across 90 settings. Require stressed target profit of $0, $5 or $7.50 minimum and stressed reward/risk of at least 1, 1.25 or 1.5. Apply to all candidates or additions only. Keep original exits, schedule a 10- or 20-minute exit, or check stressed mark at minute 10 and schedule minute 20 if positive or nonpositive. Earlier stops and targets take precedence. An initial prototype used same-open decisions and fills. Discarded and replaced before reporting.

On 170 sessions through September 16, 20 settings increased completions, active dates and average net per trade both before and after added costs. Only three also improved net totals at both costs. Each increased stressed close-to-close drawdown to $93.96–$100.77 versus $62.72. Zero qualified at all four earlier-data-only selection checkpoints. The 13-stock cohort remained frozen. No settings promoted.

The diagnostic below ranked improved settings by worst stressed result across ordinary stress, removing best day or stock separately and marking unresolved outcomes to stop. It required 1.25 reward/risk and $5 potential stressed profit on additions with a fixed 10-minute exit. Same 62 reused later dates, September 17–December 16. This is a failed candidate shown for comparison.

| Arm | Trades / active dates | Unknown | Net | Net per trade | +2¢ total | +2¢ per trade |
|---|---:|---:|---:|---:|---:|---:|
| Reference | 3 / 3 | 1 | $8.35 | $2.78 | $6.57 | $2.19 |
| Extra leaders | 21 / 18 | 1 | $11.78 | $0.56 | $0.02 | <$0.01 |
| Diagnostic | 4 / 4 | 1 | $2.63 | $0.66 | $0.33 | $0.08 |

Incremental −$5.72 after modeled costs and −$6.24 at an extra 2¢ per share round trip, driven by one worse date and zero improved dates. Without WULF or November 12 separately the diagnostic lost $8.58 stressed. Charging the unresolved bar as a stop leaves −$6.39. December 17–18 produced zero completions. Keep the joint checks. Reject the extra-entry rule. Next measure executable follow-through on independent dates before fitting additional thresholds.

### December 21 · [Matched frequency replay](bot2_frequency.py) and [stream coverage](bot2_stream_review.py)

Apply the expanded scanner's prior bid/ask, one-cent spread and cost-to-stop checks to every arm, keeping archived sizes and portfolio limits. This isolates the quote gate and does not reproduce the entire expanded scanner. Freeze the previously defined 13 stocks from 170 sessions through September 16. Reference keeps baseline plus qualified patterns when IWM trails or ties SPY. Allow extra patterns when the stock beats IWM, QQQ, DIA and SPY over the preceding 15 minutes. Separately allow leaders outside the cohort under the original market rule. The outside-cohort arm added no later completions and two more unknowns.

| 62 reused later sessions | Completed | Unknown | Net | +1¢ | +2¢ | +3¢ | +5¢ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Reference | 3 | 1 | $8.35 | $7.46 | $6.57 | $5.68 | $3.90 |
| Extra leaders | 21 | 1 | $11.78 | $5.90 | $0.02 | −$5.86 | −$17.62 |

Reject. The 18 extra completions added $3.43 net and lost $6.55 incrementally at +2¢. The extra 499 shares erase the gain at about 0.69¢ per share. Stressed increment without WULF or November 6 separately was −$31.85 or −$18.02. Charging the missing bar as a stop leaves −$6.70 stressed total for the expanded arm. Earlier stressed increment −$122.33. December 17–18 had zero completions. The 62 later dates include seven improved, nine worse and 46 unchanged. Paired circular resampling of five consecutive archived dates, 10,000 draws, seed 21, gives a central 95% range of −$57.83 to +$42.26 for incremental stressed net. Reused dates, calendar gaps and concentration limit inference.

[Latest checked snapshot](https://github.com/sjar1/swing-trading-radar/actions/runs/50875898228) and three earlier samples covered 24 distinct stocks with at least one uncrossed positive quote during each stock's 30-second sample. Separate 504-symbol snapshots had 212, 279, 288 and 309 quotes aged at most five seconds. Neither measure verifies fills. [Branch diagnostics](bot2_live.py) now count complete two-second receipt windows after subscription, splitting first valid, later valid, invalid only and absent. These windows are independent of decision times. All four legacy reports lack those data. No workflow changes.

### December 21 · [1:02 p.m. Central scan](https://github.com/sjar1/swing-trading-radar/actions/runs/50875898228)

Four overlapping reports checked, latest only counted. Matched through 12:42 Central. Quality watchlists produced 10 IEX and 7 SIP setups, five unresolved on each feed, zero completed on either. ADX passed 1 of 1 measurable IEX and 4 of 6 measurable SIP. Compression passed none with the same coverage. No sector observations. Reason codes and first-valid comparison are absent in this older collector version. No P&L inference.

The historical diagnostic below traded five symbols on six of 62 dates, three positive after stress. Stressed daily close drawdown was $8.90 versus $42.74 for the more active control. Missing outcomes excluded. Lower activity limits direct risk comparison.

### December 21 · [Market leadership, entry timing and exits](bot2_rotation.py)

[Lo and MacKinlay](https://www.nber.org/papers/w2977) discuss lead-lag relationships across stocks. Our own proxy compares trailing 15-minute IWM and SPY returns at the initial signal. It does not replicate their study. Retain baseline entries and vary added patterns across immediate, retest only, IWM ahead, IWM tied or behind, and both conditional choices with a retest when the immediate condition fails. Require an archived qualified origin before a retest. Cross with original, 10- or 20-minute exits and prior quote screen on/off. Reapply portfolio constraints each time.

All 36 had 30+ earlier completions. Two earned positive net after modeled costs and zero survived an extra 2¢ per share round trip. Rank on 170 sessions through September 16 by minimum stressed total across plain, best day removed, best symbol removed and unresolved marked to stop. The least negative setting used the 13-stock coverage list, IWM tied or behind for extra entries, and original exits. [Monthly re-ranking](bot2_monthly_review.py) retained this choice at four boundaries but qualified it at none. These are overlapping diagnostics. No trading promotion.

| Sample | Completed | Missing quote / bar | Net | +1¢ | +2¢ | +3¢ | +5¢ |
|---|---:|---:|---:|---:|---:|---:|---:|
| Earlier selection | 72 | 2 / 0 | $14.35 | −$1.71 | −$17.77 | −$33.83 | −$65.95 |
| Later control | 40 | 16 / 2 | −$9.16 | −$18.52 | −$27.88 | −$37.24 | −$55.96 |
| Later diagnostic | 7 | 2 / 1 | $6.45 | $4.87 | $3.29 | $1.71 | −$1.45 |

On 62 reused dates September 17–December 16, incremental +$15.61 net and +$31.17 stressed. Removing RIOT or November 5 separately leaves −$4.69 or +$21.03 incremental stressed. Removing WULF or November 12 separately leaves −$2.62 or −$5.62 on the diagnostic itself. Assigning unresolved attempts the modeled stop and stressed costs leaves −$8.19. December 17–18 gave no completions.

[Calendar check](bot2_calendar_review.py) against [NYSE](https://www.nyse.com/trade/hours-calendars) found 220 of 228 regular-length sessions January–November. Missing March 30–31, April 30, June 30, July 30–31, August 31 and September 30. Short November 27 handled separately and absent. [Excluding final two regular dates per completed month](bot2_calendar_sensitivity.py) left 57 later dates, the same seven completions and +$3.29 stressed. This cannot establish the missing returns. Rebuild 228 chronologically in isolation before comparing a 177/63 split with December through the 16th included. Only the simulated calendar rebuild has run.

[Session checks](bot2_session_audit.py) keep one latest report per session. The experimental [quote comparison](bot2_bridge.py) tests the first valid update after an invalid first quote inside the same two seconds. It never replaces a valid unfavorable quote. The alternate uses the original bar execution assumptions and cannot verify a fill. No retrospective recovery is possible from aggregates alone.

### December 21 · [Prior quote availability](bot2_quote_cohort.py)

Hypothesis: stocks with reliable prior updates reduce unresolved outcomes while retaining stressed profitability. Freeze 13 symbols with at least five unique qualifying decision times and 80% valid post-decision quotes across 170 earlier SIP sessions through September 16. Use baseline plus five patterns and unchanged portfolio constraints on 62 reused sessions September 17–December 16.

| Portfolio | Completed | Unknown | No fill | Net | Extra 2¢ per share |
|---|---:|---:|---:|---:|---:|
| Control | 40 | 18 | 18 | −$9.16 | −$27.88 |
| Prior coverage | 34 | 11 | 10 | $3.28 | −$12.82 |

Incremental +$12.44 and +$15.06 stressed. Removing UPST or November 9 separately leaves stressed increments of −$0.60 or +$7.62. Screened stressed totals excluding WULF or November 6 separately are −$44.03 or −$24.29. December 17–18 had no completions. Reject as an entry rule. Dropping opportunities cannot recover missing quotes.

[Snapshot](https://github.com/sjar1/swing-trading-radar/actions/runs/50869945189) through 12:30 Central with matched data through 12:10. No confirmed exits. New research code separates unresolved admitted attempts from candidates, and reports pending, missing bar and missing quote update reasons when available. Existing snapshots remain unspecified. No workflow changes in this batch.

### December 21 · [Prior-only ranking](bot2_subset_review.py)

Retain baseline and replay all 64 subsets of the six recorded trial labels. Duplicate signals retain their archived labels. Freeze ranking on 170 closed SIP sessions through September 16. Require 30 completions and score by the lowest of stressed net, stressed net excluding the best ticker or day separately, and stressed net charging every unresolved attempt its stop plus costs. The last scenario is hypothetical and gaps could be worse. Two subsets lacked enough trades. All 62 remaining subsets lost money even before extra stress. No promotion.

The least negative score (−$61.66) added opening range only. Diagnostic on 62 reused later sessions September 17–December 16, net after modeled costs, with extra round-trip cents per share shown separately.

| Portfolio | Closed | Missing quote / bar | Net | +1¢ | +2¢ | +3¢ | +5¢ | +2¢ and missing at stop |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline | 3 | 2 / 0 | $16.67 | $15.93 | $15.19 | $14.45 | $12.97 | $9.11 |
| Add opening range | 7 | 5 / 0 | −$1.89 | −$3.46 | −$5.03 | −$6.60 | −$9.74 | −$28.80 |
| All six | 43 | 19 / 2 | −$3.07 | −$13.32 | −$23.57 | −$33.82 | −$54.32 | −$106.15 |

Opening range incremental −$18.56, stressed −$20.22. Removing WULF or November 12 separately leaves −$13.94 stressed on that portfolio. Three baseline trades cannot validate an edge. December 18 SIP separately produced zero completions with all six. Prioritize missing quote diagnostics over adding entries.

[December 18 IWM](https://www.ishares.com/us/products/239710/ishares-russell-2000-etf/latest-holdings.csv) and [IWR](https://www.ishares.com/us/products/239718/ishares-russell-mid-cap-etf/latest-holdings.csv) holdings matched 45/50 original and 35/41 quality stocks (54/62 distinct) offline. Links roll forward. Require prior-dated holdings and five peers for fallback. No sector performance inference from coverage.

### December 21 · Intraday coverage and whole-dollar test

[Snapshot](https://github.com/sjar1/swing-trading-radar/actions/runs/50860271654) through 11:38 Central, matched through 11:19. Of 500 screened, the quality watchlist replaced 12 stocks. IEX setups rose from 3 to 5 with 2 versus 3 unknown outcomes. Delayed SIP rose from 1 to 2 with 0 versus 1 unknown. No confirmed exits. These are overlapping simulations. Keep collecting. Verify sector coverage before evaluating the sector filter.

[Bhattacharya et al.](https://papers.ssrn.com/abstract%3D1569922) report excess selling just above round numbers. [Offline test](bot2_round_level.py) rejects longs whose target reaches at least one cent above the next strictly higher dollar. This is a price proxy for order flow. No fitting or selection on later outcomes. Reused September 17–December 16 SIP sessions after September 16 cutoff, same base plus five patterns and portfolio limits. December 17 separately had no trades.

| 62 sessions | Closed | Unknown | Net after costs | Extra 2¢ per share round trip |
|---|---:|---:|---:|---:|
| Baseline | 40 | 18 | −$9.16 | −$27.88 |
| Filter | 32 | 9 | −$16.54 | −$30.86 |

Reject. Incremental net −$7.38 and stressed −$2.98. Removing the strongest incremental symbol (RIOT) or day (October 23) separately left stressed changes of −$15.56 and −$10.52. Unknown outcomes remain unpriced. Next compare one-minute and five-minute exits on paired first attempts with missing observations explicit.

### December 21 · Timing and simultaneous stock selection

[Workflow check](https://github.com/sjar1/swing-trading-radar/actions/runs/50818545483) passed 69 tests before market open. [Timing](bot2_timing.py) and [technical filters](bot2_technicals.py) run in the expanded simulation. No trading authorization. The five states describe simulated decisions at the indicated time. BUY READY does not establish a fill, capacity or current eligibility.

Track the first spread-qualified event per symbol each session. Compare immediate, 1/3/5/10/15/20/30/45/60 minutes, recovery after a half-risk pullback, a second breakout after a failed close, skip and personalized timing. Recheck market, price, latest completed five-minute relative volume, pressure, extension, quotes, sizing and payoff. Delayed entries must regain the trigger. Outcomes include missed winners, stops, adverse movement from observed lows before the exit bar plus execution price, unknowns and five cost scenarios. Partial reports do not train.

Keep up to 120 closed sessions keyed by feed, stock, pattern and morning/afternoon. Require ten nonzero stressed outcomes, complete pairs, both chronological halves positive, and positive net and advantage after dropping each respective best contribution. If evidence is sparse, inconclusive or favors immediate entry, personalized timing skips. Ten is an exploratory minimum. Compare only on subsequent dates. No overnight positions or multi-day predictions.

For each of 14 timing choices compare unscreened, screened and highest-scoring screened stock per simultaneous decision. Screen above estimated session VWAP and rising alignment (close above EMA9 above EMA21), RSI14 50–75, price within two ATR14 above EMA9, RVOL ≥1.25 and positive 15-minute relative strength against IWM. Score relative strength, five-minute dollar turnover, room to observed pivot resistance and RVOL equally with capped contributions. No known overhead pivot is treated as full room. Thresholds are research assumptions. Use python bot2_timing.py with closed JSON reports to compare.

A separate historical proxy used only highest IWM-relative strength per simultaneous decision on the old five-pattern portfolio, with existing order on ties. In 170 earlier sessions stressed net moved from −$334.28 to −$322.78 (279 completions, 51 unknown). In 62 later sessions stressed net moved from −$27.88 to −$16.46 (37 completions, 18 unknown). Only four later decision times had multiple candidates. No evidence yet for the full ranking model.

### December 21 · Volume persistence versus a fresh spike

[Probe](bot2_volume_probe.py) · [500-stock source](https://github.com/sjar1/swing-trading-radar/actions/runs/50815623221) · [Workflow verification](https://github.com/sjar1/swing-trading-radar/actions/runs/50817148282)

December 10–18, IEX. Each volume ratio uses the same five-minute block on seven earlier sessions. When the current ratio was at least 1.25, next-block volume remained elevated in 9,315/16,205 sustained cases (preceding ratio also ≥1.25) and 6,922/18,579 fresh cases. The ordering held all seven days and in each current-volume band (1.25–1.5, 1.5–2, ≥2). Assigning all 2,293 missing sustained labels as failures and 2,766 fresh missing labels as successes gives 50.4% vs 45.4%. Missing predictors excluded. The points overlap, and December 21 membership was selected later. Volume only, no price or profit conclusion.

Forward research uses the scanner's existing 14-session baseline. Separately compare sustained, fresh, rising positive [volume-weighted close location](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/chaikin-money-flow-cmf) and the intersection of sustained and rising pressure. Compare each against the tight-spread portfolio via bot2_lead_review.review(reports, "persistence", group). Check unknowns, incremental net and stress, and concentration before drawing conclusions. No change to the 24 reference portfolios.

### December 21 · Automated collection connected

[Successful preparation](https://github.com/sjar1/swing-trading-radar/actions/runs/50815623221) · [Read-only workflow](https://github.com/sjar1/swing-trading-radar/actions/workflows/bot2-expanded.yml). Supersedes the manual-only status below. The separate job pins the tested scanner and uses IEX. Yahoo supplied 500 eligible stocks at 07:55 Central. All have 14 prior session records. Only 329 had usable volume in every historical opening block. Missing comparisons cannot qualify. Nasdaq fallback uses reported volume instead of three-month average, so track provider changes separately.

The schedule attempts intraday snapshots roughly twice per hour. Only closed sessions count. Verify the first actual scan and close independently. No entry or exit rule has been promoted.

[Huth and Abergel](https://arxiv.org/abs/1111.7103) motivated an exploratory lead-lag filter. Rank the opening five minutes by dollar turnover. For each setup take the top 20 other names and require at least 16 usable returns in the five-minute block preceding confirmation. Require at least 70% advancing and median return ahead of the candidate by at least 10 basis points. Compare the confirmed subset to the unrestricted tight-spread portfolio. This cross-stock proxy differs from the paper's high-frequency pairs.

[Paired review](bot2_lead_review.py) uses one closed report per session. Inspect incremental net, extra 2¢, missing observations, and contributions of the best stock and session. Keep the 24 base comparisons unchanged. Do not infer a trading advantage from preparation or synthetic results.

### December 21 · Read-only cost sensitivity

[Collection runner](bot2_collection.py) · [Scanner](bot2_expansion.py). The pinned workflow does not yet invoke these commands. Use the pre-open snapshot described below. Run `python bot2_collection.py collect SESSION.json reports` after completed five-minute intervals and after the close plus any feed delay. Preserve the snapshot and reports between jobs. Compare one feed at a time with `python bot2_collection.py compare reports/*-iex-closed.json`. Partial results are excluded. Closed duplicates count once and conflicting copies stop comparison.

Trend alone, reclaim alone and both each use every on/off combination of spread screening, trailing and retries. All 24 alternatives use the same account limits independently. Net amounts are cents. Cost scenarios reuse the same simulated fills, adding a single round-trip charge per share. The risk reservation still includes 2¢. No expanded market sessions have been verified yet.

| Archived tight quote screen | 0¢ | 1¢ | 2¢ | 3¢ | 5¢ |
|---|---:|---:|---:|---:|---:|
| First 170 sessions | −$97.56 | −$141.95 | −$186.34 | −$230.73 | −$319.51 |
| Later 62 sessions | $10.54 | $3.90 | −$2.74 | −$9.38 | −$22.66 |

Later break-even extra cost was 1.59¢ across 664 shares. Keep 2¢ as the primary stress scenario. No selection or deployment based on these reused dates.

### December 21 · Expanded universe research

[Scanner](bot2_expansion.py) · [Tests](test_bot2_expansion.py). Separate experiment, outside the pinned workflow and the 56-stock benchmark. No deployment or orders. The 500-symbol end-to-end test uses generated bars and mocked quotes. Provider discovery, live coverage and throughput still need validation.

In a Bot 2 read-only environment with yfinance and existing intraday credentials, set INTRADAY_PAPER_ORDERS=0. Before the session opens run `python bot2_expansion.py prepare SESSION.json --feed iex` using a fresh dated filename. This checks the PAPER calendar and tradability, selects 300–500 US equities with market caps from $300M to under $10B ranked by average volume and freezes 14 prior full sessions of five-minute volume. Use sip instead for a separate delayed snapshot. Do not combine feeds.

Run `python bot2_expansion.py scan SESSION.json` for each observation using the same snapshot. This is a point-in-time scan, not a streaming service. Keep the last closed report per session. IEX uses completed bars, SIP subtracts 20 minutes. The first five minutes determine up to 50 names with at least average relative volume and $100k approximate turnover. Recheck matching five-minute volume against 14 sessions, requiring 1.25×. Existing market and payoff gates remain. Strong breadth and four rising indexes route to a 15-minute breakout, other passing conditions to a VWAP reclaim.

Compare each variant against the new scanner's fixed-exit reference on the same candidates. Tight quotes require a spread at most 1¢, ask within limit and cost at most 20% of stop distance. Trail after a close one initial risk unit above entry, effective next minute. Allow one new signal after a profitable exit, at least 15 minutes later and above the previous exit. Combined applies all three. Each portfolio enforces the same exposure, loss and slot budgets. Unknown outcomes retain reservations. Partial reports are provisional.

#### Historical quote screen only

Run `bot2_expansion.replay_execution(paths)` on the January–November and December dry-run archives. These reused dates cannot validate the expanded universe or new signals.

| Period | Base net | Tight net | Tight stressed | Completed base → tight | Unknown base → tight |
|---|---:|---:|---:|---:|---:|
| Jan 2–Sep 16 | −$203.72 | −$97.56 | −$186.34 | 295 → 185 | 52 → 9 |
| Sep 17–Dec 16 | −$9.16 | +$10.54 | −$2.74 | 40 → 24 | 18 → 4 |

Later stressed net without WULF was −$36.95 and without November 6 was −$14.21. No promotion. Compare future dates separately from December 22. Require fresh expanded data before drawing conclusions about trade frequency.

### December 21 · First forward session

[December 18 closing archive](https://github.com/sjar1/swing-trading-radar/actions/runs/50396506142) · [December 17 archive](https://github.com/sjar1/swing-trading-radar/actions/runs/50167024897)

Friday's closed SIP snapshot had 54 of 56 symbols current. DV and RAMP were absent. Four of six logged setups failed the market screen, UPST lacked market context and HIMS failed the payoff screen. The HIMS hypothetical stop was excluded. None of the six were in the frozen list. All four comparisons had zero completed trades and zero unresolved outcomes. No estimate of profitability yet.

The forward report now distinguishes absent setups from rejections. The offline study reconciles overlapping archives by ignoring only three same-day coverage fields. Revisions to decisions or outcomes still stop the replay. The combined replay reproduced all prior historical metrics. Keep the December 18 cutoff and frozen list unchanged.

### December 18 · Offline spread comparison

[Study](bot2_spread_study.py) · [Tests](test_bot2_spread_study.py) · [Historical](https://github.com/sjar1/swing-trading-radar/actions/runs/50066936977) · [December](https://github.com/sjar1/swing-trading-radar/actions/runs/50066906823) · [December 17 close](https://github.com/sjar1/swing-trading-radar/actions/runs/50167024897)

Inspired by [Dayri and Rosenbaum](https://arxiv.org/abs/1207.6325). Our proxy uses qualified quotes, which do not measure the entire trading day. Freeze AI, CLSK, MARA and WULF from 170 sessions through September 16 with at least five observations and a penny spread at least 90% of the time. Excluding retests from selection gave the same list. Compare before portfolio allocation over 62 reused sessions September 17 through December 16.

| Screen | Completed | Unknown | Net | Extra 2¢ | Stressed change vs base |
|---|---:|---:|---:|---:|---:|
| Base plus five patterns | 40 | 18 | −$9.16 | −$27.88 | — |
| Entry spread ≤1¢ | 27 | 5 | $8.86 | −$6.22 | +$21.66 |
| Frozen list | 9 | 1 | $41.53 | $35.89 | +$63.77 |
| Both | 9 | 1 | $41.53 | $35.89 | +$63.77 |

Unknown outcomes excluded. Frozen stressed net falls to $4.68 without WULF or $24.42 without November 6. The incremental stressed advantage over base falls to $16.69 without RIOT or $52.25 without November 9. These exclusions use booked contributions without reallocating. December 17 had no completed portfolio trades and predates the recorded hypothesis. Evaluate from December 18 separately. Research only, no promotion.

### New Year validation · December 17 through January 15

[Automatic scan at 11:30 a.m. Central](https://github.com/sjar1/swing-trading-radar/actions/runs/50114600192) passed 92 tests. Both reports recorded zero orders. Today's partial session contributed no training results. No exit rule is selected.

The recovery comparison tests a maximum holding time while preserving earlier stops, targets and session exits. Historical simulations across 206 eligible sessions gave the following results.

| Exit | Completed | Net | Extra 2¢ per share | Worst stressed result excluding best day or best stock |
|---|---:|---:|---:|---:|
| Standard | 12 | +$8.64 | +$3.10 | −$20.60 |
| 10 minutes | 13 | +$6.25 | +$0.21 | −$6.61 |
| 20 minutes | 12 | +$8.95 | +$3.41 | −$12.25 |

Each rule had three unresolved cases. December 1–16 added no completed examples. The new research comparison starts fresh on December 17. Each scan rebuilds results using closed SIP sessions once each. Before each day, the comparison requires 20 completed examples, no unresolved observations, positive stressed results in each half of active days and positive stressed results after removing the best day and best stock separately. The strongest remaining result determines the simulated choice only. The model abstains if none qualifies. January 15 is a review date, with no automatic switch to trading.

### December 17 · 11:23 a.m. Central

[Verified automatic run](https://github.com/sjar1/swing-trading-radar/actions/runs/50112510994) · 90 tests passed · Zero orders · No qualified entries

At the same 11:00 a.m. Central minute, three of 56 symbols met bar requirements on IEX and 26 on delayed SIP. All three IEX symbols also qualified for bar coverage on SIP. Each feed stays separate. Delayed data is usable for replay only. The second same-feed request restored zero bars. DV and RAMP were absent on both feeds. At 11:20 IEX had four usable symbols. A previous report rendering failure was fixed and covered by a two-feed regression test.

[Recovery study](bot2_coverage_study.py) · 206 historical sessions after warm-up. Among already qualified candidates, test opening volume above the previous 14-session average, 15-minute outperformance versus IWM of at least one percentage point and price at or below the open. The first 156 dates contributed $1.22 on eight simulations and the last 50 contributed $7.42 on four. Three outcomes were unresolved. Across all dates the $8.64 gain became $3.10 after 2¢ extra per share, −$3.57 without the best day or −$16.86 without the best symbol. December 1–16 had no completions. This retrospective subgroup is tracked separately in each new report. No approval for execution or adaptive training.

### December 17 · 11:03 a.m. Central

**Read-only collection verified. No strategy approved for trading.** The [recovery scan](https://github.com/sjar1/swing-trading-radar/actions/runs/50103664756) and [automatic follow-up](https://github.com/sjar1/swing-trading-radar/actions/runs/50108201119) both completed. The second run used the successful completion of Intraday Early Warning on main as a trigger. It reads its own data. The separate 15-minute timer remains unverified. Each scan rebuilds the session so snapshots overlap.

| Feed | Through CT | Current bars | Baseline patterns | Qualified |
|---|---|---:|---:|---:|
| IEX | 11:00 | 35/56 | 6 | 0 |
| Delayed SIP | 10:40 | 46/56 | 15 | 0 |

Both feeds observed 54 symbols during the session. The six SIP baseline setups passing buying pressure had four recent gaps and two insufficient opening windows. The six-symbol engine and 56-symbol forward research are separate dry runs. Both reported zero orders.

### Additional [robustness tests](bot2_robustness.py)

Each row covers 13,122 settings. The first repeats the previous comparison. The three new rows add 39,366 parameter tests using the same historical sessions. The time split is 10:30 Central. First per symbol keeps the first qualified opportunity with context before applying the extra screens.

| Rule | At least 30 earlier trades | Positive with stress | Still positive excluding best day or ticker separately | Repeated with 10+ later trades under stress |
|---|---:|---:|---:|---:|
| Full session | 2,083 | 42 | 4 | 0 |
| Before split | 810 | 33 | 1 | 0 |
| From split | 789 | 0 | 0 | 0 |
| First per symbol | 1,647 | 19 | 0 | 0 |

The strongest earlier morning setting lost $27.45 on seven later trades before extra stress. The strongest earlier full-session setting lost $0.16 on three later trades. The December cross-check had just one completion for each of those settings. No risk or data requirements were relaxed.

### Combined signal results · December 17

**Read-only testing continues. No configuration passed the profitability check.** [January–November replay](https://github.com/sjar1/swing-trading-radar/actions/runs/50066936977) · [December replay](https://github.com/sjar1/swing-trading-radar/actions/runs/50066906823) · [Reproducible sensitivity analysis](bot2_sensitivity.py)

After 14 warm-up dates, 206 sessions remained. All comparisons below require matching historical data. The first row uses the expanded five-pattern portfolio plus baseline. Stress adds 2¢ per share. Unresolved outcomes are excluded from net.

| Added filter | Closed | Net | Stress | Unknown |
|---|---:|---:|---:|---:|
| None | 283 | −$171.87 | −$298.67 | 41 |
| Activity | 95 | −$98.12 | −$138.26 | 14 |
| Relative strength | 151 | −$59.67 | −$129.85 | 24 |
| Time-adjusted move | 113 | −$66.07 | −$116.21 | 16 |
| Activity + strength | 44 | −$42.06 | −$61.46 | 9 |
| Activity + move | 39 | −$42.38 | −$58.32 | 7 |
| Strength + move | 61 | −$35.79 | −$63.63 | 7 |
| All three | 18 | −$33.16 | −$40.66 | 4 |

Activity selects the top 20 above normal opening volume. Strength requires a one-point percentage lead over IWM over 15 minutes. The move must exceed the mean absolute change from the open at the same minute in 14 earlier sessions. All three together closed zero simulations in the 12 December sessions.

**Parameter tests**  
The initial 1,458 settings yielded 1,374 distinct completed trade histories. The expanded grid spans 13,122 settings and 6,815 distinct histories. The grids overlap. They vary relative strength, breadth, cost, advancing indices, market volatility, holding time, payoff, volume and time-adjusted movement. The volume grid uses ratios directly without a top-20 rank. Adjacent tests change one parameter. These tests reuse the same opportunities.

Of 2,083 settings with 30 or more trades in the first 156 dates, 42 made money under cost stress. None also produced a stressed gain with ten or more trades over the final 50 dates. These periods have informed prior research.

At 75, 110 and 156 dates the analysis chose the best qualifying stressed result after removing the best positive day and applied it to the next block. Subsequent results were +$7.13, +$2.66 and +$1.01. The 30 completed trades returned +$10.80 with four unknown outcomes. Adding 2¢ cost reduced net to −$0.82. Excluding August 19 left +$0.26. Excluding NVTS instead left −$1.32. The final setting produced no December trades.

### Entry research · December 17

**No promotion.** All five individual filters lost money after costs on the 220-session replay. Each screen independently filters the baseline plus five patterns before allocating capital. These are exploratory tests of our rules using [January–November](https://github.com/sjar1/swing-trading-radar/actions/runs/50053535901) and [December 1–16](https://github.com/sjar1/swing-trading-radar/actions/runs/50053568677). They do not replicate the papers below.

| Filter | Closed | Net | +2¢ cost | Positive 55-day blocks |
|---|---:|---:|---:|---:|
| Unfiltered | 330 | −$212.94 | −$360.26 | 1/4 |
| Cost ≤10% of stop distance | 91 | −$62.28 | −$101.64 | 1/4 |
| Four rising proxies, ≥65% breadth | 211 | −$116.55 | −$212.17 | 2/4 |
| Beat IWM by ≥1 percentage point in 15 minutes | 179 | −$85.68 | −$169.28 | 2/4 |
| Ask at or below original limit | 195 | −$196.39 | −$294.13 | 0/4 |
| At least 1.5 to 1 after stressed costs | 12 | −$43.10 | −$47.92 | 1/4 |

The relative leader screen reduced average loss from $0.65 to $0.48 per completed simulation. The low-cost screen averaged a $0.68 loss despite reducing the total loss. December yielded just one to three completions per screen. No choice here is independently validated.

### Published models and research queue

The links include journal abstracts, working papers, code and practitioner descriptions. Interpret each test idea as a proposed adaptation. The original instruments, short-selling permissions, liquidity and execution assumptions differ.

| Evidence | Bot 2 experiment |
|---|---|
| [Opening range paper](https://concretumgroup.com/wp-content/uploads/2026/02/A-Profitable-Day-Trading-Strategy-For-The-U.S.-Equity-Market.pdf) and [QuantConnect implementation](https://www.quantconnect.com/research/18444/opening-range-breakout-for-stocks-in-play/p1) | Rank unusually active stocks before looking for an entry. Compare fixed opening ranges with identical exits. |
| [SPY momentum model](https://concretumgroup.com/wp-content/uploads/2026/02/Beat-the-Market.pdf) and [disclosed algorithm](https://www.quantconnect.com/league/18102/2024-q4/intraday-momentum/) | Require a move beyond the normal range for that minute, adjusting for overnight gaps. Compare a VWAP exit separately. |
| [VWAP trend model](https://concretumgroup.com/wp-content/uploads/2026/02/Volume-Weighted-Average-Price.pdf) | Test long-only persistent VWAP strength and limit repeated crossings. Our reclaim test only captures a crossing. |
| [Gao et al., Journal of Financial Economics](https://doi.org/10.1016/j.jfineco.2018.05.009) | Use first-half-hour index direction as context. The paper’s final half-hour trade conflicts with our flatten time. |
| [Heston, Korajczyk and Sadka](https://www.bauer.uh.edu/departments/finance/documents/Heston_Korajczyk_Sadka_paper_UH.pdf) | Compare same-clock continuation with short-term reversal. Retest using executable quotes to exclude spread bounce. |
| [Day and night signals, Review of Financial Studies](https://doi.org/10.1093/rfs/hhag036) | Separate gap returns from regular-session moves as features. Avoid assuming a daily result transfers to minutes. |
| [High-frequency pairs](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=1611623) and [ETF arbitrage code](https://www.quantconnect.com/research/9268/intraday-arbitrage-between-index-etfs/p1) | Measure industry-relative dislocations. Defer actual paired legs because both legs must fill and incur costs. |
| [Order flow imbalance](https://arxiv.org/abs/1011.6402) and [queue imbalance](https://arxiv.org/abs/1512.03492) | Separate best-quote changes from displayed size imbalance. Neither can be reconstructed from minute candles. |
| [DeepLOB](https://arxiv.org/abs/1808.03668) | Defer depth-based classification until synchronized book data and executable labels exist. |
| [Overnight anomaly](https://www.quantconnect.com/research/15296/overnight-anomaly/) | Exclude overnight exposure. Use as a warning against attributing overnight gains to a day-only strategy. |

**Implemented for research**  
The opening-volume screen ranks up to 20 names exceeding their own mean volume over the first five minutes of 14 earlier study sessions. It requires all five bars, uses the same feed and only filters existing entries. It does not bypass our minimum history or trade at 9:35 ET. The new replay includes these volumes. Forward checks request historical bars separately for each feed.

### Practitioner videos

Video descriptions and search excerpts provide hypotheses only. No creator return claims were used.

- [SMB Capital · opening range](https://www.youtube.com/watch?v=KFqSicS7HOo) — compare volume confirmation and level retention.
- [SMB Capital · second-day trade](https://www.youtube.com/watch?v=AYYOdhznnbk) — test the first dip to prior-session support after an unusually active day.
- [Brian Shannon on TraderLion · anchored VWAP](https://www.youtube.com/watch?v=F5y_UnQxHaM) — predefine an event anchor and test its first successful retest.
- [Lance Breitstein on TraderLion · trend alignment](https://www.youtube.com/watch?v=R215f4fj7V8) — test a rising stock and sector together before a pullback.
- [SMB Capital · short scalping](https://www.youtube.com/watch?v=7PftvV20cJo) — investigate exhaustion as a long-entry veto only.
- [Warrior Trading · micro pullback](https://www.youtube.com/watch?v=5X_ZcifasBg) — lower-confidence comparison only. See the [FTC record](https://www.ftc.gov/enforcement/refunds/warrior-trading-refunds).

### Validation standard

Compare on identical eligible dates after warm-up. Freeze the rules before new sessions. Count unfilled and unresolved attempts separately. Require positive incremental results after stress across time periods, then test without the best day and symbol. No automatic promotion.

### High-turnover review · December 17

**Research only. No new pattern qualified for deployment.** All four read-only replays completed with zero orders. The expanded runs passed 83 tests each.

[220 sessions from January through November](https://github.com/sjar1/swing-trading-radar/actions/runs/50053535901) · [12 sessions from December 1–16](https://github.com/sjar1/swing-trading-radar/actions/runs/50053568677)

Each row starts with the same baseline. Net includes modeled trading costs. Stress adds another 2¢ per share to completed trades. These are alternative simulations of one $5,000 account. Do not add rows together.

| Added entry | Closed | Net | Stress |
|---|---:|---:|---:|
| None | 27 | +$7.19 | −$3.83 |
| VWAP reclaim | 103 | −$48.74 | −$94.06 |
| Higher low | 199 | −$92.75 | −$180.57 |
| Opening range | 47 | −$3.65 | −$24.19 |
| Failed breakdown | 27 | +$7.19 | −$3.83 |
| Tight range | 70 | −$42.12 | −$72.16 |
| All five | 330 | −$212.94 | −$360.26 |
| Delayed retest instead | 67 | −$17.24 | −$47.30 |

Failed breakdown added no qualified trades. The retest waits for the first qualifying return to the setup level two to five minutes after the signal. Multiple patterns at one time count once, with the first matching label receiving credit. VWAP is estimated from one-minute bars.

**What limited turnover**  
The five-pattern simulation completed trades on 149 of 220 days, averaging 1.50 per day with a maximum of seven. It excluded 30 overlapping attempts in the same symbol, 85 failed fill checks and 67 unresolved observations. Unresolved cases reserve capacity through close and contribute no profit or loss. No candidate was rejected for portfolio capacity or loss budget. Peak reserved capital reached $1,932.75 across up to five slots.

**What limited profitability**  
Simulated losses totaled $43.97 before $168.97 of modeled costs. The four consecutive 55-session periods returned −$195.23, +$27.49, −$16.69 and −$28.51. Capping holding time at 10 or 20 minutes still lost $154.88 and $159.56 respectively. Those comparisons reapply the portfolio rules after each exit.

December produced five completed simulations with a net gain of $0.06, a loss of $1.90 under stress and three unresolved observations. The fixed December 16 symbol list and repeated use of these dates can bias results. Independent forward observations remain necessary.

**Safety and selection**  
The research ledger permits repeated entries after exit without a daily trade quota. It reserves up to $400 per entry, $2,000 total, $25 planned risk per entry and a $100 daily loss budget including stressed costs. Actual gaps can exceed planned losses. The prior-session screen requires 20 completed examples, positive stressed results in both halves of active days and resilience to removing either the best symbol or best day. It added no completed trades. Neither it nor the replay can submit orders.

**Additional checks**  
Compared with baseline on the same dates, the five patterns together improved 57 days, worsened 88 and left 75 unchanged. The net difference was −$220.13. The baseline itself lost $8.95 when its strongest ticker was removed.

A separate local stress check generated 225,000 synthetic sessions of 200 entry attempts each, including 75,000 sessions with missing data or failed fill checks. All passed the tested exposure, concurrency, same-symbol and planned loss assertions. The busiest synthetic session completed 89 trades. This measures simulation capacity only.

### December forward testing

[Open the latest read-only runs](https://github.com/sjar1/swing-trading-radar/actions/workflows/bot2-strategy-validation.yml) and select a scheduled run for its session summary. Scans are scheduled at 15-minute intervals on December 17–18, 21–23, 28–31 and January 4–8 and 11–15. A backup trigger can also start scans. Current IEX observations and delayed SIP replays overlap. Each scan rebuilds the session, so use the latest snapshot without adding prior snapshots.

[December 1–16 cross-check](https://github.com/sjar1/swing-trading-radar/actions/runs/50044023605) · 12 sessions, 280 patterns, 136 passed pressure, 48 had sufficient bars, 43 passed risk, 3 passed breakout and confirmation. One lacked market context, one lacked a quote and one failed the market filter. No qualified outcomes. Profitability remains unverified. The research list was fixed on December 16.

### Entry bottlenecks · December 1–16

[Read-only comparison](https://github.com/sjar1/swing-trading-radar/actions/runs/50046649755) across 12 sessions. The original rules and learning history stayed unchanged.

Of 88 coverage failures, 60 had gaps in recent bars, 23 had sparse opening data and 5 lacked session coverage. An alternative recovered 18 at this stage, with no additional qualified entries. No missing bars were filled in.

Of 40 breakout rejections, 33 failed the closing strength test, 22 failed volume and 13 failed to hold resistance. These counts overlap.

| Alternative | Extra candidates | Qualified | Simulated net |
|---|---:|---:|---:|
| Coverage only | 0 | 0 | — |
| Two breakout checks plus close above resistance | 10 | 1 | −$0.88 |
| Both changes required | 1 | 0 | — |
| Wait for second minute | 3 | 0 | — |

The same setup can appear at different decision times. The single qualified simulation stopped out. All alternatives remain observational.

### Historical validation · Research only
2026-01-02 through 2026-11-30 · 220 sessions · 208 candidates

Simulated outcomes after modeled costs. Candidates are evaluated independently before profitability filtering. Totals do not represent account returns.

| Entry | Outcomes | Wins | Net |
|---|---:|---:|---:|
| Original | 58 | 24 | −$30.55 |
| +1¢ eligible | 112 | 51 | −$51.06 |

### Risk and consistency

| Metric | Base | Trial |
|---|---:|---:|
| Win rate | 41.4% | 45.5% |
| Net per outcome | −$0.53 | −$0.46 |
| Profit factor | 0.77 | 0.77 |
| Max decline | $67.71 | $101.64 |

Max decline measures the largest drop from a prior peak in cumulative daily simulated results. Profit factor divides net gains on winners by absolute losses on losers.

### Chronological checks

Each block uses up to 55 recorded sessions. Counts include completed simulations only. These dates have already informed research.

| Through | Base · n | Trial · n |
|---|---:|---:|
| 2026-03-23 | −$19.52 · 23 | −$29.28 · 40 |
| 2026-06-15 | −$12.20 · 19 | −$28.41 · 32 |
| 2026-09-09 | −$20.86 · 10 | −$25.32 · 28 |
| 2026-11-30 | $22.03 · 6 | $31.95 · 12 |

<details><summary>Inspect the opportunities affected by the one-cent rule</summary>

These groups use the original outcome. The trial can change both the number of entries and the sizes of positions.

| Original status | Cases | Trial outcomes | Trial net |
|---|---:|---:|---:|
| Above limit | 64 | 54 | −$19.04 |
| Completed | 2 | 2 | $8.14 |
| Other | 9 | 0 | $0.00 |

</details>

### Dependence on the best day

Days with completed outcomes only. The last column removes the highest net day in each row independently.

| Window | Green days | Net ex-best |
|---|---:|---:|
| Full base | 19/42 | −$41.19 |
| Full trial | 38/81 | −$61.70 |
| Last 55 base | 5/5 | $12.75 |
| Last 55 trial | 8/11 | $22.50 |


### Market conditions before entry

Rising means 3–4 of SPY, QQQ, DIA and IWM advanced over 15 minutes. Mixed means two advanced and falling means zero or one. Only completed minutes count.

Broad means at least half the other observed stocks advanced. Leaders beat IWM. Calm means SPY realized volatility at or below 0.30%. Combined requires all three, rising markets and a rising IWM.

Each row shows simulated net and outcome count, then profitable blocks out of all 55-session blocks, then net with an extra cent per share of costs. Filters overlap. Missing context stays separate.

#### Original entries

| Filter | Net · n | Blocks up | Stress |
|---|---:|---:|---:|
| Rising | −$3.62 · 37 | 2/4 | −$12.59 |
| Mixed | −$19.07 · 4 | 0/4 | −$20.06 |
| Falling | −$20.63 · 12 | 1/4 | −$23.68 |
| Broad | −$2.87 · 36 | 1/4 | −$12.10 |
| Leader | −$43.32 · 53 | 1/4 | −$56.33 |
| Calm | −$35.76 · 52 | 1/4 | −$48.49 |
| Combined | −$2.16 · 31 | 2/4 | −$9.83 |
| Unknown | $12.77 · 5 | 2/4 | $11.28 |

#### One-cent trial

| Filter | Net · n | Blocks up | Stress |
|---|---:|---:|---:|
| Rising | −$26.66 · 73 | 1/4 | −$42.34 |
| Mixed | −$25.91 · 8 | 0/4 | −$27.49 |
| Falling | −$17.00 · 24 | 1/4 | −$22.35 |
| Broad | −$16.02 · 77 | 1/4 | −$33.07 |
| Leader | −$69.57 · 105 | 1/4 | −$92.18 |
| Calm | −$62.01 · 104 | 1/4 | −$84.34 |
| Combined | −$12.50 · 60 | 1/4 | −$25.27 |
| Unknown | $18.51 · 7 | 2/4 | $16.43 |


### Can the target cover the risk?

Payoff requires a planned gain at least as large as the planned loss after modeled costs plus 1¢ per share on either outcome. Combined payoff also requires the combined market filter.

Adaptive uses the payoff test and at least 20 prior outcomes in the same market group (combined filter passed or failed). It requires the historical average exit location between stop and target to exceed the current break-even point. Missing market data is excluded from adaptive scoring.

Each block shows ordinary net and completed outcomes. A dash means no completed outcomes. Stress adds 1¢ per share. These are retrospective tests on previously studied dates.

#### Original limits

| Through | Payoff | Combined payoff | Adaptive |
|---|---:|---:|
| 2026-03-23 | −$24.56 · 14 | −$6.77 · 7 | — |
| 2026-06-15 | −$6.86 · 11 | −$3.07 · 5 | — |
| 2026-09-09 | −$14.04 · 4 | $0.60 · 2 | — |
| 2026-11-30 | $22.80 · 4 | $5.40 · 1 | — |
| Full | −$22.66 · 33 | −$3.84 · 15 | — |
| Stress | −$30.74 · 33 | −$7.27 · 15 | — |
| Ex-best day | −$33.30 | −$14.48 | — |
| Ex-best symbol | −$42.01 | −$14.48 | — |

#### One-cent trial

| Through | Payoff | Combined payoff | Adaptive |
|---|---:|---:|
| 2026-03-23 | −$40.19 · 21 | −$7.58 · 11 | — |
| 2026-06-15 | −$19.23 · 16 | −$3.35 · 7 | −$3.96 · 1 |
| 2026-09-09 | −$19.17 · 9 | $1.45 · 6 | — |
| 2026-11-30 | $37.71 · 7 | $16.67 · 3 | — |
| Full | −$40.88 · 53 | $7.19 · 27 | −$3.96 · 1 |
| Stress | −$52.89 · 53 | $1.68 · 27 | −$4.18 · 1 |
| Ex-best day | −$51.52 | −$3.45 | — |
| Ex-best symbol | −$65.73 | −$8.95 | — |

The final two rows remove the strongest day or symbol independently at ordinary costs, keeping the original decisions fixed. A dash there means fewer than two days or symbols.


### Early exits and historical scoring

Early stops occurred in the entry minute or the following four minutes. They are measured after entry and never used to select candidates. Other outcomes include later stops.

The adaptive rule requires at least 20 earlier completed outcomes and positive average net per dollar risked in the same market group (combined filter passed or failed). Updates occur after each session. Missing market data is excluded from this rule.

| Version | Early stops · net | Other outcomes · net |
|---|---:|---:|
| Base | 5 · −$15.30 | 53 · −$15.25 |
| Trial | 7 · −$21.05 | 105 · −$30.01 |

| Adaptive rule | Outcomes | Net | Stress |
|---|---:|---:|---:|
| Base | 0 | $0.00 | $0.00 |
| Trial | 4 | −$14.41 | −$15.47 |


### What would screening out early stops cost?

Each filter uses information available at entry. Skipped winners and early stops are counted afterward. Market filters skip missing context. Low cost means modeled costs at most 20% of planned risk.

Rolling requires positive net after an extra cent per share across the last 20 completed simulations from earlier days in the same rising-market and low-cost categories. It skips groups without 20 examples. This is a retrospective test.

#### Original limits

| Filter | Kept | Early stops avoided | Wins missed · value |
|---|---:|---:|---:|
| All | 58 | 0 | 0 · $0.00 |
| Low cost | 31 | 4 | 12 · $30.29 |
| Rising | 37 | 4 | 7 · $29.89 |
| Combined | 31 | 4 | 10 · $42.12 |
| Rising + low cost | 19 | 5 | 16 · $54.34 |
| Combined + low cost | 16 | 5 | 17 · $63.62 |
| Rolling | 0 | 5 | 24 · $103.55 |

| Filter | Net | Stress | Positive blocks |
|---|---:|---:|---:|
| All | −$30.55 | −$45.05 | 1/4 |
| Low cost | −$20.18 | −$27.86 | 2/4 |
| Rising | −$3.62 | −$12.59 | 2/4 |
| Combined | −$2.16 | −$9.83 | 2/4 |
| Rising + low cost | −$3.55 | −$8.14 | 2/4 |
| Combined + low cost | −$4.86 | −$8.61 | 2/4 |
| Rolling | $0.00 | $0.00 | 0/4 |

Approximate gross adds modeled costs back to rounded net results. Break-even is the maximum average round-trip cost per share at unchanged fills. Actual execution costs remain unverified.

| Filter | Gross | Costs | Break-even |
|---|---:|---:|---:|
| All | $3.17 | $33.72 | 0.22¢ |
| Low cost | −$3.56 | $16.62 | Loss before costs |
| Rising | $18.31 | $21.93 | 2.04¢ |
| Combined | $16.40 | $18.56 | 2.14¢ |
| Rising + low cost | $6.29 | $9.84 | 1.37¢ |
| Combined + low cost | $3.30 | $8.16 | 0.88¢ |

#### One-cent trial

| Filter | Kept | Early stops avoided | Wins missed · value |
|---|---:|---:|---:|
| All | 112 | 0 | 0 · $0.00 |
| Low cost | 62 | 4 | 27 · $51.20 |
| Rising | 73 | 5 | 19 · $52.62 |
| Combined | 60 | 5 | 25 · $75.03 |
| Rising + low cost | 42 | 6 | 34 · $82.34 |
| Combined + low cost | 33 | 6 | 37 · $99.88 |
| Rolling | 1 | 7 | 50 · $159.81 |

| Filter | Net | Stress | Positive blocks |
|---|---:|---:|---:|
| All | −$51.06 | −$75.75 | 1/4 |
| Low cost | −$45.28 | −$59.55 | 1/4 |
| Rising | −$26.66 | −$42.34 | 1/4 |
| Combined | −$12.50 | −$25.27 | 1/4 |
| Rising + low cost | −$15.54 | −$24.87 | 1/4 |
| Combined + low cost | −$2.23 | −$9.17 | 1/4 |
| Rolling | $9.45 | $9.18 | 1/4 |

Approximate gross adds modeled costs back to rounded net results. Break-even is the maximum average round-trip cost per share at unchanged fills. Actual execution costs remain unverified.

| Filter | Gross | Costs | Break-even |
|---|---:|---:|---:|
| All | $7.98 | $59.04 | 0.32¢ |
| Low cost | −$14.04 | $31.24 | Loss before costs |
| Rising | $11.56 | $38.22 | 0.74¢ |
| Combined | $18.47 | $30.97 | 1.45¢ |
| Rising + low cost | $4.62 | $20.16 | 0.50¢ |
| Combined + low cost | $12.97 | $15.20 | 1.87¢ |
| Rolling | $9.99 | $0.54 | 37.00¢ |


### Which entry conditions held up?

Each cell shows net after costs and completed outcomes. Rows overlap. Low cost means modeled round-trip cost at most 20% of planned risk. The recent window covers the last 55 sessions.

The prior-only rule requires 20 earlier completed outcomes in the same price and cost group and a positive average net result per dollar risked. It learns separately for each version after each session. All comparisons are exploratory.

#### Original limits

| Condition | Earlier | Recent |
|---|---:|---:|
| All | −$52.58 · 52 | $22.03 · 6 |
| Under $20 | −$42.76 · 39 | $21.50 · 3 |
| Low cost | −$29.68 · 25 | $21.50 · 3 |
| Both | −$13.19 · 17 | $21.50 · 3 |
| Other entries | −$39.39 · 35 | $0.53 · 3 |
| Before noon ET | −$15.09 · 20 | $16.21 · 3 |
| Reward ≥ 2× risk | — | $1.30 · 1 |
| Current score positive | −$5.27 · 1 | — |
| Prior-only rule | — | — |

Under $20 with low cost, by period

| Through | Wins / outcomes | Net |
|---|---:|---:|
| 2026-03-23 | 3 / 11 | −$20.58 |
| 2026-06-15 | 3 / 6 | $7.39 |
| 2026-09-09 | — | — |
| 2026-11-30 | 3 / 3 | $21.50 |

#### One-cent trial

| Condition | Earlier | Recent |
|---|---:|---:|
| All | −$83.01 · 100 | $31.95 · 12 |
| Under $20 | −$62.75 · 63 | $31.47 · 6 |
| Low cost | −$70.46 · 49 | $36.41 · 6 |
| Both | −$38.57 · 31 | $34.59 · 5 |
| Other entries | −$44.44 · 69 | −$2.64 · 7 |
| Before noon ET | −$36.70 · 40 | $25.66 · 4 |
| Reward ≥ 2× risk | −$1.43 · 1 | $1.30 · 1 |
| Current score positive | −$6.23 · 4 | — |
| Prior-only rule | −$5.83 · 2 | −$1.76 · 3 |

Under $20 with low cost, by period

| Through | Wins / outcomes | Net |
|---|---:|---:|
| 2026-03-23 | 3 / 15 | −$30.06 |
| 2026-06-15 | 5 / 11 | −$5.10 |
| 2026-09-09 | 2 / 5 | −$3.41 |
| 2026-11-30 | 5 / 5 | $34.59 |


### Change in net result
**−$20.51** across 49 sessions with a change. Approximate 95% range from 5,000 paired daily bootstrap samples including inactive days: −$69.07 to $28.98. This assumes independent sessions and holds scores fixed.

### Sensitivity checks
Each cost stress adds 1¢ per share round trip. Positive rows use only favorable prior-history scores.

| Scenario | Outcomes | Wins | Net |
|---|---:|---:|---:|
| Base stressed | 58 | 22 | −$45.05 |
| Base positive | 1 | 0 | −$5.27 |
| Trial stressed | 112 | 48 | −$75.75 |
| Trial positive | 4 | 1 | −$6.23 |

### Monthly net after costs

| Month | Base | Trial | Trial outcomes |
|---|---:|---:|---:|
| 2026-01 | $3.30 | $1.25 | 19 |
| 2026-02 | −$6.07 | −$13.66 | 16 |
| 2026-03 | −$16.75 | −$16.87 | 5 |
| 2026-04 | −$2.97 | −$2.46 | 9 |
| 2026-05 | −$23.35 | −$31.77 | 16 |
| 2026-06 | $2.10 | −$4.33 | 12 |
| 2026-07 | −$2.38 | −$8.92 | 14 |
| 2026-08 | −$2.72 | −$7.13 | 7 |
| 2026-09 | $12.78 | $15.53 | 7 |
| 2026-10 | $5.51 | $10.97 | 5 |
| 2026-11 | $0.00 | $6.33 | 2 |

### Coverage

| Reason | Base | Trial |
|---|---:|---:|
| ask outside limit | 92 | 29 |
| missing bar | 3 | 12 |
| missing prior | 26 | 26 |
| missing update | 28 | 28 |
| open outside limit | 1 | 1 |

The trial raises the limit only when the prior ask is exactly 1¢ higher and the bid is at or below the original limit. Share count falls to preserve planned risk and exposure.

Missing outcomes contribute zero to totals and are excluded from win counts. Quote checks approximate fills. The current symbol list and repeated use of these dates can bias results. New sessions are needed for independent validation.

