# GPT-with-Gemini

让 Codex 和 Antigravity（AGY）在各自的会话里一起做项目。比如改这份 README：Codex 把文件路径和要改的问题发给 AGY，Gemini 读原文、改开头、设计配图。Codex 拿回稿子，逐条核对功能和安装命令。想再改一版，就接着原来的会话聊。

## 第一次用

装好技能后，在 Codex 里说：

> 用 $gpt-with-gemini 和 AGY 一起改项目首页。可以新开会话。请它读 README.md，把第一段写给第一次接触项目的人。你核对命令，再把改好的版本给我。

也可以从 AGY 发起，例如请 Codex 在指定的会话里核查后端接口。知道会话名就报名字，有链接或 ID 可以直接给。遇到同名或无法判断该接哪一条，Agent 会先问你要新开还是续聊。

**在哪里看对方的回复？** 就在你发起任务的对话里。比如 Codex 请 AGY 审稿，Codex 会告诉你「AGY 命令行已回复」，摘出它的具体建议，并说明最终改了哪里。协作记录保存在 AGY 本地命令行，Antigravity 桌面侧栏可能看不到，Gemini 网页版也不会多出新聊天。想看原文，直接让 Codex 把刚才的回复贴出来就行。

要自己翻历史，在项目终端运行 `agy`，输入 `/resume`，在 **CLI** 页按会话标题搜索。若你希望回复出现在桌面里某个已有对话，发起任务时说明项目名和会话名，Agent 会先确认能否向原对话回写。把桌面对话导入 CLI 会产生一份副本。[AGY 会话选择器说明](https://antigravity.google/docs/cli/commands/resume)

## 怎样分工

| 任务 | 谁来做 | 交回什么 |
| --- | --- | --- |
| 事实、方案、后端 | GPT / Codex | 核实过的能力、可执行的方案、实现和测试结果 |
| 前端、视觉、文字 | Gemini / AGY | 页面实现、排版、读者能看懂的成稿，以及可删减的冗余 |
| 意见有分歧 | 双方对照具体文件或运行结果 | 比如 Gemini 建议去掉一段异常处理，Codex 检查调用方是否真的会遇到这个错误，再决定 |

## 两种连接方式

**两个本地 Agent 互联。** 自带的 Python 脚本调用对方的命令行，等它答完，把回复和会话 ID 一起交回来。两个 Agent 看到同一个项目目录，消息里带相对路径就能交接文档、代码或图片。需要把短文原文交给对方时，加上 `--attach-text 文件名`，脚本会读取 UTF-8 正文，随消息一起发送。图片或较大的文件适合用共享路径。跨机器使用时，先同步相同版本的文件。

**让网页端参与。** 在 ChatGPT 或 Gemini 的网页对话里，可以让模型直接读本地项目的一段代码或一份草稿。网页通过只读连接器看文件。你可以自己在对话里提问，也可以让本地 Agent 通过已授权的会话入口代发。

## 让网页端读到本地项目

第一次配置，把下面这句话发给 Codex 或 AGY。只用其中一个网页端时，写它的名字就行。

> 用 $gpt-with-gemini 给当前项目接上 ChatGPT 和 Gemini 网页版。先查有没有能复用的连接，帮我配好固定的 Cloudflare 地址，到需要我登录或授权时告诉我。最后让两个网页分别报出项目名、读出 README 第一段，重启连接服务后再验一次。

从零搭建固定入口，可以用公开的桥接工具和一个由 Cloudflare 托管 DNS 的自有域名。如果本机已装带 Worker 适配器的桥，也可以沿用或恢复它的 `workers.dev` 地址。具体安装步骤、网页填写项和读文件验证见[网页端连接指南](references/web-setup.md)。

## 安装

本地互联需要 Python 3.9 及以上，以及已分别登录的 Codex CLI 和 Antigravity CLI（`agy`）。在终端执行：

```sh
git clone https://github.com/YcWang6992/GPT-with-Gemini.git ~/.codex/skills/gpt-with-gemini
```

要让 AGY 共用同一份技能，在 `~/.gemini/config/skills.json` 的 `entries` 中加入下面这项，把路径换成本机绝对路径。已有技能目录就将 `gpt-with-gemini` 加到原来的 `include_only` 列表。旧版用户把该列表里的 `llm-collab` 改成新名字，并将旧安装目录迁移到新路径。重新载入技能后，可用 `$gpt-with-gemini` 调用。

```json
{
  "path": "C:/Users/YOUR_NAME/.codex/skills",
  "include_only": ["gpt-with-gemini"]
}
```

## 在终端验证一轮

在含有 `README.md` 的 Git 工作区运行。以下路径写法适用于 PowerShell 或 Bash，Python 命令可换成本机的 `python3`。

```sh
python ~/.codex/skills/gpt-with-gemini/scripts/peer.py agy --new --workspace . --file README.md --message "读第一段，用一句话说清这个项目做什么。"
```

终端会返回 `session` 和 `reply`。复制 **AGY 的 UUID** 替换下例中的 `AGY_UUID`，验证它能接着上一轮修改。反向调用时，把接收方换成 `codex`，选择新建或提供 **Codex 自己的 UUID**。

```sh
python ~/.codex/skills/gpt-with-gemini/scripts/peer.py agy --session AGY_UUID --workspace . --message "把刚才那句话改得更口语一点。"
```

[协作规则](SKILL.md) · [命令行脚本](scripts/peer.py) · [AGY 命令行文档](https://antigravity.google/docs/cli/headless/) · [MIT 许可证](LICENSE)
