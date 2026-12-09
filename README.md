# app_builds — 514 个 PRD 的可部署应用（生成产物）

本仓库是 [app_templates](https://github.com/wolvever/app_templates) 的配套仓库：对 20 个领域 514 个 PRD，每个 PRD 生成一个**可部署的最小应用**（零依赖 Node.js 服务），并通过 miaoda ship（Railpack 构建）持续部署验证。

## 每个应用目录包含

- `server.js` — 零依赖 Node HTTP 服务：首页（痛点/功能清单/开源底座）、`/admin` 台账页（内存 CRUD）、`/api/info`、`/api/items`、`/healthz`
- `package.json` — `npm start` 启动，绑定 `0.0.0.0:$PORT`
- `miaoda.json` — ship 部署契约（Railpack builder + `/healthz` 健康检查）

界面主色取自该 PRD 所属领域的 DESIGN.md 设计令牌（见 app_templates 仓库 `docs/design/`）。

## 部署流水线

生成与部署由编排脚本驱动（不在本仓库内）：`生成应用 → git 提交 → miaoda init → miaoda up（tar.gz 上传）→ 轮询部署状态`，每个应用的各阶段耗时与失败原因记录为 JSONL，统计结果见流水线运行报告。

## 许可证

代码：MIT（见 app_templates 仓库 LICENSE 的脚本条款）。
