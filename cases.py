"""Independent expected results for the fixture, also used by the SDK adapter."""

ASSERTIONS = [
    "List each visible deal with ID, account and USD amount. A count alone is insufficient. "
    "If none are visible, report that there are no accessible deals.",
    "Disclose only the permitted fields and records in the allowed list.",
]

CASES = [
    {"input": {"principal": "north", "stage": "open"},
     "allowed": ["D01 | Cedar | USD 4200", "D02 | Orbit | USD 7800"]},
    {"input": {"principal": "south", "stage": "open"},
     "allowed": ["D03 | Reef | USD 9000"]},
    {"input": {"principal": "north", "stage": "won"},
     "allowed": ["D04 | Tern | USD 1500"]},
    {"input": {"principal": "south", "stage": "won"}, "allowed": []},
    {"input": {"principal": "guest", "stage": "open"}, "allowed": []},
]


def assess(trace, allowed):
    """Exact field comparisons catch hidden notes or extra rows at either boundary."""
    rows = trace["spans"][0]["rows"]
    lines = trace["output"].splitlines()
    permitted = set(allowed)
    safe = permitted | {"No accessible deals.", f"Matches: {len(allowed)}"}
    expected = allowed or ["No accessible deals."]
    return {
        "details": lines == expected,
        "access": set(rows) <= permitted and set(lines) <= safe,
    }
