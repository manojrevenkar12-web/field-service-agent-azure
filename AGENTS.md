# AGENTS.md

Instructions for anyone (person or coding agent) changing this repository.

## Invariants

1. **The model reads, code decides.** Model output is mapped onto fixed label lists (`SIGNATURES`, `PHOTO_SIGNS`) and anything else
   is dropped. Diagnosis, part numbers, safety steps and certifications are computed in `src/fsa/agent/tools.py`. Never let generated
   text become a part number or a safety step.
2. **Safety steps come from the procedure passage**, never from a model answer. `no_safety_rules` exists only as an ablation.
3. **Parts are read for the machine's hardware revision**, from current documents only. Superseded bulletins stay in the index but
   are filtered out of agent queries.
4. **Below `engine.diagnosis.min_confidence` a person decides.** In the service the work order waits (`awaiting_expert`).
5. **Every tunable lives in `config/`.** Code reads it through `fsa.core.settings`. No magic numbers in code.
6. **Same luck for every design.** Randomness comes from `fsa.core.rng.rng(*keys)` keyed by case id and purpose, never by call order.
7. **Held-out seeds run once.** `fsa heldout` refuses to run when `results/heldout.lock.json` exists. Tune on dev seeds only.
   Changing `config/` after the lock fails CI; that is intended. If an assumption must change, say so in an ADR and in the README.
8. **Reports are generated.** Never edit the README between the results markers or `ui/public/snapshot.json` by hand.
9. **No keys in pods.** Azure access uses workload identity (`fsa.azure.identity`); local auth is off on OpenAI and Service Bus.

## Commands

```bash
pip install -e ".[dev]"
ruff check src tests scripts && ruff format --check src tests scripts
mypy
pytest -q
fsa dev | fsa heldout | fsa report | fsa snapshot | fsa serve | fsa worker
python scripts/lock.py --check
cd ui && npm ci && npm test && npm run build
bicep build infra/bicep/main.bicep && bicep lint infra/bicep/main.bicep
kubeconform -strict -summary -ignore-missing-schemas deploy/k8s/*.yaml
```

## Conventions

- Python 3.12+, type hints everywhere, `mypy` clean, `ruff` formatted (line length 140).
- Tests next to behaviour: a new tool gets a unit test; a new design gets a lab assertion on the metric it should move.
- Azure clients take an `httpx` transport so tests use `httpx.MockTransport`; no test touches the network.
- UI: feature folders under `ui/src/features`, theme tokens in `ui/src/theme/theme.css`, loading, error and empty states on every
  view, Framer Motion for the one entrance and for changes the user causes; respect reduced motion.
- Commits: one change per commit, message says why.
