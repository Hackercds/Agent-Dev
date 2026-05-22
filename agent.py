"""
Agent 核心 — 参考 nanobot loop.py + runner.py 设计

这是整个 Agent 最核心的文件，包含：
1. AgentLoop — 状态机驱动的主循环
2. AgentRunner — LLM 调用 + 工具执行的执行器
3. TurnState — 状态枚举和转换表
"""
import asyncio
import json
import time
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any, Callable

from loguru import logger

from memory import MemoryStore
from provider import LLMProvider, LLMResponse, ToolCallRequest
from tools.registry import get_tool_by_name


# =============================================================================
# 状态机定义 — nanobot loop.py 的核心设计
# =============================================================================

class TurnState(Enum):
    """Agent 处理一个用户消息时的状态"""
    RESTORE  = auto()  # 恢复会话历史
    BUILD    = auto()  # 构建 Prompt
    RUN      = auto()  # 运行 LLM + 工具循环
    SAVE     = auto()  # 保存历史到 memory
    RESPOND  = auto()  # 发送响应
    DONE     = auto()  # 完成


# 事件驱动的状态转换表 — nanobot 的精髓设计
_TRANSITIONS: dict[tuple[TurnState, str], TurnState] = {
    (TurnState.RESTORE, "ok"):  TurnState.BUILD,
    (TurnState.BUILD, "ok"):    TurnState.RUN,
    (TurnState.RUN, "ok"):      TurnState.SAVE,
    (TurnState.SAVE, "ok"):     TurnState.RESPOND,
    (TurnState.RESPOND, "ok"):  TurnState.DONE,
}


# =============================================================================
# AgentRunSpec & AgentRunResult — 执行配置和结果
# =============================================================================

@dataclass
class AgentRunSpec:
    """单次 Agent 执行的配置"""
    initial_messages: list[dict[str, Any]]
    tools: list[dict[str, Any]]  # 工具定义列表
    model: str
    max_iterations: int = 10
    max_tool_result_chars: int = 4000
    temperature: float = 0.7
    max_tokens: int = 4096
    workspace: str = "./workspace"
    session_key: str = "default"


@dataclass
class AgentRunResult:
    """Agent 执行结果"""
    final_content: str | None
    messages: list[dict[str, Any]]
    tools_used: list[str] = field(default_factory=list)
    stop_reason: str = "completed"
    error: str | None = None


# =============================================================================
# Hook 系统 — 参考 nanobot hook.py
# =============================================================================

class AgentHook:
    """生命周期钩子基类"""
    
    async def before_iteration(self, context: dict) -> None:
        pass
    
    async def after_iteration(self, context: dict) -> None:
        pass
    
    def finalize_content(self, context: dict, content: str | None) -> str | None:
        return content


class CompositeHook(AgentHook):
    """组合多个 Hook，错误隔离"""
    
    def __init__(self, hooks: list[AgentHook]):
        self._hooks = hooks
    
    async def before_iteration(self, context: dict) -> None:
        for h in self._hooks:
            try:
                await h.before_iteration(context)
            except Exception:
                logger.exception(f"Hook before_iteration error in {type(h).__name__}")
    
    async def after_iteration(self, context: dict) -> None:
        for h in self._hooks:
            try:
                await h.after_iteration(context)
            except Exception:
                logger.exception(f"Hook after_iteration error in {type(h).__name__}")
    
    def finalize_content(self, context: dict, content: str | None) -> str | None:
        for h in self._hooks:
            try:
                content = h.finalize_content(context, content)
            except Exception:
                logger.exception(f"Hook finalize_content error in {type(h).__name__}")
        return content


# =============================================================================
# AgentRunner — LLM 调用 + 工具执行循环
# 参考 nanobot runner.py，但简化了很多
# =============================================================================

class AgentRunner:
    """运行 LLM + 工具循环的核心执行器"""
    
    def __init__(self, provider: LLMProvider):
        self.provider = provider
    
    async def run(self, spec: AgentRunSpec, hook: AgentHook | None = None) -> AgentRunResult:
        """
        核心执行循环：
        1. 发消息给 LLM
        2. LLM 返回 content 或 tool_calls
        3. 如果有 tool_calls，执行工具，把结果塞回消息
        4. 循环直到 LLM 返回最终回复
        """
        hook = hook or AgentHook()
        messages = list(spec.initial_messages)
        tools_used = []
        final_content = None
        stop_reason = "completed"
        
        for iteration in range(spec.max_iterations):
            # ===== 1. 发送请求给 LLM =====
            context = {"iteration": iteration, "messages": messages}
            await hook.before_iteration(context)
            
            response = await self._request_model(spec, messages)
            
            # ===== 2. 处理 LLM 响应 =====
            if response.tool_calls:
                # LLM 调用了工具
                assistant_msg = {
                    "role": "assistant",
                    "content": response.content,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.name,
                                "arguments": json.dumps(tc.arguments),
                            }
                        }
                        for tc in response.tool_calls
                    ]
                }
                messages.append(assistant_msg)
                
                # 执行所有工具
                tool_results = []
                for tc in response.tool_calls:
                    result = await self._execute_tool(tc, spec)
                    tools_used.append(tc.name)
                    
                    # 截断过长的结果
                    result_content = result if isinstance(result, str) else str(result)
                    if len(result_content) > spec.max_tool_result_chars:
                        result_content = result_content[:spec.max_tool_result_chars] + "..."
                    
                    tool_results.append({
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": result_content,
                    })
                    messages.append(tool_results[-1])
                
                await hook.after_iteration(context)
                continue  # 继续循环，让 LLM 处理工具结果
            
            # ===== 3. LLM 返回最终回复 =====
            if response.content:
                final_content = hook.finalize_content(context, response.content)
                stop_reason = response.finish_reason or "stop"
                
                messages.append({
                    "role": "assistant",
                    "content": final_content,
                })
                break
            
            # ===== 4. 空回复处理 =====
            if iteration >= spec.max_iterations - 1:
                final_content = "(No response received)"
                stop_reason = "max_iterations"
        
        return AgentRunResult(
            final_content=final_content,
            messages=messages,
            tools_used=tools_used,
            stop_reason=stop_reason,
        )
    
    async def _request_model(self, spec: AgentRunSpec, messages: list[dict]) -> LLMResponse:
        """调用 LLM"""
        return await self.provider.chat(
            messages=messages,
            tools=spec.tools if spec.tools else None,
            temperature=spec.temperature,
            max_tokens=spec.max_tokens,
        )
    
    async def _execute_tool(self, tool_call: ToolCallRequest, spec: AgentRunSpec) -> str:
        """执行单个工具"""
        tool = get_tool_by_name(tool_call.name)
        
        if tool is None:
            return f"Error: tool '{tool_call.name}' not found. Available tools: {[t['function']['name'] for t in spec.tools]}"
        
        # 参数校验
        errors = tool.validate_params(tool_call.arguments)
        if errors:
            return f"Error: Invalid parameters - {'; '.join(errors)}"
        
        try:
            # 注入 workspace 到工具
            if hasattr(tool, 'workspace'):
                tool.workspace = spec.workspace
            
            result = await tool.execute(**tool_call.arguments)
            return result if isinstance(result, str) else json.dumps(result)
        except Exception as e:
            return f"Error executing {tool_call.name}: {str(e)}"


