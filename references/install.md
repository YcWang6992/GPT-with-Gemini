# 安装与首次初始化手册

本手册供本地 Agent 在首次安装、环境缺项或接入新入口时按需执行，只配置用户本次点名的那一端。

## 1. 复用或获取技能源码

先检查本机是否已经有合适的项目安装或个人安装（例如既有的 `~/.codex/skills/gpt-with-gemini` 或 `~/.agents/skills/gpt-with-gemini`），有现成的就直接复用。全新安装时，从 [GitHub Release](https://github.com/YcWang6992/GPT-with-Gemini/releases/latest) 下载本地安装包解压，或克隆仓库到 `~/.agents/skills/`，两者二选一即可。

```sh
git clone https://github.com/YcWang6992/GPT-with-Gemini.git "$HOME/.agents/skills/gpt-with-gemini"
```

如果本机只有 AGY 环境，同样先把源码下载或克隆到一个长期保留的目录，再做下面的 AGY 登记。如果旧目录里已经有同名副本，先按[技能同步指南](skill-sync.md)比对后再更新。升级技能不会影响已经配好的网页连接。

## 2. 检查并安装官方 CLI

本地协作只在本机调用你已登录的官方 `codex` 和 `agy` CLI 正常收发任务，不经过第三方反代或中转。只检查本次需要调用的那一端，确认 Python 3.9+（`python --version`）和对应 CLI（`codex --version` 或 `agy --help`）。

如果缺少所需 CLI，由 Agent 按官方说明完成安装（[Codex CLI](https://developers.openai.com/codex/cli/) / [Antigravity CLI](https://antigravity.google/cli)）并核对安装位置。Windows 默认安装的 AGY 即使未加入 PATH，脚本也会自动查找 `%LOCALAPPDATA%/agy/bin/agy.exe`。官方客户端的账号登录由用户本人完成。

## 3. 让 AGY 共用同一份源码

进入刚刚安装好的 `gpt-with-gemini` 目录，运行下面命令把当前实体目录登记给 AGY。该命令可以重复运行，会保留原有筛选并顺手修好指向同一来源的 `~` 路径。

```sh
python scripts/share_skill.py agy .
```

其他个人技能的双向共享、旧副本合并及项目内 `.agents/skills/` 的做法见[技能同步指南](skill-sync.md)。

## 4. 用真实项目文件验证本地通道

切到目标项目目录，用技能安装目录里的 `peer.py` 跑一次真实读文件检查，确认返回内容与本地原文一致。下面示例适用于 `~/.agents/skills/` 安装的 PowerShell 环境。

```powershell
python "$HOME/.agents/skills/gpt-with-gemini/scripts/peer.py" agy --new --workspace . --file README.md --message "请读这个项目的 README.md，发回第一行标题。"
```

如果本机沿用的是 `~/.codex/skills/gpt-with-gemini`，把脚本路径换成实际安装位置。如果要验证本地 Codex，把命令里的 `agy` 换成 `codex`。保持 `--workspace` 指向目标项目根目录。

## 5. 按需配置网页只读连接

如果用户本次要用到 Gemini 网页版或 ChatGPT 网页版，先查本机记录并复用已有健康入口。需要首次配置或修复时，由 Agent 按[网页配置指南](web-setup.md)处理本地桥和 Cloudflare 入口（支持自有域名或仅 Cloudflare 账号的 `workers.dev`）。Cloudflare 只负责转发网页端读取指定项目文件的请求，只有平台要求的账号登录和 OAuth 授权交由用户本人点确认，完成后在目标网页对话里实际读一份项目文件确认接通。
