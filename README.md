# GPT-with-Gemini

在项目目录里直接说「和 Gemini 一起把这套说明改顺」，或者「让 ChatGPT 网页版先给这个项目出迁移方案」。Agent 会先对齐这轮要交付什么，再调用对方官方 CLI 的技能和工具，把核实后的结果交回你现在的对话。

## 平时怎么协作

如果目标还不唯一，Agent 会先问一个能决定交付物和完成标准的问题，不会直接猜着干。目标清楚就直接推进，不用日常步骤打断你。

本地 GPT 与 Gemini 合作时，两边看同一份材料、先各出主意，再交换关键分歧并合成一份计划分工完成。邀请 ChatGPT 或 Gemini 网页版时，默认由网页端牵头规划，本地负责核实、落地和验证，改完后也可以把改动范围与证据发回同一网页对话复审。凡是交给读者的文字——包括标题、文档、说明和最终回复——默认先由 Gemini 完整起草，再由 GPT 核对事实、遗漏和可读性，原稿交回 Gemini 自行取舍定稿后交付。行文以简洁、通俗、内容详实为准，少用工程化术语，也不堆免责套话。

本地协作只在本机调用你已登录的官方 `codex` 和 `agy` CLI 正常收发任务，不走第三方反代或中转。网页协作时的 Cloudflare 入口也只用来把网页端读取指定项目文件的请求转到本机只读桥。两者都各自遵循对应平台的账号与使用规则。Codex 默认用 **GPT-6.2 Astra / max**，AGY 默认用 **Gemini 4 Neon (High)**，开跑前遇到首选模型不可用或限流会自动尝试 **Hydrogen XHigh** 一次并告诉你原因。

## 安装与开始使用

1. **把技能放到 Codex 的个人技能目录**
   既有的 `~/.codex/skills/` 可以继续沿用，新机器推荐装到 `~/.agents/skills/`。你可以直接解压 [GitHub Release 里的本地安装包](https://github.com/YcWang6992/GPT-with-Gemini/releases/latest)，或者克隆仓库：

   ```sh
   git clone https://github.com/YcWang6992/GPT-with-Gemini.git "$HOME/.agents/skills/gpt-with-gemini"
   ```

   安装或更新本技能不会影响本机已经配好的网页连接。

2. **确认运行环境**
   在项目里确认 Python 3.9+（`python --version`）以及接收方官方 CLI（`codex --version` 或 `agy --help`），并完成各自登录。Windows 默认安装的 AGY 即使没加入 PATH，脚本也会自动查找 `%LOCALAPPDATA%/agy/bin/agy.exe`。
   [Codex CLI](https://developers.openai.com/codex/cli/) · [Antigravity CLI](https://antigravity.google/cli)

3. **注册给 AGY 共用同一份源码**
   进入你刚刚安装好的 `gpt-with-gemini` 目录，运行下面这一句，让 AGY 直接复用同一份技能源码，不用另拷副本：

   ```sh
   python scripts/share_skill.py agy .
   ```

   如果以后还要共享其他个人技能，或者在项目里放 `.agents/skills/`，参考[技能同步与发布指南](references/skill-sync.md)。

4. **试一次本地协作**
   回到任意项目目录，说一句「和 AGY 一起审 README 的安装步骤」，对方读完文件后会把意见和结果带回当前对话。AGY 的 CLI 历史可以在交互界面里用 `/resume → CLI` 找到。想续聊某个已有桌面对话，直接告诉 Agent 标题或链接就行。

5. **按需接入网页端**
   想让网页版直接读本地项目时，说「把当前项目接到 Gemini 网页版」或「接到 ChatGPT 网页版」。Agent 会先检查本机有没有现成入口，再按需配置 Cloudflare 固定地址、网页授权和读文件核验。详细步骤见[网页端配置指南](references/web-setup.md)。

---

[Agent 协作指引](SKILL.md) · [本地交接脚本](scripts/peer.py) · [个人技能共享脚本](scripts/share_skill.py) · [技能同步与发布指南](references/skill-sync.md) · [网页端配置指南](references/web-setup.md)
