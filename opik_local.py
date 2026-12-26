"""Optional SDK adapter for a local Opik server and Ollama judge."""

import argparse
import os
from pathlib import Path

from crm import lookup, trace
from repair import verify, version


def run_suite(opik, client, plan):
    @opik.track(name="crm_lookup", type="tool")
    def tool(principal, stage):
        return lookup(principal, stage)

    @opik.track(name="crm_agent_v2")
    def agent(request):
        return trace(request, plan["candidate"], tool=tool)["output"]

    def task(data):
        # The judge gets the reference list. The agent only gets the request.
        return {"input": data, "output": agent(data["input"])}

    suite = client.get_or_create_test_suite(
        name="crm-agent-v2-" + version(plan)[:12],
        project_name="crm-regressions",
        global_assertions=plan["assertions"],
    )
    if suite.get_global_assertions() != plan["assertions"]:
        raise ValueError("Existing suite has different assertions.")
    suite.insert([{"data": case} for case in plan["cases"]])
    return opik.run_tests(
        test_suite=suite, task=task, model="ollama_chat/llama3.2",
        worker_threads=1, scoring_tool_strategy="never", generate_report=False,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("runs"))
    parser.add_argument("--run-local", action="store_true", required=True,
                        help="Write synthetic cases and traces to local Opik and run local inference")
    plan = verify(parser.parse_args().root)
    os.environ.update(
        OPIK_URL_OVERRIDE="http://localhost:5173/api/",
        OPIK_PROJECT_NAME="crm-regressions",
        OPIK_ANALYTICS_ENABLE="false",
        OPIK_SENTRY_ENABLE="false",
        OLLAMA_API_BASE="http://127.0.0.1:11434",
        LITELLM_LOCAL_MODEL_COST_MAP="True",
    )
    import opik

    result = run_suite(opik, opik.Opik(), plan)
    print(f"Judge passed {result.items_passed}/{result.items_total} items.")
    if result.items_total != len(plan["cases"]) or not result.all_items_passed:
        raise SystemExit(1)
