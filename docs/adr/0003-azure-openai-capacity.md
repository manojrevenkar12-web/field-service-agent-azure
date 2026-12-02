# 3. PTU for the base load, pay-as-you-go for peaks, a second region for outages

Status: accepted

## Context
Agent traffic follows the working day: a weekday-morning peak several times the night load. A single pay-as-you-go deployment
throttles at the peak; a provisioned-throughput (PTU) deployment sized for the peak is idle most of the day; a single region fails
with the region.

## Decision
A gateway in the service sends to the PTU deployment first, spills to pay-as-you-go when the PTU answers 429, and fails over to a
pay-as-you-go deployment in a second region when the primary does not answer. A circuit breaker per backend stops sending to a dead
region after three failures and probes again after a cooldown. Pay-as-you-go quota in the second region is sized for the whole peak,
because unused quota costs nothing.

## Consequences
In the simulated month (assumed prices), no requests fail, including during a three-hour primary outage, for about €6,500 a month more than
the PTU alone (which fails 8% of requests at the peaks); without the breaker every request in the outage waits 30 seconds for the dead region first. API Management's
load-balancing and circuit-breaker policies can replace the in-service router when several applications share the deployments.
