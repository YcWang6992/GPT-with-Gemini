# `llm-collab`

**一套打破平台围墙的跨模型协作技能：让本地执行端（`Codex` / `Antigravity`）与网页端大模型（`ChatGPT Web` / `Gemini Web`）基于只读工作区实时协同，各自扬长避短。**

---

## 为什么需要 `llm-collab`？

在实际开发和科研工程里，单靠一个模型闭门造车往往会撞上各自的性格盲区，而不同厂商的生态又互相割裂：

- **Gemini 的长板与短板**：审美与前端设计出众、全局理解和表达能力极强，但缺少实时代码现场时容易出现**幻觉**，凭记忆脑补文件路径、符号或接口行为。
- **GPT 的长板与短板**：后端架构、工程边界与逻辑严密性极其扎实，但在信息不全或独立写代码时容易**过度防御**，堆出不必要的兜底分支与冗余抽象。
- **工具生态割裂**：`Codex` 默认只对接 ChatGPT，`Antigravity (AGY)` 主要走 Gemini 体系；想让 **Codex 请教 Gemini**，或让 **AGY 请 GPT 独立把关**，通常只能退回低效的手动复制粘贴。

`llm-collab` 通过 **浏览器控制面 + 只读 MCP 数据面** 打通这堵墙，把 **本地动手** 和 **云端动脑** 彻底解耦：

- **让 Gemini 少幻觉**：网页端不再凭记忆猜代码，而是通过只读 MCP 实时调用 `workspace_info`、`read_file`、`search_*`、`git_diff`，所有建议与审查结论必须落到真实文件和现场输出上。
- **让 GPT 少防御**：本地执行端（Codex / AGY）掌握真实主线与落地尺度，GPT 只基于真实改动做严谨审计与边界查漏，不再盲写过度防御代码；本地 Agent 也会逐条核实意见，只修正成立的真问题。
- **跨平台自由搭配**：支持 **`Codex × Gemini`**、**`AGY × ChatGPT`**、同任务拆分「Gemini 出前端/方案 → 本地实现 → GPT 做后端/边界审查」，怎么顺手怎么组合。

---

## 跨平台 `2 × 2` 协作矩阵

```text
   本地执行端（写代码 · 跑测试 · Git）            跨端桥梁                  网页端智囊（规划 · 表达 · 审查）
 ┌──────────────────────────────┐     ┌────────────────────────┐     ┌──────────────────────────┐
 │  OpenAI Codex                │ ──▶ │  浏览器控制面          │ ──▶ │  Gemini Web              │
 │  (Desktop / CLI)             │     │  （精简中文任务与摘要）│     │  前端 / 视觉 / 全局表达  │
 │                              │  ╳  ├────────────────────────┤  ╳  │                          │
 │  Google Antigravity (AGY)    │ ◀── │  只读 MCP 数据面       │ ◀── │  ChatGPT Web             │
 │                              │     │  （实时拉取文件与差异）│     │  后端 / 边界 / 严谨验收  │
 └──────────────────────────────┘     └────────────────────────┘     └──────────────────────────┘
```

| 协作组合 | 推荐分工 | 实际价值 |
| :--- | :--- | :--- |
| **Codex → Gemini Web** | Codex 负责本地高强度实现，Gemini 负责前端交互、界面审美、信息梳理与全局方案 | 把 Gemini 的前端与表达优势直接接进 Codex 工作流，并用只读 MCP 压住幻觉 |
| **AGY → ChatGPT Web** | AGY 负责推进改造，ChatGPT 负责后端逻辑推演、系统边界检查与独立 Code Review | 给 AGY 引入 GPT 的严密审查视角，同时由本地控制实现简洁度、避免过度防御 |
| **拆分双脑（规划 ≠ 审查）** | 一端负责方案/前端构思，本地落地后再交由另一端做盲测验收 | 交叉复核，不让同一个模型既当作者又当审稿人 |
| **同平台轻量回归** | `Codex ↔ ChatGPT` / `AGY ↔ Gemini` 直接复用 | 摆脱繁琐标签与状态机，轻量发请求、直接拿证据结论 |

---

## 核心特性

1. **轻量自然交互，零协议负担**
   抛弃 `[C2C]` 固定标签、`session`/`record` 状态命令和 1 KB 字数限制。只保留「**规划请求**」与「**审查请求**」两种简洁自然的中文短段落格式，开箱兼容 ChatGPT 与 Gemini。