# =============================================================================
# AgentLoop — 状态机驱动的主循环
# 参考 nanobot loop.py 的 TurnState 设计
# =============================================================================

class AgentLoop:
    """
    Agent 主循环 — 状态机驱动
    
    处理流程：
    RESTORE → BUILD → RUN → SAVE → RESPOND → DONE
    """
    
    def __init__(
        self,
        provider: LLMProvider,
        workspace: str = "./workspace",
        model: str = "gpt-4o-mini",
        max_iterations: int = 10,
        system_prompt: str = "",
    ):
        self.provider = provider
        self.workspace = workspace
        self.model = model
        self.max_iterations = max_iterations
        self.system_prompt = system_prompt or self._default_system_prompt()
        
        self.memory = MemoryStore(workspace)
        self.runner = AgentRunner(provider)
        
        logger.info("AgentLoop initialized with model={}, workspace={}", model, workspace)
    
    def _default_system_prompt(self) -> str:
        """默认系统提示词"""
        soul = self.memory.read_soul()
        user = self.memory.read_user()
        memory = self.memory.read_memory()
        
        parts = []
        
        parts.append("You are a helpful AI assistant.")
        
        if soul:
            parts.append(f"\n## Agent Identity (SOUL.md)\n{soul}")
        
        if memory:
            parts.append(f"\n## Long-term Memory\n{memory}")
        
        if user:
            parts.append(f"\n## User Information\n{user}")
        
        parts.append("\nYou have access to tools. Use them when needed to complete tasks.")
        
        return "\n\n".join(parts)
    
    async def handle_message(
        self,
        user_message: str,
        session_key: str = "default",
        history: list[dict] | None = None,
        hook: AgentHook | None = None,
    ) -> AgentRunResult:
        """
        处理用户消息 — 状态机驱动
        """
        # ===== RESTORE: 恢复历史 =====
        # history 参数已经包含了历史消息，这里直接使用
        
        # ===== BUILD: 构建消息列表 =====
        messages = []
        
        # 系统提示词
        messages.append({
            "role": "system",
            "content": self.system_prompt,
        })
        
        # 历史消息
        if history:
            for msg in history:
                messages.append(msg)
        
        # 用户消息
        messages.append({
            "role": "user",
            "content": user_message,
        })
        
        # ===== RUN: 执行 Agent =====
        # 获取工具定义
        from tools.registry import ALL_TOOLS
        tool_definitions = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.parameters,
                }
            }
            for tool in ALL_TOOLS
        ]
        
        spec = AgentRunSpec(
            initial_messages=messages,
            tools=tool_definitions,
            model=self.model,
            max_iterations=self.max_iterations,
            workspace=self.workspace,
            session_key=session_key,
        )
        
        result = await self.runner.run(spec, hook=hook)
        
        # ===== SAVE: 保存到历史记录 =====
        if result.messages:
            for msg in result.messages[len(messages):]:  # 只保存新增的消息
                if msg["role"] in ("user", "assistant"):
                    self.memory.append_history(
                        role=msg["role"],
                        content=msg.get("content", ""),
                        tools_used=msg.get("tools_used", []),
                    )
        
        return result
    
    async def chat(self, hook: AgentHook | None = None) -> None:
        """
        交互式聊天界面
        """
        print("=" * 60)
        print("🤖 My Agent Chat (type 'exit' to quit)")
        print("=" * 60)
        
        history = []
        
        while True:
            try:
                user_input = input("\n👤 You: ").strip()
            except (EOFError, KeyboardInterrupt):
                print("\n\nGoodbye!")
                break
            
            if not user_input:
                continue
            
            if user_input.lower() in ("exit", "quit", "q"):
                print("Goodbye!")
                break
            
            # 处理消息
            result = await self.handle_message(
                user_message=user_input,
                history=history,
                hook=hook,
            )
            
            # 更新历史
            history.extend([
                {"role": "user", "content": user_input},
                {"role": "assistant", "content": result.final_content},
            ])
            
            # 打印响应
            print(f"\n🤖 Agent: {result.final_content}")
            
            if result.tools_used:
                print(f"   [Tools used: {', '.join(result.tools_used)}]")
