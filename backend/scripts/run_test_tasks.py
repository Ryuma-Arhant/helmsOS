"""Run every HelmOS test task against a throwaway server and print PASS/FAIL per task.

Usage (from backend/):
    .venv/bin/python scripts/run_test_tasks.py            # offline: no model calls, empty Bedrock key
    .venv/bin/python scripts/run_test_tasks.py --live     # also runs real Bedrock Haiku tasks (needs the key in backend/.env)
    .venv/bin/python scripts/run_test_tasks.py --only T07 # run one task

The script starts its own uvicorn on a free port with a fresh temporary DATA_DIR, so it never touches
your real database or your running dev servers, and stops the server when it finishes.
Exit code is 0 only when every selected task passes.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parent.parent
TERMINAL = {"completed", "awaiting_approval", "failed", "cancelled"}


# --------------------------------------------------------------------------- server

def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_server(live: bool) -> tuple[subprocess.Popen, str, str]:
    data_dir = tempfile.mkdtemp(prefix="helmos-test-")
    port = free_port()
    env = {**os.environ, "DATA_DIR": data_dir, "DATABASE_URL": ""}
    if not live:
        env["AWS_BEARER_TOKEN_BEDROCK"] = ""
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}/api"
    for _ in range(60):
        try:
            if httpx.get(f"{base}/health", timeout=2).status_code == 200:
                return proc, base, data_dir
        except httpx.HTTPError:
            pass
        time.sleep(0.5)
    proc.kill()
    raise SystemExit("Server did not start within 30 s. Run uvicorn manually to see the error.")


# --------------------------------------------------------------------------- helpers

class Api:
    def __init__(self, base: str) -> None:
        self.base = base
        self.http = httpx.Client(base_url=base, timeout=120)

    def get(self, path: str, **kw): return self.http.get(path, **kw)
    def post(self, path: str, body=None, **kw): return self.http.post(path, json=body, **kw)
    def put(self, path: str, body=None): return self.http.put(path, json=body)
    def patch(self, path: str, body=None): return self.http.patch(path, json=body)
    def delete(self, path: str): return self.http.delete(path)

    def onboard(self, cash: float = 100_000, burn: float = 10_000) -> None:
        self.patch("/workspaces/active", {
            "name": "Test Co", "mission": "Ship a test product", "stage": "mvp",
            "current_objective": "Validate HelmOS", "cash_on_hand": cash, "monthly_burn": burn, "budget_total": cash,
        }).raise_for_status()

    def wait_run(self, run_id: int, timeout: float = 240) -> dict:
        end = time.time() + timeout
        while time.time() < end:
            run = self.get(f"/runs/{run_id}").json()
            if run["status"] in TERMINAL:
                return run
            time.sleep(0.5)
        raise AssertionError(f"run {run_id} still '{run['status']}' after {timeout}s")

    def stream_events(self, run_id: int, timeout: float = 60) -> list[str]:
        types: list[str] = []
        with httpx.stream("GET", f"{self.base}/runs/{run_id}/stream", timeout=timeout) as r:
            for line in r.iter_lines():
                if line.startswith("event:"):
                    types.append(line.split(":", 1)[1].strip())
        return types

    def approval(self, payload: dict, action_type: str = "approve_expense", category: str = "expense") -> int:
        r = self.post("/approvals", {"title": "Test approval", "description": "test", "category": category,
                                     "action_type": action_type, "action_payload": payload})
        assert r.status_code in (200, 201), f"create approval -> {r.status_code} {r.text[:200]}"
        return r.json()["id"]

    def cash(self) -> float:
        return self.get("/workspaces/active").json()["cash_on_hand"]


def expect(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


# --------------------------------------------------------------------------- tasks
# Each task: (id, what it proves, function). Tasks run in order and may build on earlier state.

def t01(api: Api):
    h = api.get("/health").json()
    expect(h["status"] == "ok", f"health status {h['status']}")
    expect(h["ai_provider"] == "bedrock", f"default provider is {h['ai_provider']}, want bedrock")
    return f"provider={h['ai_provider']} model={h['ai_model']}"


def t02(api: Api):
    d = api.get("/dashboard").json()
    ws = d["workspace"]
    expect(ws["is_configured"] is False, "fresh workspace should be unconfigured")
    expect(ws["name"] == "" and ws["mission"] == "", f"demo data present: name={ws['name']!r}")
    for path in ("/tasks", "/approvals", "/runs"):
        expect(api.get(path).json() == [], f"{path} not empty on a fresh install")
    return "empty workspace, no tasks/approvals/runs"


def t03(api: Api):
    api.onboard()
    ws = api.get("/workspaces/active").json()
    expect(ws["is_configured"] is True, "onboarding did not set is_configured")
    return f"configured as {ws['name']!r}"


def t04(api: Api):
    r = api.put("/providers/bedrock", {"model": "anthropic.claude-opus-4-1"})
    expect(r.status_code == 400, f"Opus on Bedrock -> {r.status_code}, want 400")
    r = api.put("/providers/bedrock", {"model": "anthropic.claude-haiku-5-5"})
    expect(r.status_code == 200, f"Haiku on Bedrock -> {r.status_code}, want 200")
    return "Opus 400, Haiku 200"


def t05(api: Api):
    codes = {}
    for key, bad in (("anthropic", "claude-opus-4-1"), ("openai", "gpt-4o"), ("gemini", "gemini-2.5-pro")):
        codes[key] = api.put(f"/providers/{key}", {"model": bad}).status_code
    expect(all(c == 400 for c in codes.values()), f"high-tier accepted: {codes}")
    return f"rejected {codes}"


def t06(api: Api):
    bad = api.put("/providers/bedrock", {"region": "evil.example.com/x?"}).status_code
    good = api.put("/providers/bedrock", {"region": "us-east-1"}).status_code
    expect(bad == 400 and good == 200, f"bad region {bad} (want 400), good region {good} (want 200)")
    return "invalid region 400, us-east-1 200"


def t07(api: Api):
    r = api.post("/runs", {"objective": "Review our runway and burn", "workflow_name": "financial_runway_review"})
    expect(r.status_code == 201, f"start run -> {r.status_code} {r.text[:200]}")
    run = api.wait_run(r.json()["id"])
    expect(run["status"] == "failed", f"run without key ended {run['status']}, want failed")
    expect("configuration_error" in (run.get("error_message") or ""), f"error: {run.get('error_message')!r}")
    expect(run["provider_used"] == "bedrock", f"silent fallback to {run['provider_used']}")
    api.state["failed_run"] = run["id"]
    return "failed with configuration_error, no fallback"


def t08(api: Api):
    r = api.post(f"/runs/{api.state['failed_run']}/retry-fallback")
    expect(r.status_code in (200, 201), f"retry-fallback -> {r.status_code} {r.text[:200]}")
    run = api.wait_run(r.json()["id"])
    expect(run["status"] in ("completed", "awaiting_approval"), f"fallback run ended {run['status']}")
    expect(run["provider_used"] == "local-rule-engine", f"fallback used {run['provider_used']}")
    api.state["done_run"] = run["id"]
    return f"local engine run {run['status']}"


def t09(api: Api):
    types = api.stream_events(api.state["done_run"])
    terminal = [t for t in types if t in ("run_completed", "run_failed", "run_cancelled")]
    expect(len(terminal) == 1, f"terminal events {terminal}, want exactly one")
    expect(types and types[-1] == terminal[0], "stream did not end on its terminal event")
    return f"{len(types)} events, one terminal ({terminal[0]}), stream closed"


def t10(api: Api):
    ceo = next(a for a in api.get("/agents").json() if a["key"] == "ceo")
    expect(ceo["status"] != "busy", f"CEO agent still {ceo['status']} after run")
    return f"ceo status={ceo['status']}"


def t11(api: Api):
    wf = api.get("/workflows").json()
    keys = [w["key"] for w in wf]
    expect(len(keys) >= 1 and "ceo_session" in keys, f"workflows {keys}")
    return f"workflows {keys}"


def t12(api: Api):
    before = api.cash()
    aid = api.approval({"amount": 1000})
    r = api.post(f"/approvals/{aid}/execute")
    expect(r.status_code == 403, f"execute before approval -> {r.status_code}, want 403")
    r = api.post(f"/approvals/{aid}/decide", {"decision": "approved"})
    expect(r.status_code == 200, f"approve -> {r.status_code} {r.text[:200]}")
    expect(r.json()["execution_status"] == "executed", f"execution_status {r.json()['execution_status']}")
    again = api.post(f"/approvals/{aid}/execute").json()
    expect(again.get("already_executed") is True, f"second execute: {again}")
    expect(abs(api.cash() - (before - 1000)) < 0.01, f"cash {before} -> {api.cash()}, want one deduction of 1000")
    return f"403 before approval, deducted once ({before} -> {api.cash()})"


def t13(api: Api):
    codes = {}
    for label, payload in (("abc", {"amount": "abc"}), ("inf", {"amount": "1e999"}), ("negative", {"amount": -5}),
                           ("overdraft", {"amount": 10_000_000})):
        aid = api.approval(payload)
        codes[label] = api.post(f"/approvals/{aid}/decide", {"decision": "approved"}).status_code
    expect(all(c == 422 for c in codes.values()), f"bad amounts: {codes}, want all 422")
    return f"all rejected {codes}"


def t14(api: Api):
    before = api.cash()
    aid = api.approval({"amount": 100})
    with concurrent.futures.ThreadPoolExecutor(6) as pool:
        codes = list(pool.map(lambda _: httpx.post(f"{api.base}/approvals/{aid}/decide",
                                                   json={"decision": "approved"}, timeout=60).status_code, range(6)))
    expect(codes.count(200) == 1, f"concurrent decides {codes}, want exactly one 200")
    expect(abs(api.cash() - (before - 100)) < 0.01, f"cash {before} -> {api.cash()}, want one deduction")
    return f"codes {sorted(codes)}, one deduction"


def t15(api: Api):
    base = api.get("/dashboard").json()["metrics"]["pending_approvals"]
    aid = api.approval({"amount": 10})
    r = api.post(f"/approvals/{aid}/decide", {"decision": "changes_requested", "reviewer_note": "smaller"})
    expect(r.status_code == 200, f"changes_requested -> {r.status_code}")
    now = api.get("/dashboard").json()["metrics"]["pending_approvals"]
    expect(now == base + 1, f"pending_approvals {base} -> {now}, changes_requested must count")
    r = api.post(f"/approvals/{aid}/decide", {"decision": "approved", "modified_payload": {"amount": 5}})
    expect(r.status_code == 200 and r.json()["action_payload"] == {"amount": 5}, f"payload not replaced: {r.text[:200]}")
    return "changes_requested counted as pending; modified payload replaced"


def t16(api: Api):
    api.patch("/workspaces/active", {"monthly_burn": 0}).raise_for_status()
    m = api.get("/dashboard").json()["metrics"]
    expect(m.get("runway_months") is None, f"runway at zero burn = {m.get('runway_months')}, want null (infinity)")
    api.patch("/workspaces/active", {"monthly_burn": 10_000}).raise_for_status()
    m = api.get("/dashboard").json()["metrics"]
    expect(isinstance(m.get("runway_months"), (int, float)), f"runway with burn = {m.get('runway_months')}")
    return f"null at zero burn, {m['runway_months']} months at 10k burn"


def t17(api: Api):
    made = [api.post("/tasks", {"title": f"Task {i}", "assigned_agent": "engineering"}).json() for i in range(2)]
    api.delete(f"/tasks/{made[0]['id']}").raise_for_status()
    third = api.post("/tasks", {"title": "Task 3", "assigned_agent": "engineering"}).json()
    codes = [t["code"] for t in api.get("/tasks").json()]
    expect(len(codes) == len(set(codes)), f"duplicate task codes {codes}")
    return f"codes after delete {sorted(codes)} (new {third['code']})"


def t18(api: Api):
    r = api.patch("/settings/execution", {"max_agent_calls_per_run": 5, "expense_approval_threshold_usd": 750})
    expect(r.status_code == 200, f"patch execution -> {r.status_code} {r.text[:200]}")
    s = api.get("/settings/system").json()
    expect(s["expense_approval_threshold_usd"] == 750, f"threshold {s['expense_approval_threshold_usd']}")
    bad = api.patch("/settings/execution", {"max_agent_calls_per_run": 0}).status_code
    expect(bad == 422, f"invalid limit -> {bad}, want 422")
    return "limits saved, invalid value 422"


def t19(api: Api):
    codes = [api.get("/vault/file", params={"path": p}).status_code for p in ("../../../etc/passwd", "..\\..\\x")]
    expect(all(c in (400, 403, 404) for c in codes) and 200 not in codes, f"traversal codes {codes}")
    ok = api.get("/vault/file", params={"path": "COMPANY_STATE.md"}).status_code
    expect(ok == 200, f"COMPANY_STATE.md -> {ok}")
    return f"traversal blocked {codes}, vault readable"


def t20(api: Api):
    r = api.get("/reports")
    expect(r.status_code == 200, f"reports -> {r.status_code}")
    return f"reports keys {sorted(r.json())[:6]}"


def live01(api: Api):
    out = subprocess.run([sys.executable, "scripts/bedrock_smoke.py"], cwd=BACKEND, capture_output=True, text=True, timeout=180)
    expect(out.returncode == 0, f"smoke failed: {(out.stdout + out.stderr)[-400:]}")
    return out.stdout.strip().splitlines()[-1][:160] if out.stdout.strip() else "ok"


def live02(api: Api):
    api.put("/providers/bedrock", {"activate": True}).raise_for_status()
    r = api.post("/runs", {"objective": "Give a 2-week plan to reach our first 10 paying customers", "workflow_name": "ceo_session"})
    expect(r.status_code == 201, f"start live run -> {r.status_code} {r.text[:200]}")
    run = api.wait_run(r.json()["id"], timeout=300)
    expect(run["status"] in ("completed", "awaiting_approval"), f"live run {run['status']}: {run.get('error_message')}")
    expect(run["provider_used"] == "bedrock" and "haiku" in run["model_used"], f"ran on {run['provider_used']} {run['model_used']}")
    return f"live Bedrock run {run['status']} on {run['model_used']}"


TASKS: list[tuple[str, str, Callable[[Api], str]]] = [
    ("T01", "API is up and Bedrock is the default provider", t01),
    ("T02", "Fresh install has no demo company data", t02),
    ("T03", "Onboarding configures the workspace", t03),
    ("T04", "Bedrock refuses non-Haiku models", t04),
    ("T05", "Every other provider refuses high-tier models", t05),
    ("T06", "Bedrock region must be a real AWS region code", t06),
    ("T07", "A run with no key fails explicitly, no silent fallback", t07),
    ("T08", "Retry with local engine is an explicit, working fallback", t08),
    ("T09", "A run's stream ends with exactly one terminal event", t09),
    ("T10", "The CEO agent is freed after a run", t10),
    ("T11", "Workflows are served by the backend", t11),
    ("T12", "Approval gate: 403 before approval, executes exactly once", t12),
    ("T13", "Bad, infinite, negative and overdraft amounts are rejected", t13),
    ("T14", "Six simultaneous approvals execute once", t14),
    ("T15", "changes_requested counts as pending; edited payload replaces", t15),
    ("T16", "Runway is null (infinity) at zero burn", t16),
    ("T17", "Task codes never repeat after a delete", t17),
    ("T18", "Execution guardrails save and validate", t18),
    ("T19", "Vault blocks path traversal", t19),
    ("T20", "Reports endpoint serves history", t20),
]
LIVE_TASKS = [
    ("L01", "One real Haiku call through Bedrock", live01),
    ("L02", "A full CEO run on Bedrock Haiku completes", live02),
]


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--live", action="store_true", help="also run real Bedrock tasks (uses the key in backend/.env)")
    ap.add_argument("--only", help="comma-separated task ids, e.g. T07,T08")
    args = ap.parse_args()

    tasks = TASKS + (LIVE_TASKS if args.live else [])
    if args.live:  # T07 expects a missing key; it cannot pass with a real one.
        tasks = [t for t in tasks if t[0] != "T07" and t[0] != "T08"]
    if args.only:
        wanted = {x.strip().upper() for x in args.only.split(",")}
        tasks = [t for t in tasks if t[0] in wanted]

    proc, base, data_dir = start_server(args.live)
    api = Api(base)
    api.state = {}
    if args.only and not {"T02", "T03"} & {t[0] for t in tasks}:
        api.onboard()
    failures = 0
    print(f"HelmOS test tasks against {base} (DATA_DIR={data_dir})\n")
    try:
        for tid, title, fn in tasks:
            try:
                detail = fn(api)
                print(f"PASS {tid}  {title}  [{detail}]")
            except Exception as exc:  # report and continue: one failing task must not hide the rest
                failures += 1
                print(f"FAIL {tid}  {title}\n       -> {exc}")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    print(f"\n{len(tasks) - failures}/{len(tasks)} tasks passed.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
