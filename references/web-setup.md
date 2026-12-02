# 让 ChatGPT 和 Gemini 网页版读到本地项目

配好后，你可以在网页对话里直接说「读一下这个项目的 README」，让模型通过连接器打开文件。本地 Agent 负责运行只读桥和 Cloudflare 隧道。你用自己的账号在网页上完成授权。只接一个网页端，就只做对应的一列。

## 先查有没有现成的连接

在要分享的项目根目录开始。让 Agent 核对项目绝对路径、正在运行的桥、绑定的工作区、网页连接器名称和固定地址。已有连接就直接做文末的读文件验证。如果共享连接器绑定的是另一个项目，切换会影响原来使用它的对话；先确定要切换，还是为当前项目单独建立入口。以下示例让两个桥各用一个主机名，配对时按网页端一一对应。

| 网页端 | 本地只读桥 | 示例地址 |
| --- | --- | --- |
| ChatGPT | [Codex with ChatGPT](https://github.com/XiaoDuoYa/codex-with-chatgpt)，命令入口 `bin/c2c.js` | `https://gpt-demo.example.com/mcp` |
| Gemini | [Antigravity with Gemini](https://github.com/2580m/antigravity-with-gemini)，命令入口 `bin/a2g.js` | `https://gemini-demo.example.com/mcp` |

## 新建固定地址 · 有 Cloudflare 托管域名

准备一个已在 Cloudflare 管理 DNS 的域名、两个未占用的子域名和一台使用时保持在线的电脑。Agent 检查 Git、可运行所选桥的 Node.js、Corepack/pnpm 和 `cloudflared`。先确认网页账号能添加自定义 MCP 连接。组织账号可能需要管理员开启相应权限；Gemini 的账号和地区条件见[官方说明](https://support.google.com/gemini/answer/17209137)。

1. **安装需要的桥。** 从上表克隆相应仓库到项目目录以外，在每个桥仓库里分别运行 `corepack pnpm install --frozen-lockfile` 和 `corepack pnpm build`。如果机器已有与仓库 `packageManager` 匹配的 pnpm，可直接运行 `pnpm install --frozen-lockfile` 和 `pnpm build`。下面的 PowerShell 示例中，把项目、桥路径和域名都换成自己的值。

   ```powershell
   $project = (Resolve-Path 'D:/projects/demo').Path
   $c2c = 'D:/tools/codex-with-chatgpt/bin/c2c.js'
   $a2g = 'D:/tools/antigravity-with-gemini/bin/a2g.js'
   node $c2c tunnel status -w $project --json
   node $a2g tunnel status -w $project --json
   ```

2. **把项目绑到固定子域名。** 若本机还没有该域名的隧道管理授权，运行 `cloudflared tunnel login`，在 Cloudflare 授权页选择目标域名。已有其他账号或域名的凭据时，单独配置本次使用的凭据，保留现有服务。两条 `choose` 命令分别建立 Named Tunnel 绑定和 DNS 路由。域名托管和公网路由的要求见 [Cloudflare Tunnel 文档](https://developers.cloudflare.com/tunnel/get-started/)。

   ```powershell
   node $c2c tunnel choose -w $project --mode named --zone example.com --hostname gpt-demo.example.com --json
   node $a2g tunnel choose -w $project --mode named --zone example.com --hostname gemini-demo.example.com --json
   ```

3. **启动桥，取出各自的连接地址。** 给 Gemini 桥开一个常驻终端或后台服务，运行 `node $a2g serve --workspace $project`。从另一个终端（设好同样的路径变量）运行下面的命令。ChatGPT 桥的 `setup` 会启动或复用自己的服务。各自返回的 `workspaceName` 应与项目相符，`mcpUrl` 应为上一步选定的 HTTPS 主机名加 `/mcp`。如果返回本机地址或随机的 `trycloudflare.com`，先检查域名授权和隧道状态，再到网页填写。

   ```powershell
   node $c2c setup -w $project --json
   node $a2g setup -w $project --json
   ```

   每份结果里的 `pairingCode` 只用于对应网页的授权页。核对地址后，直接进入[在网页里配对](#在网页里配对)。

## 已有 workers.dev 入口 · 沿用原地址

这种部署由自己的 Cloudflare Worker 提供固定网址。本地隧道重连时，桥把新的上游地址写入 Worker 的 KV，网页继续访问同一个 `https://<worker>.<账户子域>.workers.dev/mcp`。Cloudflare 提供这个子域名，无需另买域名。[workers.dev 文档](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/)

先检查已安装桥的命令帮助和 Worker 模板。上表的公开桥提供 Named Tunnel；下面的操作适用于另带 Worker 适配器的安装。已有健康入口直接进入网页配对。需要重建绑定时：

1. 在自己的 Cloudflare 账号部署适配器随附的 Worker，启用其 `workers.dev` 地址。每个独立入口使用自己的上游记录；按模板绑定 KV（C2C 扩展为 `C2C_PROXY_CONFIG`，Gemini 只读桥 GRM 为 `GRM_PROXY_CONFIG`）。
2. C2C 扩展用 `node $c2c tunnel choose -w $project --mode worker-proxy --worker-url https://<worker-host>` 绑定，将生成的 `setupSecret` 保存为该 Worker 的 `UPSTREAM_UPDATE_TOKEN`。GRM 用自己的高强度随机密钥设置同名 Worker Secret，通过本地环境变量 `GRM_WORKER_TOKEN` 将同一值交给 `node cli.mjs tunnel set-worker --url https://<worker-host>`。这里传根地址，网页端才加 `/mcp`。
3. 启动或恢复对应的桥，让它刷新上游。核对 `/health` 返回 HTTP 200、匿名访问 `/mcp` 返回 401，且 `/.well-known/oauth-authorization-server` 中的 `issuer` 使用固定主机名。若发现临时主机名，先修复 Worker 转发或桥的公网地址配置。配对码、更新密钥和本机绑定记录保存在私有配置中。

## 在网页里配对

先让 Agent 分别检查将要填入的完整地址。下面是技能自带的[公网检查脚本](../scripts/check_web_endpoint.py)，在技能安装目录运行，把示例地址换成自己的。通过时依次显示健康检查 200、匿名访问 MCP 401、授权信息 200 和固定地址匹配 `true`。

```sh
python scripts/check_web_endpoint.py https://gpt-demo.example.com/mcp
python scripts/check_web_endpoint.py https://gemini-demo.example.com/mcp
```

| | ChatGPT 网页版 | Gemini 网页版 |
| --- | --- | --- |
| 在哪里添加 | 打开[插件页](https://chatgpt.com/plugins)，点 **+ → Add custom MCP server**。若账号提示启用开发者模式，按当前设置页提示操作。 | 打开[关联应用](https://gemini.google.com/customize/connectors)，在 **Connected Apps → Custom apps** 里添加应用。 |
| 填什么 | 取一个能认出项目的名字，写明用途，选择公网 URL，粘贴 **ChatGPT 桥**以 `/mcp` 结尾的 `mcpUrl`，认证选 **OAuth**，创建插件。 | 粘贴 **Gemini 桥**以 `/mcp` 结尾的 `mcpUrl`，点 **Next**。上述桥支持动态注册，Client ID 和 Client Secret 留空。 |
| 怎样配对 | 在桥的授权页输入本次 ChatGPT 桥的配对码，确认连接，按提示安装或启用插件。 | 在桥的授权页输入本次 Gemini 桥的配对码，确认关联并检查出现的只读工具。 |
| 怎样使用 | 回到目标对话，输入 `@` 选择刚添加的插件。 | 回到目标对话，输入 `@` 选择刚关联的应用。 |

配对码只能用一次。打开授权页时，如果手头没有有效码，就用对应桥现场生成：ChatGPT 用 `node $c2c pair -w $project --json`，Gemini 公开桥用 `node $a2g pair -w $project --json`，GRM 则在该实例的配置环境中运行 `node cli.mjs pair`。有账号登录或授权提示时在服务自己的页面完成。界面入口可对照 [ChatGPT 官方说明](https://developers.openai.com/plugins/deploy/connect-chatgpt)和 [Gemini 官方说明](https://support.google.com/gemini/answer/17209137)。

## 确认读对项目，重启后再读一次

在每个已配对的网页对话里选中对应连接器，发送同一句话：

> 请调用 workspace_info 告诉我工作区名，再调用 read_file 读 README.md，把第一个标题和第一段原文发给我。

让本地 Agent 对照目标目录里的原文。若两个目录的 README 相同，改读一份能区分它们的非敏感文件。网页端报告的工作区和文件内容都吻合，才算该端接通。

长期使用时，让系统在登录或开机后启动对应桥和隧道，沿用原工作区、运行账号及状态目录。Windows 可用任务计划程序，macOS 可用 launchd，Linux 可用 systemd。选一个不影响现有协作的时间重启该服务，再用原网页连接器读取同一文件。记录每端的连接器名、地址是否保持一致、实际读到的文件和重启复验结果。如果只能验证公网健康、尚未在网页读到文件，就把网页验读列为待办。