2. **只读数据面，拒绝粘贴大段代码**
   浏览器对话框只传任务目标、约束边界、改动范围和精简验证结果（命令、通过数、关键报错摘要）；代码全文、目录树和 diff 统一由网页端通过 MCP 按需读取，避免上下文被整段日志淹没。
3. **按实际工具能力校准审查基线**
   先核对工作区身份是否匹配（不匹配立即停止），再确认当前只读连接器实际能读取哪一版变更：若 `git_diff` 仅覆盖工作区变更，未追踪新文件必须列出路径供 `read_file` 读取，已提交改动须注明 commit 与比较基线；拿不到指定基线或差异时诚实标注「证据不足」及实际覆盖范围，绝不空口给出“通过”。
4. **工作区身份校验与防串台**
   首次读取、切换目录或对上下文存疑时，先让网页端调用 `workspace_info` 确认绑定工作区；针对单实例热切换型连接器（如 `gemini-readonly-mcp`），显式标明切换对旧对话的全局影响，避免多项目并行串读。
5. **以页面状态为准的浏览器投递**
   同时适配 Codex 内置浏览器与 Antigravity 的浏览器控制能力；发送后先确认消息已实际出现在对话里再等待本轮回复，兼容深度思考模型前置耗时，绝不因等待超期重复发信。
6. **Codex 与 AGY 共用单一真源**
   只在 Codex 技能目录维护唯一一份 `llm-collab`，Antigravity 通过 `skills.json` 直接挂载读取，彻底告别两边各自修改、版本打架。

---

## 仓库结构

```text
llm-collab/
├── SKILL.md                  # 核心跨模型协作流程与规则（纯英文）
├── agents/
│   └── openai.yaml           # Codex 技能菜单显示配置（可选）
├── README.md                 # 中文使用说明
├── .gitignore                # 屏蔽 *.local.md、日志与密钥文件
└── LICENSE                   # MIT 开源协议
```

---

## 快速配置

### 1. 安装到 Codex（单一真源）

```bash
git clone https://github.com/YcWang6992/llm-collab-skill.git ~/.codex/skills/llm-collab
```

### 2. 挂载到 Antigravity（免拷贝共用）

在 `~/.gemini/config/skills.json` 中指向 Codex 的技能目录（Windows 端 Antigravity 需写完整绝对路径，不要用 `~/`）：

```json
{
  "entries": [
    {
      "path": "C:/Users/<YOUR_USER>/.codex/skills",
      "include_only": [
        "llm-collab"
      ]
    }
  ]
}
```

### 3. 搭配只读工作区 MCP 连接器

本技能可配合任何暴露只读工作区工具（`workspace_info`、`list_directory`、`read_file`、`search_*`、`git_status`、`git_diff`）的 MCP 桥使用：
- **对接 Gemini Web**：如 `gemini-readonly-mcp`（兼容 Gemini 严格 JSON Schema 校验，支持 OAuth 2.1/PKCE 与目录热切换）。
- **对接 ChatGPT Web**：如 `codex-with-chatgpt` 或标准的 OAuth Streamable HTTP MCP 连接器（推荐每个项目独立绑定固定入口）。

### 4. 私有配置与仓库完全隔离

**切勿将个人 Cloudflare Workers 地址、本机项目绝对路径、工作区 ID 或认证目录写进本仓库。**

请将连接器建桥、Worker 地址与本机绝对路径留在各自桥仓库文档或技能目录之外的本机文档中（例如 `~/.codex/llm-collab-local.md`），不要混入公开技能包，确保仓库本身始终保持零敏感信息。

---

## 常见用法示例

- **Codex 借力 Gemini 做前端 / 全局规划**：
  > 「用 `$llm-collab` 让 Gemini 读取当前前端目录和设计约束，给出结构改造方案，我本地核实后落地。」
- **AGY 借力 ChatGPT 做后端 / 边界独立审查**：
  > 「用 `$llm-collab` 把这一轮对 `src/auth/` 与单测的改动交到 ChatGPT 做独立审查；只挑真实成立的问题修改，避免过度防御。」
- **切换工作区并核对身份**：
  > 「用 `$llm-collab` 把 Gemini 切换到目标项目目录，并先让它调用 `workspace_info` 确认工作区名称与 ID 匹配。」

---

## 开源协议

[MIT License](LICENSE)
