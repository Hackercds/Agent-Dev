"""
搜索工具 — 模拟实现，实际用 duckduckgo_search 或 requests
"""
import httpx
from tools.base import Tool


class WebSearchTool(Tool):
    """搜索网页获取信息"""
    
    @property
    def name(self) -> str:
        return "web_search"
    
    @property
    def description(self) -> str:
        return (
            "Search the web for information. Use when you need to find "
            "current events, facts, or information you don't know. "
            "Returns top 5 search results with titles and snippets."
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query",
                    "minLength": 1,
                    "maxLength": 200,
                }
            },
            "required": ["query"],
        }
    
    @property
    def read_only(self) -> bool:
        return True
    
    async def execute(self, query: str) -> str:
        """实际项目中用 DuckDuckGo 或 SerpAPI"""
        # 这里用 httpbin 模拟返回
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://httpbin.org/json",
                    params={"query": query},
                    timeout=5.0,
                )
                return f"Search results for '{query}': [Simulated] Found 3 relevant articles."
        except Exception as e:
            return f"Search failed: {str(e)}"
