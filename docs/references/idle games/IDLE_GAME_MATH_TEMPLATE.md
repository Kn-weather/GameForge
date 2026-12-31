# Idle & Incremental Game Mathematics: Reusable Technical Reference

**Version:** 1.0  
**Scope:** Engine-independent mathematical design, implementation, simulation, and verification  
**Audience:** Game developers and AI coding assistants  
**Status:** Reference, not an instruction to generate a new game

> **Use:** Consult relevant sections when designing or auditing an idle economy. This document does not require GameForge, YAML, any particular programming language, or a new-game workflow. All numerical presets below are **illustrative hypotheses**, not universally balanced settings.

## 1. Core vocabulary

| Term | Meaning | Units / caveats |
|---|---|---|
| Primary currency | Main spendable or accumulated resource | Currency |
| Generator | Unit that produces a resource or another generator | Units owned |
| Production rate | Output per elapsed second | Currency/s |
| Exchange currency | Intermediate output, e.g., DPS converted into gold through kills | Define exchange rule |
| Multiplier | Factor affecting cost, production, or time | Dimensionless |
| Milestone | Threshold that changes behavior or grants an upgrade | Units or progress |
| Prestige | Reset that exchanges progress for persistent benefits | Define reset boundary |
| Payback time | Cost divided by marginal production gain | Seconds, if direct currency production |

## 2. Design the economy before coding

Record the following in a design specification:

| Decision | Required definition |
|---|---|
| Core loop | Player action, reward, investment, next goal |
| Currency graph | Sources, sinks, conversions, caps |
| Generator roster | IDs, costs, rates, unlocks, milestone rules |
| Growth model | Direct, chained, exchange-based, or hybrid |
| Purchase rules | Single, bulk, max, rounding, discounts |
| Progression pacing | Target times to first purchase, unlock, stall, prestige |
| Reset rules | What resets, persists, and is awarded |
| Offline rules | Time cap, simulation method, clock anomaly handling |
| Numerical representation | Precision, overflow strategy, display notation |
| Validation | Simulations, assertions, exploit checks, playtest criteria |

Never invent unapproved rules and describe them as existing design. Keep tunable parameters separate from executable logic when practical.

## 3. Standard geometric purchase costs

For a generator with base cost **b > 0**, growth factor **r > 1**, and **k >= 0** already purchased:

\[ C_{next}(k) = b r^k \]

This is the cost of the **next single purchase**, before any documented discounts or modifiers. If a generator starts free, explicitly specify whether k counts that free unit and adjust the indexing.

| Example parameter | Basic | Mid-tier | Late-tier |
|---|---:|---:|---:|
| Base cost b | 10 | 100 | 1,000 |
| Growth r | 1.07 | 1.12 | 1.18 |
| Base production per unit /s | 1 | 10 | 100 |

**These values are only sample inputs.** Test them against the intended session length, milestone schedule, and income rates.

### Bulk purchases

For **n** consecutive purchases beginning at owned count **k**:

\[ C_{bulk}(n,k)=b r^k\frac{r^n-1}{r-1} \]

For available currency **c**, the largest affordable quantity under exact geometric pricing is:

\[ n_{max}=\left\lfloor \frac{\ln\left(1+\frac{c(r-1)}{br^k}\right)}{\ln r}\right\rfloor \]

**Boundary cases:** if r = 1, use `n * b` and `floor(c / b)`; if c < next cost, max is zero. These closed forms do **not** apply unchanged to per-unit rounding, dynamic discounts, price breaks, or ownership-dependent modifiers. In those cases use an exact cost routine and binary search or equivalent.

**Implementation rules:**
- Never spend more than available currency; after calculating Buy Max, verify with the exact price function and correct any floating-point rounding error.
- Test Buy 1, Buy 10, Buy 100, Buy Max, and unaffordable purchases.
- Buying n units in one transaction must cost the same as buying those n units sequentially under unchanged modifiers.
- Guard against NaN, infinity, negative costs, integer overflow, and unbounded loops.

## 4. Direct generator production

For **q** identical generators with per-unit output **p** and total multiplier **M**:

\[ P=q p M \]

For multiple generator types:

\[ P_{total}=\sum_i q_i p_i M_i \]

The simplest continuous accumulation over time delta **dt** is:

\[ \Delta currency=P_{total}\,dt \]

Use elapsed time, not frames, as the basis for economic updates. If production is event-based or timed, simulate completion events or derive an equivalent integration rule; do not silently treat timers as continuous.

### Multipliers

Specify whether bonuses combine **additively** (e.g., `1 + 0.2 + 0.3 = 1.5`) or **multiplicatively** (e.g., `1.2 * 1.3 = 1.56`). Apply each effect exactly once, and ensure tooltip values match the calculation.

## 5. Marginal value and payback

For a purchase with price **C** and additional currency production **deltaP > 0**:

\[ T_{payback}=C/\Delta P \]

