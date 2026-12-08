# 让 ChatGPT 和 Gemini 网页版读到本地项目

配好后，在网页对话中点名项目连接器和要读的文件。本地 Agent 负责运行只读桥和 Cloudflare 隧道。用自己的账号完成网页授权。只接一个网页端时按对应的一列操作。

## 先查有没有现成的连接

默认挂载用户指定项目的真实根目录。Agent 根据宿主的私有连接手册和已有项目记录核对绝对路径、桥实例、网页账号、连接器及固定地址。健康且匹配的直接做文末的读文件验证。若共享连接器已服务其他项目，优先为新项目建立独立绑定。用户明确要迁移旧入口时才切换原实例。

首次配置按实际资源选路线。有 Cloudflare 托管域名可使用下面的 Named Tunnel。只有 Cloudflare 账号时，按[无自有域名的 workers.dev 全流程](workers-dev.md)使用技能内的 Worker 模板和公开桥。此机已装带 Worker 适配器的桥时，沿用后文的实例恢复步骤。若用户只需临时试通，两款公开桥支持 `tunnel choose -w <项目> --mode quick --json`，随后按相同的启动、配对、读文件步骤验通。直接填写临时隧道地址时，重启后需在网页重新配置。

| 网页端 | 本地只读桥 | 示例地址 |
| --- | --- | --- |
| ChatGPT | [Codex with ChatGPT](https://github.com/XiaoDuoYa/codex-with-chatgpt)，命令入口 `bin/c2c.js` | `https://gpt-demo.example.com/mcp` |
| Gemini | [Antigravity with Gemini](https://github.com/2580m/antigravity-with-gemini)，命令入口 `bin/a2g.js` | `https://gemini-demo.example.com/mcp` |

## 新建固定地址 · 有 Cloudflare 托管域名

准备一个已在 Cloudflare 管理 DNS 的域名、两个未占用的子域名和一台使用时保持在线的电脑。Agent 检查 Git、可运行所选桥的 Node.js、Corepack/pnpm 和 `cloudflared`。先确认网页账号能添加自定义 MCP 连接。组织账号可能需要管理员开启相应权限；Gemini 的账号和地区条件见[官方说明](https://support.google.com/gemini/answer/17209137)。

1. **安装需要的桥。** 若域名尚未托管，账号所有人在 Cloudflare 添加域名、核对现有 DNS 记录，按页面提示到注册商设置权威名称服务器，等该域名显示 Active。[Cloudflare 域名接入](https://developers.cloudflare.com/dns/zone-setups/full-setup/setup/) Windows 可用 `winget install --id Cloudflare.cloudflared -e` 安装隧道客户端，再用 `cloudflared --version` 验证。其他系统按 [Cloudflare 安装说明](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/) 操作。

   在项目目录以外建工具目录。仅运行所选网页端的克隆命令，在对应仓库内核对 `package.json` 的 Node 和 pnpm 版本，随后安装和构建。若本机没有 Corepack，先安装与所用 Node 兼容的 Corepack，或使用仓库声明版本的 pnpm 直接执行同样的命令。

   ```powershell
   git clone https://github.com/XiaoDuoYa/codex-with-chatgpt.git
   git clone https://github.com/2580m/antigravity-with-gemini.git
   # 在选中的桥仓库中运行
   corepack pnpm install --frozen-lockfile
   corepack pnpm build
   ```

   后续命令均使用项目、桥和域名的实际值。只配置一个网页端时只执行它的命令。下例的 `$project` 指需要共享的项目，与桥仓库分开。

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

3. **启动桥，取出各自的连接地址。** 在对应项目执行下面的 `setup`。公开版两款桥都会启动或复用该工作区的服务；若某个安装版本提示需要手工启动，在独立终端用该桥的 `serve --workspace <项目>` 后重试。各自返回的 `workspaceName` 应与项目相符，`mcpUrl` 应为选定的 HTTPS 主机名加 `/mcp`。若固定模式下返回本机地址或随机的 `trycloudflare.com`，先检查域名授权和隧道状态，再到网页填写。

   ```powershell
   node $c2c setup -w $project --json
   node $a2g setup -w $project --json
   ```

   每份结果里的 `pairingCode` 只用于对应网页的授权页。核对地址后，直接进入[在网页里配对](#在网页里配对)。

## 使用带 Worker 适配器的桥建立或恢复 workers.dev 入口

这种部署由自己的 Cloudflare Worker 提供固定网址。本地隧道重连时，桥把新的上游地址写入 Worker 的 KV，网页继续访问同一个 `https://<worker>.<账户子域>.workers.dev/mcp`。Cloudflare 提供这个子域名，无需另买域名。[workers.dev 文档](https://developers.cloudflare.com/workers/configuration/routing/workers-dev/)

先检查已安装桥的命令帮助和 Worker 模板。上表的公开桥提供 Named Tunnel；下面的操作适用于另带 Worker 适配器的安装。已有健康入口直接进入网页配对。需要重建绑定时：

1. 在 Cloudflare 的 Workers & Pages 启用账号的 workers.dev 子域。找到桥随附的 `workers/c2c-quick-proxy/` 或 `workers/grm-quick-proxy/`。在该目录为**新实例**准备独立的 Wrangler 配置，用唯一的 Worker 名，`main` 指向当前模板的 `worker.js`，开启 `workers_dev`。执行 `npx wrangler login`、`npx wrangler whoami` 核对目标账号。用 `npx wrangler kv namespace create <命名空间名>` 创建专属 KV，把返回的 ID 填入 `kv_namespaces`，绑定名保持模板规定的 `C2C_PROXY_CONFIG` 或 `GRM_PROXY_CONFIG`。用 `npx wrangler deploy --config <实例配置>` 发布并记录输出的根地址。已有实例先查绑定，直接复用。
2. C2C 扩展用 `node $c2c tunnel choose -w $project --mode worker-proxy --worker-url https://<worker-host>` 绑定，将生成的 `setupSecret` 保存为该 Worker 的 `UPSTREAM_UPDATE_TOKEN`。GRM 用自己的高强度随机密钥设置同名 Worker Secret，通过本地环境变量 `GRM_WORKER_TOKEN` 将同一值交给 `node cli.mjs tunnel set-worker --url https://<worker-host>`。这里传根地址，网页端才加 `/mcp`。
3. 在同一实例配置用 `npx wrangler secret put UPSTREAM_UPDATE_TOKEN --config <实例配置>` 写入上一步密钥。GRM 先以 `node cli.mjs switch "<项目绝对路径>"` 绑定该独立实例的工作区，再按该安装的说明启动或恢复服务；C2C 扩展在目标工作区运行 `setup`。让桥刷新上游，再运行下节公网检查。若发现临时主机名，先修复转发或桥的公网地址配置。保留既有实例的服务账号、状态目录和密钥。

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
| 怎样配对 | 在桥的授权页输入本次 ChatGPT 桥的配对码，确认连接，按提示安装或启用插件。 | 输入本次 Gemini 桥的配对码并确认关联。打开应用详情，在「应用操作」把「只读」组设为「始终允许」，确认 `workspace_info`、`list_directory`、`read_file`、`search_files`、`git_status` 和 `git_diff` 六项都已生效。重绑后同样核对。 |
| 怎样使用 | 回到目标对话，输入 `@` 选择刚添加的插件。 | 优先用「自动」。已有可调用的项目工具时直接读，缺工具时用 `@` 选中项目只读应用。单独查最新进展时，优先新开普通对话。 |

配对码只能用一次。打开授权页时，如果手头没有有效码，就用对应桥现场生成：ChatGPT 用 `node $c2c pair -w $project --json`，Gemini 公开桥用 `node $a2g pair -w $project --json`，GRM 则在该实例的配置环境中运行 `node cli.mjs pair`。有账号登录或授权提示时在服务自己的页面完成。界面入口可对照 [ChatGPT 官方说明](https://developers.openai.com/plugins/deploy/connect-chatgpt)和 [Gemini 官方说明](https://support.google.com/gemini/answer/17209137)。

## 确认读对项目，重启后再读一次

在每个已配对的网页对话里选中对应连接器，发送同一句话：

> 请调用 workspace_info 告诉我工作区名，再调用 read_file 读 README.md，把第一个标题和第一段原文发给我。

让本地 Agent 对照目标目录里的原文。若两个目录的 README 相同，改读一份能区分它们的非敏感文件。网页端报告的工作区和文件内容都吻合，才算该端接通。

Gemini 可以在同一对话同时使用 NotebookLM 和项目只读连接器。笔记本提供背景和历史，当前设计、图表和结果以这轮从本地读到的文件为准。未读到时先说明缺哪份文件，再提示用「自动」和 `@` 选中应用重试。已选中仍未返回时，提示重发或新开普通对话重试。

长期使用时，让系统在登录或开机后启动对应桥和隧道，沿用原工作区、运行账号及状态目录。Windows 可用任务计划程序，macOS 可用 launchd，Linux 可用 systemd。选一个不影响现有协作的时间重启该服务，再用原网页连接器读取同一文件。记录每端的连接器名、地址是否保持一致、实际读到的文件和重启复验结果。如果只能验证公网健康、尚未在网页读到文件，就把网页验读列为待办。

## 让下一个 Agent 找到项目

已有宿主私有连接手册时，更新其项目条目即可。新机器可把下面这些字段记在 `~/.config/gpt-with-gemini/workspaces/<项目名>.md`，同名项目用不同文件名。这里只记非密信息，不要保存 OAuth 令牌、配对码或隧道更新密钥。

| 字段 | 要记录的内容 |
| --- | --- |
| 项目 | 绝对路径、桥返回的工作区名或 ID |
| 网页端 | ChatGPT 或 Gemini、账号别名、连接器名、固定 MCP URL |
| 本机入口 | 桥 CLI 绝对路径、实例或服务名、状态目录、实际可复用的启动或恢复命令 |
| 验收 | 网页实际读到的文件与日期、服务重启后原连接器的复验结果 |
| 续聊（按需） | 仍在继续的任务名、对应产品和会话 UUID 或网页 URL |

后续接到「让 Gemini 网页版审这个项目」时，按项目路径找到这一条，进入对应会话、选中连接器、读任务所需文件即可。路径或工作区身份不符才修复绑定。
