"""
Agent 入口 — 运行交互式聊天或单次查询
"""
import asyncio
import os
import sys
from pathlib import Path

# 添加当前目录到 path
sys.path.insert(0, str(Path(__file__).parent))

from agent import AgentLoop, AgentHook
from memory import MemoryStore


def create_sample_workspace():
    """创建示例工作空间和引导文件"""
    workspace = Path(__file__).parent / "workspace"
    workspace.mkdir(exist_ok=True)
    
    # SOUL.md — Agent 身份
    soul_file = workspace / "SOUL.md"
    if not soul_file.exists():
        soul_file.write_text("""You are a helpful coding assistant.
You are patient and thorough in explaining concepts.
When writing code, you always add helpful comments.
You specialize in Python and web development.""", encoding="utf-8")
    
    # USER.md — 用户信息
    user_file = workspace / "USER.md"
    if not user_file.exists():
        user_file.write_text("""Name: Zhang Chengdu
Goals: Learning AI Agent development
Background: Test engineer looking to transition to AI application development
Preferred language: Chinese (Simplified)""", encoding="utf-8")
    
    # MEMORY.md — 初始为空
    memory_file = workspace / "memory"
    memory_file.mkdir(exist_ok=True)
    mem_md = memory_file / "MEMORY.md"
    if not mem_md.exists():
        mem_md.write_text("""# Long-term Memory

This file stores important facts, decisions, and knowledge gathered over time.
""", encoding="utf-8")
    
    print(f"✅ Workspace created at: {workspace.absolute()}")


async def main():
    """主入口"""
    # 检查 API Key
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("❌ Error: OPENAI_API_KEY environment variable not set")
        print("   Run: export OPENAI_API_KEY='your-key-here'")
        sys.exit(1)
    
    # 创建工作空间
    create_sample_workspace()
    
    # 初始化 Agent
    agent = AgentLoop(
        provider=type("Provider", (), {
            "__init__": lambda self, api_key, **kw: setattr(self, "api_key", api_key) or setattr(self, "model", kw.get("model", "gpt-4o-mini")) or setattr(self, "base_url", kw.get("base_url", "https://api.openai.com/v1"))
        })(),
        # 实际使用我们自己的 provider
        # 但这里为了简化，直接用环境变量
        workspace="./workspace",
        model=os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
        max_iterations=10,
    )
    
    # 重新设置 provider（用我们真正的 Provider 类）
    from provider import LLMProvider
    agent.provider = LLMProvider(
        api_key=api_key,
        model=agent.model,
        base_url=os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1"),
    )
    
    # 自定义 Hook — 记录每次迭代
    class LoggingHook(AgentHook):
        async def before_iteration(self, context):
            print(f"   [Iteration {context['iteration']}] Sending to LLM...")
        
        async def after_iteration(self, context):
            print(f"   [Iteration {context['iteration']}] Received response")
    
    hook = LoggingHook()
    
    # 命令行参数判断
    if len(sys.argv) > 1:
        # 单次查询模式
        user_message = " ".join(sys.argv[1:])
        print(f"🔍 Query: {user_message}\n")
        
        result = await agent.handle_message(
            user_message=user_message,
            hook=hook,
        )
        
        print(f"🤖 Response:\n{result.final_content}")
        
        if result.tools_used:
            print(f"\n🔧 Tools used: {', '.join(result.tools_used)}")
        
        if result.stop_reason:
            print(f"\n📊 Stop reason: {result.stop_reason}")
    
    else:
        # 交互式聊天模式
        await agent.chat(hook=hook)


if __name__ == "__main__":
    print("🚀 Starting My Agent...\n")
    asyncio.run(main())
