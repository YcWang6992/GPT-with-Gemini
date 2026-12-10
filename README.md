# GPT-with-Gemini

项目源码：[YcWang6992/GPT-with-Gemini](https://github.com/YcWang6992/GPT-with-Gemini) · 技能名：`gpt-with-gemini`（GPT with Gemini）

An agent skill connecting ChatGPT and Gemini Web with local Codex and Antigravity: read-only workspace access via MCP, shared skills, and planning, review and execution across existing conversations.

**把 ChatGPT、Gemini 网页版，与本地 Codex、Antigravity（AGY）桌面端和 CLI 连成一支配合默契的团队。**

告别在网页和本地窗口间来回复制代码、手动传文件，也告别单一模型的老毛病——网页端直接读你电脑里的真实项目，两个桌面端在你已经建好、正开着的原对话里双向实时互通，GPT 与 Gemini 围绕同一目标分工互补、互相把关。

---

## 为什么好用

### 1. 网页端直接看本地项目，告别复制粘贴
只需说一句把某个目录接到网页端，本地 Agent 就会帮你打通只读连接（支持自有域名或零成本 Cloudflare `workers.dev`）。接通后，**ChatGPT 网页版**和**Gemini 网页版**可以直接读取你电脑里的源码、文档、表格和最新修改——大局规划留在网页端，动手核查与落地交给本地，两边始终看的是同一版真实文件。

### 2. GPT × Gemini 跨家族互补，互相治短板
两个模型各有强项，也各有惯性：
- **Gemini / AGY** 擅长理解真实意图、立意规划、前端视觉与自然流畅的表达，但有时容易乐观跳步；
- **GPT / Codex** 擅长核查底层代码、数据口径、边界漏洞与严谨落地，但常常过度防御、爱加免责套话。

跨家族协作时，默认按一套清晰主序运转：**Gemini 侧先手立意与起草初稿 → GPT / Codex 侧对照真实文件核查事实与落地验证 → 回到同一位 Gemini 手里筛掉过度防御并改定 → GPT / Codex 侧终核事实与完整性后交付**。同家族跨端协作（如 `ChatGPT 网页 ↔ Codex` 或 `Gemini 网页 ↔ AGY`）则由网页端牵头规划、本地接力落地，既不抢活也不重复跑无用测试。

### 3. 两个桌面端实时互通，全过程可视化
以前跨 Agent 协作常常是“在看不见的后台 CLI 里跑完扔回一段字”。现在无论从 **AGY Desktop** 联系 **Codex Desktop**，还是从 **Codex Desktop** 联系 **AGY Desktop**，都可以直接把任务发进你**已经建好、正开着的桌面原对话**里：
- **AGY → Codex Desktop**：自动避开桌面写锁冲突，通过官方 `codex queue` 投递到由 Codex Desktop 持有的原线程队列里实时流式执行，并按唯一请求标识精确拿回该轮回复；
- **Codex → AGY Desktop**：直连运行中的 AGY Desktop 本地服务，先确认目标对话处于空闲再续聊（不打断正在运行的轮次），实时渲染全过程，也支持在对应项目下新建桌面可见对话；
- 无桌面端运行或需要显式走无头后台批处理（`--surface cli`）时，走官方 CLI。

### 4. 四个名字一喊就通，本地技能还能共享
无论从哪一端发起，用四个明确名字就能直接点名：

| 你在对话里喊的名字 | 默认去向 | 适用场景 |
| :--- | :--- | :--- |
| **Gemini** | Gemini 网页版 | 长文立意、方向规划、直读本地目录做整体把关 |
| **GPT / ChatGPT** | ChatGPT 网页版 | 网页端架构讨论、严谨复核、直读本地项目改动 |
| **AGY / Antigravity** | 本地 AGY（优先桌面原会话，否则 CLI） | 前端页面、视觉排版、自然中文成稿与先手规划 |
| **Codex** | 本地 Codex（优先桌面原会话，否则 CLI） | 底层代码核查、数据处理、防越界审计与自动化落地 |

此外，内置的 `peer.py list` 可以按项目和标题直接查出两个桌面端已建好的会话 UUID；内置的 `share_skill.py` 能让 Codex 和 AGY **共用同一份个人/项目技能目录**，只维护一套源码，不再到处复制粘贴。

---

## 日常怎么用

装好后不需要背复杂命令，直接像跟同事说话一样交代目标和伙伴就行：

- **让网页端直接读你本机目录**
  > 把 D:/项目/示例 接到 Gemini 网页版，让它先读一遍里面的 README 和核心脚本。

- **跨模型分工把文章或项目改好**
  > 和 AGY 一起把当前项目的 README 改顺：先让它立意并重写初稿，你核对所有命令和事实后交回它定稿。

- **两个桌面端在已建好的对话里实时联动**
  > 用 `peer.py list` 找到当前项目里标题叫「首页改版」的 Codex 桌面对话，把这轮结论直接发过去接着跑。

  也可以直接把 Codex Desktop 的线程链接（`codex://threads/<UUID>`）或 AGY 对话 UUID 贴进消息里。如果要在 Codex Desktop 侧栏新开一个带项目归属的可见对话，先在 Codex 桌面点一下新建再把链接 UUID 交给 `--session` 即可（AGY Desktop 侧则可直接新建项目桌面对话）。

---

## 快速开始

需要 Python 3.9+，以及你准备使用的官方客户端（Codex / Antigravity）已登录。

1. **获取技能源码**（克隆到个人技能目录，已有 `~/.codex/skills/gpt-with-gemini` 可直接复用）：
   ```sh
   git clone https://github.com/YcWang6992/GPT-with-Gemini.git "$HOME/.agents/skills/gpt-with-gemini"
   ```
2. **让 AGY 共用同一份源码**：
   ```sh
   cd "$HOME/.agents/skills/gpt-with-gemini"
   python scripts/share_skill.py agy .
   ```
3. **看看当前有哪些可直接联动的桌面会话**（想按某个项目筛选时加上 `--workspace <项目目录>`）：
   ```sh
   python scripts/peer.py list all
   ```

之后直接在 Codex 或 AGY 里喊伙伴名字就能开干；需要接入 ChatGPT / Gemini 网页版时，直接告诉本地 Agent 即可按内置手册引导完成。

---

## 文档与脚本导航

- [完整协作规则（SKILL.md）](SKILL.md) — 协作主序、双向防偏见制衡、双桌面与网页路由细节
- [安装与首次初始化手册](references/install.md) — 本地 CLI 检查、共享登记与连通性验证
- [网页端只读连接配置](references/web-setup.md) · [零域名 `workers.dev` 全流程](references/workers-dev.md) — 让 ChatGPT / Gemini 网页版安全直读本地目录
- [个人与项目技能共享指南](references/skill-sync.md) — Codex 与 AGY 单源共用及网页技能打包
- [本地桌面与 CLI 交接脚本](scripts/peer.py) · [技能共享脚本](scripts/share_skill.py)
