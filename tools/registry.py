"""
内置工具集
"""
from tools.search import WebSearchTool
from tools.calculator import CalculatorTool
from tools.filesystem import ReadFileTool, WriteFileTool, ListDirTool

# 工具注册表 — 所有可用工具
ALL_TOOLS = [
    WebSearchTool(),
    CalculatorTool(),
    ReadFileTool(),
    WriteFileTool(),
    ListDirTool(),
]

def get_tool_by_name(name: str) -> Tool | None:
    for tool in ALL_TOOLS:
        if tool.name == name:
            return tool
    return None
