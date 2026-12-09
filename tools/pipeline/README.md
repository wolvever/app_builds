# 部署流水线（PRD → 应用 → GitHub → miaoda ship）

对 [app_templates](https://github.com/wolvever/app_templates) 的 514 个 PRD 逐个生成应用并批量部署到 miaoda ship，逐阶段计时、收集问题、统计成功率。

## 文件

| 文件 | 作用 |
|---|---|
| `gen_app.py` | 从 PRD 记录生成零依赖 Node 应用（`server.js`/`package.json`/`miaoda.json`），主色取领域设计令牌 |
| `orch.py` | 编排：生成 → git 提交 → `miaoda init` → `up --detach` → 30s 轮询 → 失败自动 `config apply` + `redeploy` 重试一次；结果写 `results.jsonl`，问题写 `issues.jsonl`；断点续跑（已成功自动跳过） |
| `report.py` | 汇总 `results.jsonl`/`issues.jsonl`：成功率、各阶段耗时分布、问题分类、逐应用明细，输出 `report.md` |
| `probe_watch.py` | 调度器哨兵：每 10 分钟 redeploy 探测一次，平台恢复后自动启动批量部署 |

## 使用

```bash
# 环境：miaoda CLI（0.1.0-dev）、token 文件、MIAODA_API_URL/MIAODA_SHIP_URL/MIAODA_API_KEY
python orch.py --from 1 --to 514 --workers 3 --push-every 15
python report.py
```

应用契约：监听 `0.0.0.0:$PORT`；`GET /healthz` 返回 200 `ok`；`miaoda.json` 用 RAILPACK builder，`healthcheckTimeout: 600`。

## 已知问题

- 2026-12-09 ship dev 集群调度器故障（约 4 小时+）：构建正常，实例不创建（`WAITING_READY` → `START_TIMEOUT`，NO_INSTANCE）。对照实验见当日 issue 记录（`PLATFORM_DOWN`）。
