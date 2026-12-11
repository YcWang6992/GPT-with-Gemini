# 让 ChatGPT 和 Gemini 网页版读到本地项目

配好后，在网页对话中点名项目连接器和要读的文件。本地 Agent 负责运行只读桥和 Cloudflare 隧道，用户用自己的账号完成网页授权；只接一端时只按对应一列操作。

## 先查有没有现成的连接

**项目只读桥默认挂载用户指定项目的真实根目录**（仅用户明确要求限定子目录时按指定路径）。Agent 先查宿主私有连接手册和 `~/.config/gpt-with-gemini/workspaces/` 记录，核对绝对路径、桥实例、网页账号、连接器名称与固定地址；健康且匹配的直接跳到文末做读文件验收。共享实例已服务其他项目时，优先为新项目建立独立绑定，仅明确迁移时切换原实例。

首次配置按资源选路线：有 Cloudflare 托管域名用 Named Tunnel；只有 Cloudflare 账号可按[无自有域名的 workers.dev 全流程](workers-dev.md)使用 `workspace-worker.mjs` 与恢复脚本，或在本机已安装支持 `grm-quick-proxy` / `c2c-quick-proxy` 的多实例桥时按后文 Worker 适配器步骤配置。临时试通可用两款公开桥的 `tunnel choose -w <项目> --mode quick --json`，重启后需在网页更新地址。

