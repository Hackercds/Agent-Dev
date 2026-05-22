# my-agent — 从零理解 Agent 开发

```
核心就一件事：
LLM 生成 tool_calls → 执行工具 → 回填结果 → 循环，直到无需工具
```

## 目录结构

```
my-agent/
├── agent.py              # 核心代码：Agent类 + Tool基类 + 3个示例工具（120行精华）
├── memory.py             # 三层记忆系统（参考nanobot设计）
├── provider.py            # LLM调用接口
├── main.py               # 入口
├── requirements.txt
├── workspace/            # 工作目录（SOUL.md / USER.md / memory/）
└── docs/
    ├── ARCHITECTURE.md  # 架构图 + 核心代码 + nanobot对照
    ├── INTERVIEW.md     # 面试题库（LLM/Prompt/RAG/Agent怎么答）
    └── BUSINESS.md       # 商业化核心（高并发/成本/安全/可观测/容错/多租户）
```

## 快速开始

```bash
# 安装依赖
pip install -r requirements.txt

# 设置API Key
export OPENAI_API_KEY='sk-xxxxx'

# 运行
python main.py "计算2+2，然后搜索AI新闻"
```

## 三份文档定位

| 文档 | 谁看 | 学什么 |
|------|------|-------|
| `ARCHITECTURE.md` | 入门/面试准备 | Agent是什么 + 代码怎么跑 |
| `INTERVIEW.md` | 面试前突击 | 怎么回答LLM/Prompt/RAG/Agent问题 |
| `BUSINESS.md` | 架构设计/商业化 | 企业级系统要解决哪些问题 |

## Agent 本质（30秒版本）

```
┌─────────────────────────────────────────────────┐
│  while not done:                                │
│    1. Prompt(系统+历史+记忆) ──► LLM           │
│    2. LLM ◄── 含工具定义                       │
│    3. LLM ──► response (content / tool_calls) │
│    4. 有tool_calls?                            │
│         执行工具 → 回填 → 循环                  │
│       无tool_calls?                             │
│         返回用户 → 结束                         │
└─────────────────────────────────────────────────┘
```

## 参考项目

- [nanobot](https://github.com/HKUDS/nanobot) — 本项目参考的完整Agent框架
