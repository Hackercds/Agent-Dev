# Agent 架构图 — 面试/学习用

## 一、Agent 本质

```
User → Agent Loop(LM + Tools + Memory) → Response

一句话：LLM 生成 tool_calls → 执行 → 回填结果 → 循环，直到无需工具
```

## 二、核心架构图

```
┌──────────────────────────────────────────────────────────────────┐
│                           User                                    │
└────────────────────────────┬─────────────────────────────────────┘
                             │ 问问题
                             ▼
┌──────────────────────────────────────────────────────────────────┐
│                        Agent Loop                                 │
│                                                                  │
│  while not done:                                                 │
│  ┌────────────────────────────────────────────────────────────┐  │
│  │ 1. Prompt(系统+历史+记忆) ──────────────────────► LLM   │  │
│  │    含 Tool Definitions                                     │  │
│  │ 2. LLM ◄────────────────────────────────────────────     │  │
│  │    ◄── response (content + tool_calls)                    │  │
│  │ 3. 有tool_calls?                                         │  │
│  │    ├─ 执行工具 ──► 结果 ──► 回填messages ──► 循环       │  │
│  │    └─ 无tool_calls? ──► 返回用户 ──► 结束               │  │
│  └────────────────────────────────────────────────────────────┘  │
│                                                                  │
│         ┌────────────────┬────────────────┐                    │
│         ▼                ▼                ▼                    │
│  ┌────────────┐  ┌────────────┐  ┌────────────┐               │
│  │   Memory   │  │   Tools    │  │  LLM API   │               │
│  │  记忆系统   │  │  工具集    │  │  底层模型   │               │
│  └────────────┘  └────────────┘  └────────────┘               │
└──────────────────────────────────────────────────────────────────┘
```

## 三、组件详解

```
┌─────────────────────────────────────────────────────────────────┐
│  Tool Registry         工具注册表                               │
│  ┌─────────┬─────────┬─────────┬─────────┐                    │
│  │SearchTool│Calculator│FileTool │  ...   │  工具名 → 实现      │
│  └─────────┴─────────┴─────────┴─────────┘                    │
│  每个工具有: name / description / parameters / execute()        │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│  Memory 记忆系统          三层存储                               │
│  ┌────────────┬────────────┬────────────┐                      │
│  │SOUL.md    │MEMORY.md   │history.jsonl│                     │
│  │Agent身份   │LLM总结     │对话历史    │                      │
│  │直写文件    │长时知识    │append-only │                      │
│  └────────────┴────────────┴────────────┘                      │
└─────────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────────┐
│  Agent Loop 状态机         参考 nanobot loop.py                 │
│                                                                  │
│  RESTORE ──► BUILD ──► RUN ──► SAVE ──► RESPOND ──► DONE      │
│  恢复历史      构建Prompt   LLM循环     保存记忆     发响应     │
│                                                                  │
│  _TRANSITIONS 表驱动状态转换：                                    │
│  (RESTORE,"ok")  → BUILD                                        │
│  (BUILD,"ok")    → RUN                                          │
│  (RUN,"ok")      → SAVE                                         │
│  ...                                                             │
└─────────────────────────────────────────────────────────────────┘
```

## 四、代码极简版（120行核心）