| 网页端 | 公开本地只读桥 | 示例地址 |
| --- | --- | --- |
| ChatGPT | [Codex with ChatGPT](https://github.com/XiaoDuoYa/codex-with-chatgpt)，命令入口 `bin/c2c.js` | `https://gpt-demo.example.com/mcp` |
| Gemini | [Antigravity with Gemini](https://github.com/2580m/antigravity-with-gemini)，命令入口 `bin/a2g.js` | `https://gemini-demo.example.com/mcp` |

## 新建固定地址 · 有 Cloudflare 托管域名

准备已在 Cloudflare 管理 DNS 的域名、两个空闲子域名和一台在线主机。确认网页账号允许添加自定义 MCP 连接（Gemini 见[官方说明](https://support.google.com/gemini/answer/17209137)）。

1. **安装所选桥与 `cloudflared`**：域名未托管时先完成 Cloudflare 接入（[文档](https://developers.cloudflare.com/dns/zone-setups/full-setup/setup/)）；Windows 用 `winget install --id Cloudflare.cloudflared -e` 安装 `cloudflared`（其他系统见 [下载页](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/)）。在项目外目录克隆并构建所需桥仓库，核对 Node 与 pnpm 版本：

   ```powershell
   git clone https://github.com/XiaoDuoYa/codex-with-chatgpt.git
   git clone https://github.com/2580m/antigravity-with-gemini.git
   # 在选中的桥仓库中运行
   corepack pnpm install --frozen-lockfile
   corepack pnpm build
   ```

   以下示例变量用实际路径与域名替换（只配一端就只跑对应命令）：

   ```powershell
   $project = (Resolve-Path 'D:/projects/demo').Path
   $c2c = 'D:/tools/codex-with-chatgpt/bin/c2c.js'
   $a2g = 'D:/tools/antigravity-with-gemini/bin/a2g.js'
   node $c2c tunnel status -w $project --json
   node $a2g tunnel status -w $project --json
   ```

2. **绑定固定子域名**：首次使用运行 `cloudflared tunnel login` 在 Cloudflare 授权页面选目标域名（保留已有其他凭据，见 [Tunnel 文档](https://developers.cloudflare.com/tunnel/get-started/)），随后建立 Named Tunnel 与 DNS 路由：

   ```powershell
   node $c2c tunnel choose -w $project --mode named --zone example.com --hostname gpt-demo.example.com --json
   node $a2g tunnel choose -w $project --mode named --zone example.com --hostname gemini-demo.example.com --json
   ```

3. **启动并取出地址与配对码**：若版本提示需手动常驻，另起终端跑 `serve --workspace <项目>`。核对返回的 `workspaceName` 与 `mcpUrl`（须为目标域名 + `/mcp`，出现 `trycloudflare.com` 则先排域名与隧道）：

   ```powershell
   node $c2c setup -w $project --json
   node $a2g setup -w $project --json
   ```

## 使用带 Worker 适配器的桥建立或恢复 workers.dev 入口

此路线由自有 Cloudflare Worker（`workers.dev` 子域，见[文档](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/)）提供固定网址；隧道重连后由本地桥把新上游地址写入 KV，网页始终连同一个 `https://<worker>.<子域>.workers.dev/mcp`。已有健康实例直接复用，新建或重建绑定时：

1. 在 Cloudflare 开启 `workers.dev` 子域；基于随附 `workers/c2c-quick-proxy/` 或 `workers/grm-quick-proxy/` 建独立实例配置，`main` 指向模板 `worker.js` 并启用 `workers_dev`。执行 `npx wrangler login`、`npx wrangler whoami` 后，通过 `npx wrangler kv namespace create <命名空间名>` 创建专属 KV 并填入 `kv_namespaces`（绑定名保持 `C2C_PROXY_CONFIG` 或 `GRM_PROXY_CONFIG`），用 `npx wrangler deploy --config <配置>` 部署并记下根地址。
2. C2C 扩展运行 `node $c2c tunnel choose -w $project --mode worker-proxy --worker-url https://<worker-host>` 并把生成的 `setupSecret` 写入 Worker Secret `UPSTREAM_UPDATE_TOKEN`；GRM 生成高强度随机密钥同时设为 Worker Secret 与本地 `GRM_WORKER_TOKEN`，再运行 `node cli.mjs tunnel set-worker --url https://<worker-host> --state-dir "<实例状态目录>"`（注意此处传根地址，网页才加 `/mcp`）。
3. 确认同一实例配置用 `npx wrangler secret put UPSTREAM_UPDATE_TOKEN --config <配置>` 落盘密钥。GRM 用 `node cli.mjs start --workspace "<项目绝对路径>" --state-dir "<实例状态目录>" --port <端口>` 启动，沿用上一步的状态目录。`switch` 仅用于已运行实例的工作区迁移。C2C 扩展在目标工作区跑 `setup`。刷新上游后进入下一节公网核对；保留既有实例状态目录与密钥。

## 在网页里配对

先用技能自带的[公网检查脚本](../scripts/check_web_endpoint.py)验证地址（健康检查 200、匿名访问 `/mcp` 401、OAuth 元数据 200、固定地址匹配 `true`）：

```sh
python scripts/check_web_endpoint.py https://gpt-demo.example.com/mcp
python scripts/check_web_endpoint.py https://gemini-demo.example.com/mcp
```

| | ChatGPT 网页版 | Gemini 网页版 |
| --- | --- | --- |
| 在哪里添加 | 打开[插件页](https://chatgpt.com/plugins)，点 **+ → Add custom MCP server**（按需开开发者模式）。 | 打开[关联应用](https://gemini.google.com/customize/connectors)，在 **Connected Apps → Custom apps** 添加。 |
| 填什么 | 填项目名与用途、选公网 URL、粘贴 **ChatGPT 桥**以 `/mcp` 结尾的 `mcpUrl`、认证选 **OAuth**。 | 粘贴 **Gemini 桥**以 `/mcp` 结尾的 `mcpUrl`，点 **Next**（支持动态注册，Client ID/Secret 留空）。 |
| 怎样配对与设权限 | 输入该桥一次性配对码并启用插件。 | 输入该桥配对码确认关联。打开应用详情，检查列出的**全部只读工具均已启用且无写入/执行工具**（如使用本机 6 工具 GRM 桥，将「只读」组设为「始终允许」并逐项核对 `workspace_info`、`list_directory`、`read_file`、`search_files`、`git_status`、`git_diff`；公开版 A2G/C2C 按其实际 10 项工具列表核对）。重绑后同样复核。 |
| 怎样使用 | 在对话里输入 `@` 选中对应插件。 | 保留用户所选模型，已有可调用工具时直接读，未触发时用 `@` 从菜单选中目标只读应用重试；单独查最新项目进展优先新开普通对话。 |

一次性配对码现场生成：ChatGPT 用 `node $c2c pair -w $project --json`，公开 Gemini 桥 用 `node $a2g pair -w $project --json`，GRM 在实例状态环境下用 `node cli.mjs pair`。账号登录与官方授权页面见 [ChatGPT 说明](https://developers.openai.com/plugins/deploy/connect-chatgpt)与 [Gemini 说明](https://support.google.com/gemini/answer/17209137)。

## 确认读对项目，重启后再读一次

在已配对对话中选中对应连接器发送验证句：

> 请调用 workspace_info 告诉我工作区名，再调用 read_file 读 README.md，把第一个标题和第一段原文发给我。

本地对照原文一致且对应桥日志记下真实工具调用（`workspace_info` / `read_file`）才算接通（若多目录都有同内容 `README.md`，改读能唯一区分的非敏感文件）。注意两项常见网页行为：
- **共存优先级**：Gemini 同一对话可同时挂载 NotebookLM 与本地只读连接器，笔记本只提供背景与历史，当前设计、图表和结果一律以本轮连接器实读为准。
- **未触发兜底**：若本轮未读到目标本地文件，先简明指出哪份文件未读到，区分未实际调用与工具返回错误；先保留用户所选模型，输入 `@` 从菜单选中应用重试。已选中仍失败时按返回错误排查，必要时再用「自动」对照或新开普通对话，不将一次失败写成该模型不支持 MCP。验收控制在 1–2 个对话内并在确认后清理。

长期使用时注册开机/登录后自动恢复任务（Windows 任务计划程序 / macOS `launchd` / Linux `systemd`），保持原工作区、运行账号与状态目录。选闲时重启服务后，再用原网页连接器重读同一文件验收，记录到下节手册（若只能完成公网健康检查，明确将网页实读列为待办）。

## 让下一个 Agent 找到项目

更新宿主私有连接手册对应条目，或在新机写入 `~/.config/gpt-with-gemini/workspaces/<项目名>.md`（**只记非密信息**，绝不写入 OAuth 令牌、配对码或隧道更新密钥）：

| 字段 | 记录内容 |
| --- | --- |
| 项目 | 绝对路径、工作区名或 ID |
| 网页端 | ChatGPT 或 Gemini、账号别名、连接器名、固定 `/mcp` URL |
| 本机入口 | 桥 CLI 绝对路径、服务/实例名、状态目录（及独立端口）、启动或恢复命令 |
| 验收 | 网页实际读到的文件与日期、服务重启后复验结果 |
| 续聊（按需） | 进行中的任务名、对应产品、会话 UUID 或网页 URL |