| Illustrative payback | Possible pacing role |
|---|---|
| < 10 seconds | Rapid early reinvestment |
| 10–60 seconds | Fast upgrades |
| 1–5 minutes | Medium-term choice |
| 5–30 minutes | Long-term goal |
| > 30 minutes | Potential wall, depending on game design |

These are **not mandatory targets**. A generator producing DPS, crafting ingredients, or other non-currency output needs an exchange-rate or opportunity-cost model before currency payback is meaningful.

Evaluate both **marginal income per cost** (`deltaP/C`) and absolute impact (`deltaP`). The highest ratio may still feel irrelevant if its output is negligible compared with current total income. Compare purchase strategies that favor ROI, milestones, unlocks, and bulk buying.

## 6. Milestones and generator relevance

| Example ownership threshold | Example bonus |
|---:|---|
| 10 | x2 production |
| 25 | x2 production |
| 50 | x3 production |
| 100 | x5 production |
| 250 | x10 production |

Milestone bonuses are sample design values. Define whether they stack or replace earlier bonuses. Trigger once per threshold; do not duplicate rewards after loading. Simulate whether older generators regain relevance around milestone thresholds instead of letting the newest generator dominate permanently.

## 7. Alternative growth models

| Model | Resource relationship | Key balance issue |
|---|---|---|
| Direct | Each generator produces primary currency | Costs eventually outrun production |
| Exchange | Generators produce DPS/energy converted to currency | Exchange bottlenecks and enemy scaling |
| Chained | Higher tiers create lower-tier generators | Purchased vs generated counts; tier relevance |
| Hybrid | Mix of direct, chained, and conversions | Feedback loops and runaway scaling |

### Chained generators

An idealized continuous unit-rate chain with one top-tier generator and n integration stages produces a lower-tier cumulative quantity proportional to:

\[ G_n(t)=t^n/n! \]

This result assumes constant unit coefficients, zero initial lower-tier stocks, and continuous generation. Real games with purchases, discrete ticks, caps, or multipliers require their own model. If generated units are free, define whether their count affects **purchase prices**; tracking `purchased` separately from `owned_total` often prevents runaway pricing. Define whether generated units count toward milestones.

Do not permit accidental circular production references unless an explicitly analyzed feedback system is intended.

## 8. Prestige models and reset mathematics

| Basis | Typical incentive | Exploit or balance risk |
|---|---|---|
| Lifetime earnings | Progress accumulates across resets | Repeated short resets can remain rewarding |
| Maximum earnings | Beat the prior record | No reward for repeating the same peak |
| Current-run earnings | Each run independently earns prestige | Optimal shallow-run farming |
| Upgrades purchased | Rewards generator investment | Purchase loops or cheap-upgrade exploits |

A configurable **illustrative** entitlement curve is:

\[ P(E)=(E/K)^\alpha \]

with **E >= 0**, **K > 0**, and **0 < alpha <= 1**. Define the earnings statistic E and when rounding occurs.

For **cumulative lifetime/record entitlement**, a safe incremental grant is:

\[ \Delta P=\max(0,\lfloor P(E)\rfloor-P_{already\_awarded}) \]

For **per-run rewards**, compute the run's award directly; do not subtract historical grants unless that is an explicit rule.

| Example exponent alpha | Interpretation |
|---:|---|
| 0.14 | Very strong diminishing returns |
| 1/3 | Cube-root-like progression |
| 0.50 | Square-root-like progression |
| 0.75 | Faster reward growth |

### Prestige test requirements

- Define temporary state, persistent state, reset order, and reward eligibility.
- Test repeated identical runs, deeper runs, immediate retreat, defeat, reload during reset, and multiple reset clicks.
- Compare **prestige currency per hour**, not just currency per run.
- Ensure rewards are granted once and persistence survives reload.
- Simulate how permanent upgrades accelerate later runs without making the first phase trivial forever.
- Distinguish lifetime-entitlement models from independent per-run awards; they create different reset incentives.

## 9. Offline progression and time integrity

A basic capped approximation:

\[ t_{credited}=\min(\max(0,t_{now}-t_{last}),t_{cap}) \]
\[ reward=P_{offline}\,t_{credited} \]

Use this shortcut **only** if production and relevant state remain constant offline. For timed generators, changing buffs, expiring effects, or chained economies, use bounded deterministic simulation or an analytic solution. Define whether offline production is reduced and whether unlocks or milestones can trigger offline.

Safeguards: cap long absences, reject negative elapsed time, handle implausible clock jumps conservatively, record the last credited timestamp atomically with rewards, and prevent double collection. Client-side clocks are not tamper-proof; for competitive economies, consider server authority.

## 10. Large numbers and precision

