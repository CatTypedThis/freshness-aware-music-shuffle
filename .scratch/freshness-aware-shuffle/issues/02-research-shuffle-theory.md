# Research Shuffle Theory and Candidate Models

Delivery lane: GLM execution
Readiness: complete; historical work, no action requested
User participation: No action requested; execution is complete

Type: research
Status: resolved

## Question

Which established sampling, scheduling, recency, and fairness techniques can
generate a stable queue for 2,000+ tracks while balancing long-unheard coverage,
surprise, bounded preference boosts, and protection against recently listened
repeats?

## Comments

## Answer

No single weighted-shuffle formula can guarantee that unreached tracks stop
being buried: exact weighted sampling without replacement gives a stable,
duplicate-free queue but no finite starvation bound. The lead prototype
candidate should combine a persistent coverage deck that advances only on
actual listening, a protected quota in every early prefix, Gumbel/exponential
weighted ordering for surprise and capped favorites, and a simple
artist/album-spacing reranker. Compare it against fresh uniform, persistent
bag, oldest-first, and weights-only baselines, measuring prefix freshness,
coverage completion, recent-repeat violations, tail waiting time, normalized
exposure fairness, favorite lift, diversity, and real-session ratings.

Full report: [Shuffle Theory for a Freshness-Aware Stable Queue](../research/02-shuffle-theory.md)
