#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Orchestrate: generate app from PRD -> git commit -> miaoda init -> up -> poll.
Records per-stage timings to results.jsonl and failures to issues.jsonl.
Usage: python orch.py [--from 1] [--to 514] [--workers 1] [--push-every 10]"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tarfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from gen_app import generate, app_dirname  # noqa: E402

SCRATCH = Path(r"C:\Users\jucheng\tmp\miaoda-loop")
CLI = SCRATCH / "miaoda-cli-0.1.0-dev" / "bin" / "miaoda_windows_amd64.exe"
TOKEN_FILE = Path(r"C:\Users\jucheng\work\baidu\miaoda\ship-it\token.txt")
REPO = Path(r"C:\Users\jucheng\work\gh\app_builds")
SYSTEMS_JSON = Path(r"C:\Users\jucheng\work\gh\app_templates\data\systems.json")
RESULTS = SCRATCH / "results.jsonl"
ISSUES = SCRATCH / "issues.jsonl"
TARS = SCRATCH / "tars"

MASK = re.compile(r"sk_[A-Za-z0-9_-]+")
POLL_INTERVAL = 30
DEPLOY_TIMEOUT = 25 * 60

ENV = dict(os.environ)
ENV["MIAODA_API_KEY"] = TOKEN_FILE.read_text(encoding="utf-8").strip()
ENV["MIAODA_API_URL"] = "http://console-miaoda-dev.baidu-int.com"
ENV["MIAODA_SHIP_URL"] = "http://ship-app.miaoda-dev.baidu-int.com"

git_lock = threading.Lock()
file_lock = threading.Lock()