- Decide when to use standard floating-point, arbitrary-precision decimal, or a mantissa/exponent representation.
- Keep the internal value separate from formatted UI text (`1.23M`, `4.56e12`, etc.).
- Define rounding at purchases, production ticks, and prestige grants.
- Use numerically stable forms such as `log1p` and `expm1` for expressions close to zero where supported.
- Guard division by zero, invalid logs, overflow, underflow, and non-finite results.
- Never use formatted or rounded display values as authoritative economic state.

## 11. Simulation and balancing protocol

Before calling an economy balanced, simulate at least these distinct strategies:

| Strategy | Decision rule | What it exposes |
|---|---|---|
| Cheapest | Buy cheapest affordable | Early affordability and spam |
| Best marginal ROI | Maximize delta production / cost | Mathematical efficiency |
| Milestone seeker | Buy toward next multiplier | Threshold dominance |
| Highest-tier first | Favor newest unlocked generator | Obsolete lower tiers |
| Bulk buyer | Buy in fixed batches | Realistic player friction |
| Early prestiger | Reset at first eligibility | Shallow-run exploits |
| Deep prestiger | Delay reset for a larger award | Progression walls |
| Idle/offline | Limited interactions, capped absence | Accessibility and offline balance |

Record: time to first purchase, each generator unlock, each milestone, first prestige, total earnings, purchases, relative production by tier, longest forced wait, resets per hour, prestige per hour, and number of meaningful choices. Include seed and initial state for reproducibility.

**Do not optimize only for a single greedy strategy.** Compare plausible human behavior, including bulk buying and delayed decisions. A mathematical optimum is not necessarily enjoyable.

## 12. Implementation contracts and regression checks

| Contract | Test |
|---|---|
| Frame independence | Same elapsed time yields equivalent earnings at different FPS |
| Purchase atomicity | Cost deducted and ownership increased exactly once |
| Bulk equivalence | Sequential and bulk totals match under fixed pricing |
| Deterministic saves | Save/load preserves balances, ownership, upgrades, timestamps |
| Milestone idempotence | Reload does not award a milestone twice |
| Prestige idempotence | Repeated click/reload cannot double grant |
| Offline idempotence | Collecting twice without new elapsed time adds nothing |
| Invalid inputs | Negative, NaN, infinite, and out-of-range values rejected |
| Economic integrity | No negative balances or unauthorized currency creation |
| Long-run stability | Large values remain finite or use supported large-number representation |

For every balance change, record the prior parameter, proposed parameter, expected effect, simulated result, and manual-play outcome. Do not silently rewrite economy formulas to make tests pass.

## 13. Worked miniature example (illustrative)

A mining clicker has one Miner with **b=10**, **r=1.1**, **p=1 currency/s**, and no bonuses. With **k=0** purchased, the next Miner costs **10**. After purchasing one, the next costs **11**. Two Miners produce **2 currency/s**. Buying the first two together costs **21**, matching the sum of sequential prices. At 2 currency/s, a hypothetical upgrade costing 20 that adds 1 currency/s has a **20-second simple payback**, assuming no other changes.

This example is arithmetic illustration only. It does not establish good pacing, a full economy, or a production-ready balance.

## 14. AI assistant checklist

Before implementation:
- [ ] Identify the game's currencies, generator graph, growth model, and reset rules.
- [ ] Document formulas, parameter ranges, units, and rounding behavior.
- [ ] Mark all sample values as provisional until approved or tested.
- [ ] Identify state persisted across sessions and resets.

During implementation:
- [ ] Keep economic logic deterministic and frame-independent.
- [ ] Validate inputs and cross-references.
- [ ] Separate tuning data from logic when appropriate.
- [ ] Implement exact purchase, milestone, prestige, and offline contracts.

Before declaring completion:
- [ ] Run mathematical unit tests and strategy simulations.
- [ ] Inspect exploit paths and progression walls.
- [ ] Test save/reload, offline time, and very large values.
- [ ] Compare simulated pacing against manual play.
- [ ] Report actual results, unverified assumptions, and unresolved trade-offs.

## 15. Source references and attribution

This document is an **original technical synthesis** with illustrative examples, informed by Anthony Pecorella's series:

1. Anthony Pecorella, *The Math of Idle Games, Part I* (Game Developer, October 13, 2016): geometric costs, direct production, generator optimization, milestones, bulk-purchase formulas. https://www.gamedeveloper.com/design/the-math-of-idle-games-part-i
2. Anthony Pecorella, *The Math of Idle Games, Part II* (Game Developer, December 14, 2016): chained/derivative generators, tier interaction, purchased-versus-generated distinctions. https://www.gamedeveloper.com/game-platforms/the-math-of-idle-games-part-ii
3. Anthony Pecorella, *The Math of Idle Games, Part III* (Game Developer, February 1, 2017): prestige entitlement models, lifetime versus run-based resets, reset pacing. https://www.gamedeveloper.com/design/the-math-of-idle-games-part-iii

The original articles contain additional examples and graphs; consult them for deeper background. This reference is not a reproduction of their full text.
