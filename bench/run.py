"""Build the 59-request workload, grade fixtures or time an explicit local model."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import json
from time import perf_counter

from . import cases as b
from local_model import completion


def workload():
    base = b.suite()
    for seed in (311, 523, 809):
        for c in base:
            yield "primary", c, b.body(c, seed, "profile", None)
    for c in b.held_out():
        yield "primary", c, b.body(c, 743, "profile", None)
    for c, req in b.follow_ups():
        yield "followup", c, req
    for mode in ("empty", "default", "keep", "omit"):
        yield "history", *b.dialog(mode, 16384, 170)
    table = {c["name"]: c for c in base}
    for i, name in enumerate(("gpu_capacity", "code_debug", "schedule")):
        c = table[name]
        yield "burst", c, b.body(c, 170+i, "profile", None)


def fixture(c):
    # A known answer verifies the grader. It measures no model performance.
    if c.get("tools"):
        name, args = c["expected"]
        return "", [dict(name=name, arguments=json.dumps(args))], "tool_calls"
    if c.get("grade") == "formula":
        return '{"expr":"max(0,(n-a+b-1)//b)"}', [], "stop"
    return json.dumps(c["expected"]), [], "stop"


def run_one(row, opt):
    group, case, request = row
    if not opt.run:
        answer, calls, reason = fixture(case)
        elapsed = 0.0
    else:
        request["model"] = opt.model
        if opt.effort != "default":
            request.setdefault("chat_template_kwargs", {})["reasoning_effort"] = opt.effort
        start = perf_counter()
        result = completion(opt.port, request)
        elapsed = perf_counter() - start
        message = result["message"]
        calls = [x["function"] for x in message.get("tool_calls") or []]
        answer, reason = message.get("content") or "", result.get("finish_reason")
    passed = b.judge(case, answer, calls, reason)
    return group, passed, elapsed


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true", help="Send synthetic requests to the local model")
    p.add_argument("--port", type=int, default=8082)
    p.add_argument("--model", default="reason")
    p.add_argument("--effort", choices=["default", "high", "low"], default="default")
    opt = p.parse_args()
    tasks = list(workload())
    counts = Counter(g for g, _, _ in tasks)
    if counts != dict(primary=44, followup=8, history=4, burst=3):
        raise RuntimeError("Unexpected suite composition")
    print("LOCAL MODEL" if opt.run else "GRADER SELF-TEST ONLY")
    results = [run_one(row, opt) for row in tasks[:-3]]
    with ThreadPoolExecutor(max_workers=3) as pool:
        results.extend(pool.map(lambda row: run_one(row, opt), tasks[-3:]))
    for name, n in counts.items():
        ok = sum(passed for g, passed, t in results if g == name)
        print(f"{name} {ok}/{n}")
        if not opt.run and ok != n:
            raise SystemExit("Fixture grading failed")
    if opt.run:
        seconds = sum(t for g, _, t in results if g == "primary")
        print(f"Sum of 44 primary latencies = {seconds:.2f} s")


if __name__ == "__main__":
    main()
