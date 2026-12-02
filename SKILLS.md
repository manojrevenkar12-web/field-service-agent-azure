# SKILLS.md

Repeatable tasks in this repository.

## Add a machine family
1. Add the model, revisions and faults to `config/fleet.yaml` (codes, log signature, photo signs, parts per revision, safety, hours,
   frequency). Share at least one error code between faults.
2. `pytest -q tests/test_world.py tests/test_tools.py`; check `candidates()` returns every cause for each code.
3. Run `fsa dev`. Do not rerun the held-out seeds; a config change after the lock needs an ADR.

## Add a design or an ablation
1. Add an `Options` flag in `src/fsa/agent/case.py` or a function in `src/fsa/lab/designs.py`, and register it in `DESIGNS`.
2. Add a label in `src/fsa/lab/report.py`.
3. Add an assertion in `tests/test_lab.py` on the metric it should move.

## Connect a real Azure OpenAI deployment
1. Deploy `infra/bicep/main.bicep`; note `openaiPrimaryEndpoint` and `agentClientId`.
2. Build `LiveReader(AzureOpenAI(endpoint, "fast", token=wi.provider("openai")), AzureOpenAI(endpoint, "main-ptu", token=...))`.
3. Route through `Gateway([...])` with the PTU, pay-as-you-go and second-region clients (`max_retries=0` so 429 spills over).

## Load the manuals into Azure AI Search
1. Create the index with fields `id, model, kind, status, fault, causes, parts, safety, text, embedding` and a semantic configuration
   named `manuals-semantic`.
2. `AzureSearch(endpoint, "manuals", token=wi.provider("search")).upload([...])` from `fsa.world.manuals.passages()` or real manuals.
3. Query with `odata_filter(model, current_only=True, kind=...)`, the same filters the experiment uses.

## Refresh the README and dashboard after a held-out run
`fsa report && fsa snapshot`, then `cd ui && npm run build` and retake `docs/dashboard.png`.