```python
# agent.py — 全部 Agent 逻辑，120 行

from dataclasses import dataclass
from typing import Any

@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]

@dataclass
class LLMResponse:
    content: str | None
    tool_calls: list[ToolCall]
    finish_reason: str = "stop"

# ---- 工具系统 ----

class Tool:
    @property
    def name(self) -> str: ...
    @property
    def description(self) -> str: ...
    @property
    def parameters(self) -> dict: ...
    async def execute(self, **kwargs) -> str: ...

class ToolRegistry:
    def __init__(self): self._tools = {}
    def register(self, t: Tool): self._tools[t.name] = t
    def get(self, name: str) -> Tool | None: return self._tools.get(name)
    def definitions(self) -> list[dict]:
        return [{"name":t.name, "description":t.description, "parameters":t.parameters}
                for t in self._tools.values()]

# ---- Agent 核心 ----

class Agent:
    """
    LLM + 工具 + 循环
    1. 构建 messages
    2. 发给 LLM → response
    3. 有tool_calls? → 执行 → 回填 → 循环
    4. 无tool_calls? → 返回
    """
    def __init__(self, llm, tools: ToolRegistry, system_prompt: str = ""):
        self.llm = llm
        self.tools = tools
        self.system_prompt = system_prompt or "You are a helpful assistant."

    async def run(self, user_message: str, history: list[dict] = None, max_iterations: int = 10) -> str:
        messages = [{"role": "system", "content": self.system_prompt}]
        if history: messages.extend(history)
        messages.append({"role": "user", "content": user_message})

        for _ in range(max_iterations):
            response = await self.llm.chat(messages, self.tools.definitions())

            if not response.tool_calls:
                return response.content or "(no content)"

            for tc in response.tool_calls:
                tool = self.tools.get(tc.name)
                result = await tool.execute(**tc.args) if tool else f"Error: unknown tool '{tc.name}'"
                messages.append({"role": "tool", "name": tc.name, "content": str(result)[:2000]})

        return "(max iterations)"

# ---- 三个内置工具 ----

class CalculatorTool(Tool):
    @property
    def name(self): return "calculator"
    @property
    def description(self): return "Calculate a math expression"
    @property
    def parameters(self): return {"type":"object","properties":{"expr":{"type":"string"}},"required":["expr"]}
    async def execute(self, expr: str) -> str:
        import ast, math
        try: return str(eval(expr, {"__builtins__":{}}, {"math":math}))
        except: return "Error: invalid"

class SearchTool(Tool):
    @property
    def name(self): return "search"
    @property
    def description(self): return "Search the web"
    @property
    def parameters(self): return {"type":"object","properties":{"query":{"type":"string"}},"required":["query"]}
    async def execute(self, query: str) -> str:
        return f"[Simulated] results for: {query}"

class ReadFileTool(Tool):
    def __init__(self, workspace: str = "./workspace"): self.workspace = workspace
    @property
    def name(self): return "read_file"
    @property
    def description(self): return "Read a file"
    @property
    def parameters(self): return {"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}
    async def execute(self, path: str) -> str:
        from pathlib import Path
        p = Path(self.workspace) / path
        return p.read_text(encoding="utf-8", errors="replace")[:5000] if p.exists() else f"Error: not found"
```

## 五、nanobot → my-agent 对照

| nanobot | my-agent | 说明 |
|---------|----------|------|
| `loop.py` TurnState | `agent.py` 简化状态 | 完整对应 |
| `runner.py` AgentRunner | `Agent.run()` | 核心 while 循环 |
| `memory.py` MemoryStore | `memory.py` MemoryStore | 三层记忆 |
| `tools/base.py` Tool | `Tool` 基类 | 几乎相同 |
| `tools/registry.py` | `ToolRegistry` | 简化版 |
| `hook.py` AgentHook | 未实现 | 可扩展点 |
| `providers/base.py` | `provider.py` | 简化版 |

## 六、项目文件结构

```
my-agent/
├── agent.py          # 核心：Agent类 + Tool基类 + 3个示例工具 (120行精华版)
├── memory.py         # 三层记忆系统
├── provider.py       # LLM调用接口
├── main.py           # 入口
├── run_example.py    # 运行示例
├── requirements.txt
├── workspace/        # 工作目录
│   ├── SOUL.md      # Agent身份
│   ├── USER.md      # 用户信息
│   └── memory/
│       └── MEMORY.md
└── docs/
    ├── ARCHITECTURE.md  # 本文件
    ├── INTERVIEW.md     # 面试题库
    └── BUSINESS.md      # 商业化核心
```