def mask(s):
    return MASK.sub("sk_***", s or "")


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def run_cli(args, cwd=None, timeout=120):
    try:
        p = subprocess.run([str(CLI)] + args, cwd=cwd, env=ENV,
                           capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.returncode, mask(p.stdout), mask(p.stderr)
    except subprocess.TimeoutExpired:
        return 124, "", "cli timeout"


def git(args, timeout=120):
    with git_lock:
        p = subprocess.run(["git"] + args, cwd=REPO, capture_output=True,
                           text=True, timeout=timeout, encoding="utf-8", errors="replace")
        return p.returncode, p.stdout, p.stderr


def append_jsonl(path, obj):
    with file_lock:
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def load_done():
    done = {}
    if RESULTS.exists():
        for line in RESULTS.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                done[r["no"]] = r
            except Exception:
                pass
    return done


def find_key(obj, keys, depth=0):
    if depth > 6:
        return None
    if isinstance(obj, dict):
        for k in keys:
            if k in obj and isinstance(obj[k], (str, int)):
                return obj[k]
        for v in obj.values():
            r = find_key(v, keys, depth + 1)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = find_key(v, keys, depth + 1)
            if r is not None:
                return r
    return None


def parse_json_loose(text):
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        m = re.search(r"\{.*\}", text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                return None
    return None


def poll_deploy(rec, app_id, dep_id):
    """Poll deployment until terminal state; capture live deploy logs along the way."""
    t = time.time()
    deadline = t + DEPLOY_TIMEOUT
    status = "UNKNOWN"
    seen = []
    while time.time() < deadline:
        time.sleep(POLL_INTERVAL)
        rc, out, err = run_cli(["deployment", "get", dep_id, "--json", "--app", app_id], timeout=60)
        j = parse_json_loose(out)
        st = find_key(j, ["status", "state", "phase"]) if j else None
        if st:
            status = str(st).upper()
            if not seen or seen[-1][0] != status:
                seen.append((status, round(time.time() - t, 1)))
        if status == "DEPLOYING":
            rc2, out2, err2 = run_cli(["logs", dep_id, "--deploy", "-n", "60",
                                       "--app", app_id], timeout=60)
            tail = (out2 or "").strip()
            if tail and "NO_INSTANCE" not in tail and "为空" not in tail:
                rec["live_logs_tail"] = tail[-1500:]
        if status in ("SUCCESS", "FAILED", "CANCELLED", "CANCELED"):
            break
    prev = rec.get("stages", {}).get("deploy_wait_s", 0)
    rec.setdefault("stages", {})["deploy_wait_s"] = round(prev + time.time() - t, 2)
    rec.setdefault("status_transitions", []).extend(seen)
    if status in ("SUCCESS", "FAILED", "CANCELLED", "CANCELED"):
        return status
    return "TIMEOUT"


def process_system(system, push_state, args):
    no = system["no"]
    rec = {"no": no, "name": system["name"], "arch": system.get("arch"),
           "started_at": now(), "stages": {}, "status": "STARTED"}
    t0 = time.time()
    try:
        # ---- stage: generate
        t = time.time()
        dirname = app_dirname(system)
        app_dir = REPO / dirname
        generate(system, app_dir)
        rec["dir"] = dirname
        rec["stages"]["generate_s"] = round(time.time() - t, 2)

        # ---- stage: git commit (+push every N)
        t = time.time()
        git(["add", dirname])
        rc, out, err = git(["commit", "-q", "-m",
                            f"Add app {no:03d} {system['name']} (prd #{no})\n\nCo-Authored-By: Claude Code <noreply@anthropic.com>"])
        if rc != 0 and "nothing to commit" not in (err + out):
            raise RuntimeError(f"git commit failed: {err.strip()[:200]}")
        push_state["pending"] += 1
        if push_state["pending"] >= args.push_every:
            rc, out, err = git(["push", "-q", "origin", "main"], timeout=300)
            push_state["pending"] = 0
            if rc != 0:
                append_jsonl(ISSUES, {"no": no, "stage": "git_push",
                                      "message": err.strip()[:300], "at": now()})
        rec["stages"]["git_s"] = round(time.time() - t, 2)

        # ---- stage: miaoda init
        t = time.time()
        app_name = f"prd{no:03d}"
        rc, out, err = run_cli(["init", "--name", app_name, "--json"], cwd=app_dir, timeout=120)
        j = parse_json_loose(out)
        app_id = find_key(j, ["appId", "app_id", "id"]) if j else None
        if rc != 0 or not app_id:
            # name may already exist; retry with suffix
            app_name = f"prd{no:03d}-{int(time.time()) % 100000}"
            rc, out, err = run_cli(["init", "--name", app_name, "--json"], cwd=app_dir, timeout=120)
            j = parse_json_loose(out)
            app_id = find_key(j, ["appId", "app_id", "id"]) if j else None
        if rc != 0 or not app_id:
            raise RuntimeError(f"init failed rc={rc}: {(err or out).strip()[:300]}")
        rec["app_name"], rec["appId"] = app_name, str(app_id)
        rec["stages"]["init_s"] = round(time.time() - t, 2)

        # ---- stage: package + up
        t = time.time()
        rc, out, err = run_cli(["up", "--detach", "--json", "-m", f"prd {no} auto-deploy"],
                               cwd=app_dir, timeout=300)
        j = parse_json_loose(out)
        dep_id = find_key(j, ["deploymentId", "depId", "deployment_id", "id"]) if j else None
        if rc != 0 or not dep_id:
            raise RuntimeError(f"up failed rc={rc}: {(err or out).strip()[:300]}")
        rec["depId"] = str(dep_id)
        rec["stages"]["up_s"] = round(time.time() - t, 2)

        # ---- stage: poll deployment (with live deploy-log capture)
        status = poll_deploy(rec, str(app_id), str(dep_id))
        # one retry: config apply + redeploy on first failure
        if status != "SUCCESS" and not args.no_retry:
            append_jsonl(ISSUES, {"no": no, "name": system["name"], "stage": "deploy",
                                  "status": status, "appId": rec.get("appId"),
                                  "depId": rec.get("depId"),
                                  "message": "first attempt failed, retrying with config apply + redeploy",
                                  "at": now()})
            run_cli(["config", "apply", "--json"], cwd=app_dir, timeout=60)
            rc, out, err = run_cli(["redeploy", "-y", "--detach", "--json", "-m", f"prd {no} retry"],
                                   cwd=app_dir, timeout=120)
            j = parse_json_loose(out)
            dep_id2 = find_key(j, ["deploymentId", "depId", "deployment_id", "id"]) if j else None
            if rc == 0 and dep_id2:
                rec["depId_retry"] = str(dep_id2)
                t = time.time()
                status = poll_deploy(rec, str(app_id), str(dep_id2))
                rec["stages"]["deploy_wait_retry_s"] = round(time.time() - t, 2)
        rec["status"] = status
        if status == "SUCCESS":
            rec["url"] = f"http://{app_id}.ship-dev.test"
        else:
            append_jsonl(ISSUES, {"no": no, "name": system["name"], "stage": "deploy",
                                  "status": status, "appId": rec.get("appId"),
                                  "depId": rec.get("depId"),
                                  "live_logs_tail": rec.get("live_logs_tail"),
                                  "at": now()})
    except Exception as e:
        rec["status"] = "ERROR"
        append_jsonl(ISSUES, {"no": no, "name": system["name"], "stage": "pipeline",
                              "message": str(e)[:500], "at": now()})
    rec["stages"]["total_s"] = round(time.time() - t0, 2)
    rec["finished_at"] = now()
    append_jsonl(RESULTS, rec)
    return rec


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="frm", type=int, default=1)
    ap.add_argument("--to", dest="to", type=int, default=514)
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--push-every", type=int, default=10)
    ap.add_argument("--no-retry", action="store_true")
    args = ap.parse_args()

    systems = json.loads(SYSTEMS_JSON.read_text(encoding="utf-8"))["systems"]
    done = load_done()
    todo = [s for s in systems
            if args.frm <= s["no"] <= args.to
            and done.get(s["no"], {}).get("status") != "SUCCESS"]
    print(f"todo: {len(todo)} (done SUCCESS: {sum(1 for r in done.values() if r.get('status') == 'SUCCESS')})")
    push_state = {"pending": 0}
    results = []
    if args.workers <= 1:
        for s in todo:
            r = process_system(s, push_state, args)
            results.append(r)
            print(f"[{r['no']:03d}] {r['status']} total={r['stages'].get('total_s')}s "
                  f"deploy_wait={r['stages'].get('deploy_wait_s', '-')}s", flush=True)
    else:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(process_system, s, push_state, args): s for s in todo}
            for fut in as_completed(futs):
                r = fut.result()
                results.append(r)
                print(f"[{r['no']:03d}] {r['status']} total={r['stages'].get('total_s')}s", flush=True)
    if push_state["pending"]:
        git(["push", "-q", "origin", "main"], timeout=300)
    ok = sum(1 for r in results if r.get("status") == "SUCCESS")
    print(f"batch done: {ok}/{len(results)} SUCCESS")


if __name__ == "__main__":
    main()
