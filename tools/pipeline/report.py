#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Summarize results.jsonl + issues.jsonl into a stats report (stdout + report.md)."""
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

SCRATCH = Path(r"C:\Users\jucheng\tmp\miaoda-loop")
RESULTS = SCRATCH / "results.jsonl"
ISSUES = SCRATCH / "issues.jsonl"


def load(path):
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except Exception:
            pass
    return out


def stats(vals):
    vals = [v for v in vals if isinstance(v, (int, float))]
    if not vals:
        return "-"
    return (f"n={len(vals)} mean={statistics.mean(vals):.1f}s "
            f"median={statistics.median(vals):.1f}s "
            f"min={min(vals):.1f}s max={max(vals):.1f}s")


def main():
    results = load(RESULTS)
    issues = load(ISSUES)
    # dedupe by no, keep last record per app
    by_no = {}
    for r in results:
        by_no[r["no"]] = r
    recs = sorted(by_no.values(), key=lambda r: r["no"])
    total = len(recs)
    status_count = Counter(r.get("status") for r in recs)
    lines = []
    lines.append("# miaoda ship 批量部署报告\n")
    lines.append(f"- 应用总数（已处理）: {total}")
    for st, n in status_count.most_common():
        pct = f"{n / total * 100:.1f}%" if total else "-"
        lines.append(f"- {st}: {n} ({pct})")
    ok = status_count.get("SUCCESS", 0)
    lines.append(f"- **成功率: {ok}/{total} = {ok / total * 100:.1f}%**\n" if total else "")

    lines.append("## 各阶段耗时\n")
    lines.append("| 阶段 | 统计 |")
    lines.append("|---|---|")
    for key, label in [("generate_s", "生成应用"), ("git_s", "git 提交"),
                       ("init_s", "miaoda init"), ("up_s", "打包上传+创建部署"),
                       ("deploy_wait_s", "部署等待(到终态)"),
                       ("deploy_wait_retry_s", "重试部署等待"),
                       ("total_s", "单应用总耗时")]:
        vals = [r.get("stages", {}).get(key) for r in recs]
        lines.append(f"| {label} | {stats(vals)} |")

    # deploy sub-phases from transitions
    build_t, deploy_t = [], []
    for r in recs:
        tr = r.get("status_transitions") or []
        d = dict()
        for name, ts in tr:
            d.setdefault(name, ts)
        if "BUILDING" in d and "DEPLOYING" in d:
            build_t.append(d["DEPLOYING"] - d["BUILDING"])
        if "DEPLOYING" in d:
            end = None
            for name in ("SUCCESS", "FAILED", "CANCELLED"):
                if name in d:
                    end = d[name]
            if end is not None:
                deploy_t.append(end - d["DEPLOYING"])
    lines.append("\n### 部署阶段细分（从状态流转时间戳）\n")
    lines.append(f"- 构建(BUILDING→DEPLOYING): {stats(build_t)}")
    lines.append(f"- 发布(DEPLOYING→终态): {stats(deploy_t)}")

    lines.append("\n## 问题清单\n")
    if not issues:
        lines.append("无。")
    else:
        groups = defaultdict(list)
        for it in issues:
            key = (it.get("stage"), it.get("status") or "", (it.get("message") or "")[:60])
            groups[key].append(it)
        lines.append(f"共 {len(issues)} 条，{len(groups)} 类：\n")
        for (stage, st, msg), items in sorted(groups.items(), key=lambda x: -len(x[1])):
            lines.append(f"### [{stage}] {st} {msg} —— {len(items)} 次\n")
            for it in items[:5]:
                lines.append(f"- PRD #{it.get('no')} {it.get('name', '')} appId={it.get('appId', '-')} depId={it.get('depId', '-')}")
            if len(items) > 5:
                lines.append(f"- … 另 {len(items) - 5} 条")
            lines.append("")

    lines.append("## 逐应用明细\n")
    lines.append("| PRD | 名称 | 状态 | 总耗时s | 部署等待s | appId | depId |")
    lines.append("|---|---|---|---|---|---|---|")
    for r in recs:
        st = r.get("stages", {})
        lines.append(f"| {r['no']} | {r.get('name', '')} | {r.get('status')} | "
                     f"{st.get('total_s', '-')} | {st.get('deploy_wait_s', '-')} | "
                     f"{r.get('appId', '-')} | {r.get('depId', '-')} |")
    out = "\n".join(lines)
    (SCRATCH / "report.md").write_text(out, encoding="utf-8")
    print(out[:4000])
    print("\n[full report: report.md]")


if __name__ == "__main__":
    main()
