# 新机器只有 Cloudflare 账号时配置固定入口

这一条路线使用公开版 C2C 或 A2G、技能随附的 [Worker](../scripts/workspace-worker.mjs) 和[隧道恢复脚本](../scripts/sync-worker.ps1)。网页始终连接同一个 Worker。桥和 OAuth 配对仍在本机，每个项目、每个网页端各用一个 Worker 和一个 KV 命名空间。

1. 按[主指南](web-setup.md)安装选定的桥和 cloudflared，只执行安装与构建步骤。在 Cloudflare 的 Workers & Pages 为账号开通 workers.dev 子域。在本地执行 `npx --yes wrangler@4 login`，用户在官方页面授权，再用 `npx --yes wrangler@4 whoami` 确认账号。例子使用 PowerShell 7，macOS 和 Linux 也可用 pwsh 执行。[Cloudflare workers.dev](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/)
2. 在项目外建这个实例的私有目录，将 `scripts/workspace-worker.mjs` 复制到里面。进入该目录，执行 `npx --yes wrangler@4 kv namespace create <唯一名称>`。把返回的 ID 和唯一 Worker 名代入同目录的 `wrangler.jsonc`。

   ```json
   {
     "name": "gemini-demo-workspace",
     "main": "workspace-worker.mjs",
     "compatibility_date": "2025-01-01",
     "workers_dev": true,
     "kv_namespaces": [{"binding": "WORKSPACE", "id": "<本实例的 KV ID>"}]
   }
   ```

3. 执行 `npx --yes wrangler@4 deploy --config wrangler.jsonc`。记下输出的 HTTPS 根地址。下面的变量都换成实际值。ChatGPT 端把桥入口换成 `bin/c2c.js`。

   ```powershell
   $project = (Resolve-Path 'D:/projects/demo').Path
   $bridge = (Resolve-Path 'D:/tools/antigravity-with-gemini/bin/a2g.js').Path
   $skillDir = (Resolve-Path '~/.agents/skills/gpt-with-gemini').Path
   $config = (Resolve-Path './wrangler.jsonc').Path
   $workerUrl = 'https://gemini-demo-workspace.<账号子域>.workers.dev'
   node $bridge tunnel choose -w $project --mode quick --json
   $binding = node $bridge start --tunnel -w $project --json | ConvertFrom-Json
   $workspaceId = $binding.workspaceId
   & "$skillDir/scripts/sync-worker.ps1" -Bridge $bridge -Project $project -WorkspaceId $workspaceId -WorkerUrl $workerUrl -Config $config
   ```

4. 等待 KV 传播，用 `python "$skillDir/scripts/check_web_endpoint.py" "$workerUrl/mcp"` 验证。用 `node $bridge pair -w $project --json` 现场取得配对码，网页填写 **Worker 的 /mcp**。回到[网页配对和工作区验读](web-setup.md#在网页里配对)完成授权和核对。
5. 为该实例保存上述五项参数的**实际值**，工作区 ID 保持首次验收值。将同一条 `sync-worker.ps1` 命令配置为当前账号的登录启动和周期性恢复任务（例如每五分钟）。任务使用能找到 Node 与 npx 的环境、同一桥状态目录及该账号的 Wrangler 授权。脚本在原地址健康时直接返回，隧道断开时启动桥并更新 KV。首次用 `node $bridge restart -w $project --tunnel`（以该版本的 `restart --help` 为准）重启这个新实例，重跑恢复脚本和公网检查，通过原网页对话再次读同一份文件。把结果和实际恢复命令记入项目记录。
