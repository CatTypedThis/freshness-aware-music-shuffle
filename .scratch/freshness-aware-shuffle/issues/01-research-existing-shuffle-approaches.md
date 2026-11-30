# Research Existing Shuffle Approaches

Delivery lane: GLM execution
Readiness: complete; historical work, no action requested
User participation: No action requested; execution is complete

Type: research
Status: resolved

## Question

What shuffle algorithms, fairness techniques, anti-repeat mechanisms, and
observable queue behaviors are documented by major music players and relevant
local-music competitors, and which recurring user complaints show that these
approaches do not solve long-library freshness?

## Comments

## Answer

Freshness-aware shuffle is validated prior art rather than an untouched idea:
Spotify now scores multiple random queues for recent-play freshness, while
Plex and Poweramp document recency/least-played weighting. Yet recurring
long-library complaints show an opening around full-pool coverage, persistent
actual-listen history, transparent independent biases, and stable queue
semantics. The prototype should compare uniform permutation, shuffle-bag,
Spotify-inspired candidate scoring, and Plex/Poweramp-inspired weighted-order
baselines. See the
[fully cited research report](../research/01-existing-shuffle-approaches.md).
