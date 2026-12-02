# 2. Unsure cases go to a remote expert before dispatch

Status: accepted

## Context
A wrong remote diagnosis is worse than none: the engineer drives out with the wrong part and the machine stays down for days.

## Decision
When the top cause has probability below `engine.diagnosis.min_confidence` (0.6), the case waits for a remote expert (about
20 minutes) before dispatch. In the service the work order is returned with status `awaiting_expert`.

## Consequences
About 2 expert minutes per case on average. Without the hand-off, first-time fix drops by about five points and wrong parts rise by
about 40% (README ablations). The threshold was set on the dev seeds; it is not tuned on held-out data.
