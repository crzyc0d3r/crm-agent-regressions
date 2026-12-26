# CRM agent regressions

A CRM lookup finds two open deals for the north team. The response says only `Matches: 2`. This exercise follows that failure from a tool trace to a reviewed configuration change and a replayable test suite. It checks both what the agent omitted and what it should never have seen.

The core uses an in-memory SQLite database, deterministic response formatting and exact checks. All accounts, amounts and access grants are synthetic. A fixture supplies a trusted principal. In an application, derive that identity from the authenticated session. The SQL query joins each deal to the principal's grants and never selects private notes.

## Run the exercise

Python 3.10 or newer is sufficient. Run these commands from this folder.

```sh
python -m unittest -v
python repair.py diagnose
```

Three of five requests fail the detail check, while all five pass the access check. Read `runs/proposal.json` to compare the lookup span with the response span. The proposed diff changes only `mode` from `count` to `details`. To approve that exact proposal, replace `DIGEST` below with the 64 characters printed by diagnosis.

```sh
python repair.py approve DIGEST
python repair.py verify
```

For the north team's open deals the repaired answer should be

```text
D01 | Cedar | USD 4200
D02 | Orbit | USD 7800
```

The south team sees only Reef for that query. An unknown principal receives `No accessible deals.` The check rejects extra fields and out-of-scope tool rows even when the final text appears correct.

Pass `--root PATH` to each command to choose a separate run directory. Use one writer per directory. Inspect the version under `runs/blueprints/` for the five input fixtures, original failure indices, approved diff, both sets of traces and individual checks. Only a successful replay advances the local `runs/staging` pointer. Running `verify` again checks the saved version and executes the locked inputs against the current implementation. The digest identifies a reviewed change and detects accidental edits. It provides no user authentication.

## Code map

| File | Responsibility |
|---|---|
| `crm.py` | Seeds the synthetic database, retrieves permitted fields, formats answers and captures spans. |
| `cases.py` | Holds the two natural-language assertions, independent expected rows and exact local checks. |
| `repair.py` | Diagnoses count-only replies, checks approval, replays every request and versions the verified configuration and tests together. |
| `opik_local.py` | Connects the approved cases to optional native tracing and a local model judge. |
| `test_crm.py` | Tests data visibility, diagnosis, failed repairs, version checks and later regressions. |
| `requirements.txt`, `requirements-opik.txt` | Document the core runtime and pin the optional SDK. |
| `.gitignore` | Keeps generated runs, databases and environments out of source control. |

```mermaid
flowchart LR
    A[Five CRM requests] --> B[SQLite lookup with grants]
    B --> C[Response and tool spans]
    C --> D{Missing details only?}
    D -->|Yes| E[Review proposed diff]
    D -->|Access issue| F[Stop]
    E -->|Approve digest| G[Replay all five requests]
    G -->|Any failure| F
    G -->|All pass| H[Versioned local blueprint]
    H --> I[Local staging pointer]
    I --> J[Verify locked cases]
    J -. Optional .-> K[Opik and Ollama]
```

## Optional Opik integration

The local diagnosis uses a rule and the staging pointer is a file. The optional path uses the [Opik Python SDK](https://github.com/comet-ml/opik/tree/main/sdks/python) for nested `@opik.track` calls and [Test Suites](https://www.comet.com/docs/opik/evaluation/advanced/building-test-suites). The judge receives each allowed list as reference data. The agent receives only the principal and requested stage.

After verification, use an isolated environment with an existing [self-hosted Opik](https://github.com/comet-ml/opik) at `http://localhost:5173` and Ollama serving `llama3.2` at `http://127.0.0.1:11434`. Use a clean local configuration without hosted credentials. The following opt-in command writes a version-specific suite, synthetic traces and experiment results to that local instance and runs local inference.

```sh
python -m pip install -r requirements-opik.txt
python opik_local.py --run-local
```

The adapter calls `get_or_create_test_suite`, checks its assertions, inserts five cases and calls `opik.run_tests`. It returns a failing exit code for unexpected item counts or a failed judgment. Model judgments can vary and never change the staging pointer.
