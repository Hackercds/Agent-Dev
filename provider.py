"""
LLM Provider — 统一接口，支持 OpenAI 兼容 API
"""
import json
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCallRequest:
    """LLM 发起的工具调用请求"""
    id: str
    name: str
    arguments: dict[str, Any]
    
    def __repr__(self):
        return f"ToolCall({self.name}, args={self.arguments})"


@dataclass
class LLMResponse:
    """LLM 的响应"""
    content: str | None
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    finish_reason: str = "stop"
    usage: dict[str, int] = field(default_factory=dict)


class LLMProvider:
    """LLM 调用接口"""
    
    def __init__(self, api_key: str, model: str = "gpt-4o-mini", 
                 base_url: str = "https://api.openai.com/v1"):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
    
    async def chat(self, messages: list[dict], 
                   tools: list[dict] | None = None,
                   temperature: float = 0.7,
                   max_tokens: int = 4096) -> LLMResponse:
        """调用 LLM，返回响应"""
        import httpx
        
        # 构建请求
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if tools:
            payload["tools"] = tools
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{self.base_url}/chat/completions",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()
        
        # 解析响应
        choice = data["choices"][0]
        message = choice["message"]
        
        # 提取工具调用
        tool_calls = []
        if "tool_calls" in message:
            for tc in message["tool_calls"]:
                func = tc["function"]
                # 解析参数
                try:
                    args = json.loads(func["arguments"])
                except json.JSONDecodeError:
                    args = {"_raw": func["arguments"]}
                
                tool_calls.append(ToolCallRequest(
                    id=tc["id"],
                    name=func["name"],
                    arguments=args,
                ))
        
        return LLMResponse(
            content=message.get("content"),
            tool_calls=tool_calls,
            finish_reason=choice.get("finish_reason", "stop"),
            usage=data.get("usage", {}),
        )
