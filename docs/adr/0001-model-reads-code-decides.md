# 1. The model reads, code decides

Status: accepted

## Context
A chat assistant over the manuals reads the ticket and answers with a cause, a part and safety steps. In the experiment it picks the
wrong part for one machine in two and leaves a safety step out of one work order in five, because the ticket does not say the
hardware revision and the answer is generated text.

## Decision
The model only turns the ticket and the photo into labels from fixed lists. Code reads the sensor log, gathers the candidate causes
from the troubleshooting passages for the error codes, weighs the evidence, reads the part table for the machine's revision and takes
the safety classes from the procedure.

## Consequences
Wrong parts and missing safety steps fall sharply (see the README). The agent cannot handle a cause the manuals do not list; it hands
those to an expert. Adding a new kind of evidence means adding a label and a weight, not a prompt.
