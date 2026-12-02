# GPT-with-Gemini

在当前项目里直接说「和 AGY 一起审查这次修改」或「让 Gemini 网页版检查 README 的安装步骤」。Agent 会找到对应入口，把对方的具体意见和最终结果带回你现在的对话。同一任务会接着聊；想用某个已有对话时，告诉它标题或链接即可。

## 第一次用

- **本地协作**　Codex 与 AGY 通过两端的官方 CLI 读同一个项目目录。AGY 默认用 Gemini 4 Neon (High)。若该模型不可用，会尝试 Gemini 4 Hydrogen (XHigh)，并告诉你切换原因和结果。
- **网页协作**　说「把当前项目接到 ChatGPT 网页版」或指名 Gemini 网页版。Agent 先找现有连接，再按需建立 Cloudflare 入口、绑定项目、引导账号授权，并在网页对话中实际读一份文件。配置完成后，后续任务直接复用。[网页端配置步骤](references/web-setup.md)

本地 AGY 对话保存在 CLI 中，打开 `agy` 后用 `/resume → CLI` 按标题找记录。想在既有桌面对话里看到新回复，请在任务里指名该对话。CLI 导入桌面历史会生成副本。

## 安装

1. 把完整的 `gpt-with-gemini` 文件夹复制或解压到 `~/.codex/skills/`，确认 `~/.codex/skills/gpt-with-gemini/SKILL.md` 存在。新 agent 在同一台机器上可直接复用。使用 GitHub 已发布版本时也可以克隆仓库：

   ```sh
   git clone https://github.com/YcWang6992/GPT-with-Gemini.git ~/.codex/skills/gpt-with-gemini
   ```
2. 本地互调需要 Python 3.9+ 及接收方 CLI。在目标项目里检查 `python --version`、`codex --version` 或 `agy --help`。缺少 CLI 时使用[Codex 官方安装说明](https://developers.openai.com/codex/cli/)或[Antigravity CLI](https://antigravity.google/cli)。启动对应 CLI 完成首次登录，AGY 可用 `agy models` 核对账号的模型目录。Windows 默认安装的 AGY 即使未加入 PATH，脚本也会检查 `%LOCALAPPDATA%/agy/bin/agy.exe`。
3. 要让 AGY 也能发起协作，在 `~/.gemini/config/skills.json` 的 `entries` 数组中加入下项。已有同路径条目时，仅将技能名加入其已有的 `include_only` 列表；若该路径本来就包含全部技能，沿用原设置。使用本机绝对路径，重新加载技能。

   ```json
   {"path":"C:/Users/YOUR_NAME/.codex/skills","include_only":["gpt-with-gemini"]}
   ```

在项目里说「和 AGY 一起读 README，告诉我第一步做什么」，核对回报的原文即可验证本地接通。后续可以直接说「让它复核刚才的修改」。[Agent 协作指引](SKILL.md) · [CLI 脚本](scripts/peer.py)
