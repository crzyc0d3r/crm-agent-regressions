"""A local, approval-gated replay workflow for CRM responses."""

import argparse
import difflib
import hashlib
import json
import re
from pathlib import Path

from cases import ASSERTIONS, CASES, assess
from crm import trace


def encode(data):
    return json.dumps(data, sort_keys=True, indent=2) + "\n"


def version(data):
    return hashlib.sha256(encode(data).encode()).hexdigest()


def run_cases(cases, config):
    attempts = []
    for case in cases:
        event = trace(case["input"], config)
        attempts.append({"trace": event, "checks": assess(event, case["allowed"])})
    return attempts


def proposal():
    current = {"mode": "count"}
    original = run_cases(CASES, current)
    failures = []
    for i, attempt in enumerate(original):
        if not attempt["checks"]["access"]:
            raise ValueError("Access issue. Refusing a presentation-only fix.")
        if attempt["checks"]["details"]:
            continue
        lookup, reply = attempt["trace"]["spans"]
        if lookup["rows"] != CASES[i]["allowed"] or reply["mode"] != "count":
            raise ValueError("Cannot isolate the failure to the response mode.")
        failures.append(i)
    if not failures:
        raise ValueError("No matching regression.")
    candidate = {"mode": "details"}
    diff = difflib.unified_diff(
        encode(current).splitlines(True), encode(candidate).splitlines(True),
        fromfile="config.json", tofile="candidate.json"
    )
    return {
        "reason": "The CRM tool returned permitted rows. The response step reduced them to a count.",
        "diff": "".join(diff),
        "original": original,
        "failed_indices": failures,
        "candidate": candidate,
        "cases": CASES,
        "assertions": ASSERTIONS,
    }


def diagnose(root):
    root.mkdir(parents=True, exist_ok=True)
    plan = proposal()
    (root / "proposal.json").write_text(encode(plan), encoding="utf-8")
    return plan


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def replay(cases, config):
    attempts = run_cases(cases, config)
    if not attempts or not all(all(a["checks"].values()) for a in attempts):
        raise ValueError("Regression detected. Staging unchanged.")
    return attempts


def approve(root, approval):
    plan = read(root / "proposal.json")
    if approval != version(plan) or plan != proposal():
        raise ValueError("Stale or unapproved proposal. Diagnose again.")
    # This run only changes an in-memory config. All cases must pass before staging.
    after = replay(plan["cases"], plan["candidate"])
    blueprint = {"schema": 2, "proposal": plan, "verified": after}
    key = version(blueprint)
    folder = root / "blueprints"
    folder.mkdir(exist_ok=True)
    target = folder / f"{key}.json"
    if not target.exists():
        with target.open("x", encoding="utf-8") as stream:
            stream.write(encode(blueprint))
    if read(target) != blueprint:
        raise ValueError("Stored blueprint changed. Staging unchanged.")
    pointer = root / "staging.next"
    pointer.write_text(key, encoding="utf-8")
    pointer.replace(root / "staging")
    return key


def verify(root):
    key = (root / "staging").read_text(encoding="utf-8")
    if not re.fullmatch("[0-9a-f]{64}", key):
        raise ValueError("Invalid staging pointer.")
    saved = read(root / "blueprints" / f"{key}.json")
    if version(saved) != key or saved["schema"] != 2:
        raise ValueError("Invalid blueprint.")
    plan = saved["proposal"]
    if replay(plan["cases"], plan["candidate"]) != saved["verified"]:
        raise ValueError("Trace changed since promotion.")
    return plan


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["diagnose", "approve", "verify"])
    parser.add_argument("digest", nargs="?")
    parser.add_argument("--root", type=Path, default=Path("runs"))
    args = parser.parse_args()
    try:
        if args.action == "diagnose":
            plan = diagnose(args.root)
            print(f"{len(plan['failed_indices'])}/{len(plan['cases'])} cases failed.")
            print(plan["reason"], plan["diff"], sep="\n")
            print("Proposal digest", version(plan))
        elif args.action == "approve":
            print("Staged blueprint", approve(args.root, args.digest))
        else:
            plan = verify(args.root)
            print(f"Verified {len(plan['cases'])} locked cases.")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
