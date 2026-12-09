#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Watch the miaoda ship scheduler: probe redeploy of prd001 image every 10 min.
When a probe reaches SUCCESS, launch the batch orchestrator (orch.py) and exit.
Writes probe attempts to probes.jsonl."""
import json
import os
import re
import subprocess
import sys
import time
import datetime
from pathlib import Path

SCRATCH = Path(r"C:\Users\jucheng\tmp\miaoda-loop")
CLI = SCRATCH / "miaoda-cli-0.1.0-dev" / "bin" / "miaoda_windows_amd64.exe"
TOKEN_FILE = Path(r"C:\Users\jucheng\work\baidu\miaoda\ship-it\token.txt")
APP_ID = "app-gcj7iqoflc74"  # prd001
APP_DIR = Path(r"C:\Users\jucheng\work\gh\app_builds\001-院系独立门户与师资主页")
PROBES = SCRATCH / "probes.jsonl"
MAX_SECONDS = 100 * 60
PROBE_EVERY = 10 * 60

ENV = dict(os.environ)
ENV["MIAODA_API_KEY"] = TOKEN_FILE.read_text(encoding="utf-8").strip()
ENV["MIAODA_API_URL"] = "http://console-miaoda-dev.baidu-int.com"
ENV["MIAODA_SHIP_URL"] = "http://ship-app.miaoda-dev.baidu-int.com"
MASK = re.compile(r"sk_[A-Za-z0-9_-]+")


def run_cli(args, cwd=None, timeout=120):
    try:
        p = subprocess.run([str(CLI)] + args, cwd=cwd, env=ENV,
                           capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        return p.returncode, MASK.sub("sk_***", p.stdout), MASK.sub("sk_***", p.stderr)
    except subprocess.TimeoutExpired:
        return 124, "", "cli timeout"


def log(obj):
    obj["at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with PROBES.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")
    print(json.dumps(obj, ensure_ascii=False), flush=True)


def probe():
    rc, out, err = run_cli(["redeploy", "-y", "--detach", "--json", "--app", APP_ID,
                            "-m", "scheduler watch probe"], cwd=APP_DIR, timeout=120)
    m = re.search(r'dep-[a-z0-9]+', out)
    if rc != 0 or not m:
        log({"event": "probe_create_failed", "rc": rc, "err": (err or out)[:200]})
        return False
    dep = m.group(0)
    t0 = time.time()
    while time.time() - t0 < 6 * 60:
        time.sleep(30)
        rc, out, err = run_cli(["deployment", "get", dep, "--json", "--app", APP_ID], timeout=60)
        try:
            st = json.loads(out).get("status", "")
        except Exception:
            st = ""
        if st in ("SUCCESS", "FAILED", "CANCELLED"):
            log({"event": "probe_terminal", "dep": dep, "status": st,
                 "elapsed_s": round(time.time() - t0, 1)})
            return st == "SUCCESS"
    log({"event": "probe_timeout", "dep": dep})
    return False


def main():
    t0 = time.time()
    while time.time() - t0 < MAX_SECONDS:
        if probe():
            log({"event": "scheduler_recovered", "action": "launch_batch"})
            subprocess.Popen(
                [sys.executable, str(SCRATCH / "orch.py"), "--from", "1", "--to", "514",
                 "--workers", "3", "--push-every", "15"],
                cwd=str(SCRATCH),
                stdout=(SCRATCH / "orch_batch.log").open("w", encoding="utf-8"),
                stderr=subprocess.STDOUT)
            return 0
        time.sleep(PROBE_EVERY)
    log({"event": "watch_expired"})
    return 1


if __name__ == "__main__":
    sys.exit(main())
