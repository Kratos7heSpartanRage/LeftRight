"""End-to-end smoke test for any deployment (standard library only).

Usage: python smoke.py https://your-service [workspace-key]
"""

import json
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1].rstrip("/")
KEY = sys.argv[2] if len(sys.argv) > 2 else ""
BRIEF = "Launching a premium sunscreen for college students in India. Budget ₹10 lakh."


def call(method, path, body=None):
    request = urllib.request.Request(  # noqa: S310
        BASE + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", "X-Demo-Workspace-Key": KEY},
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        sys.exit(f"FAIL {method} {path}: {exc.code} {exc.read().decode()[:500]}")
    print(f"ok   {method:4} {path[:60]:60} {(time.perf_counter() - start) * 1000:7.0f} ms")
    return data


with urllib.request.urlopen(BASE + "/", timeout=90) as page:  # noqa: S310  # May wake the host.
    if b'id="root"' not in page.read():
        sys.exit("FAIL GET /: the website is not being served")
print("ok   website is served")
call("GET", "/health")
print("    ", call("GET", "/ready"))
campaign = call("POST", "/api/v1/campaigns/parse", {"brief": BRIEF})
plan = call("POST", f"/api/v1/campaigns/{campaign['campaign_id']}/plans", {})
call("GET", f"/api/v1/plans/{plan['plan_id']}")
excluded = plan["exclusions"][0]["creator_id"]
call("GET", f"/api/v1/plans/{plan['plan_id']}/explain/{excluded}")
child = call(
    "POST",
    f"/api/v1/plans/{plan['plan_id']}/revise",
    {"revision_prompt": "Cut the budget to ₹6 lakh"},
)
call("POST", "/api/v1/evaluations/baseline-compare", {"plan_id": plan["plan_id"]})
call("GET", "/api/v1/trends?category=beauty_skincare")

for p, budget in ((plan, 1_000_000), (child, 600_000)):
    if not 0 < p["summary"]["total_spend_inr"] <= budget:
        sys.exit(f"FAIL spend {p['summary']['total_spend_inr']} is outside budget {budget}")
print("SMOKE TEST PASSED")
