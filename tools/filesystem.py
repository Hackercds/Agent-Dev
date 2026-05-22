"""
文件系统工具 — 演示写操作工具（exclusive=True 不可并行）
"""
import os
from pathlib import Path
from tools.base import Tool


class ReadFileTool(Tool):
    """读取文件内容"""
    
    def __init__(self, workspace: str = "./workspace"):
        self.workspace = Path(workspace)
    
    @property
    def name(self) -> str:
        return "read_file"
    
    @property
    def description(self) -> str:
        return "Read the content of a file from the workspace."
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to the file from workspace root",
                }
            },
            "required": ["path"],
        }
    
    @property
    def read_only(self) -> bool:
        return True
    
    async def execute(self, path: str) -> str:
        # 安全检查：不允许路径遍历
        safe_path = (self.workspace / path).resolve()
        if not str(safe_path).startswith(str(self.workspace.resolve())):
            return f"Error: path '{path}' is outside workspace"
        
        if not safe_path.exists():
            return f"Error: file '{path}' not found"
        
        try:
            content = safe_path.read_text(encoding="utf-8")
            if len(content) > 10000:
                content = content[:10000] + f"\n... (truncated, total {len(content)} chars)"
            return content
        except Exception as e:
            return f"Error reading file: {str(e)}"


class WriteFileTool(Tool):
    """写入文件内容"""
    
    def __init__(self, workspace: str = "./workspace"):
        self.workspace = Path(workspace)
    
    @property
    def name(self) -> str:
        return "write_file"
    
    @property
    def description(self) -> str:
        return "Write content to a file in the workspace. Creates the file if it doesn't exist."
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to the file from workspace root",
                },
                "content": {
                    "type": "string",
                    "description": "Content to write to the file",
                },
            },
            "required": ["path", "content"],
        }
    
    @property
    def read_only(self) -> bool:
        return False  # 写操作，有副作用
    
    @property
    def exclusive(self) -> bool:
        return True  # 写文件必须独占，不能和其他写操作并行
    
    async def execute(self, path: str, content: str) -> str:
        safe_path = (self.workspace / path).resolve()
        if not str(safe_path).startswith(str(self.workspace.resolve())):
            return f"Error: path '{path}' is outside workspace"
        
        try:
            safe_path.parent.mkdir(parents=True, exist_ok=True)
            safe_path.write_text(content, encoding="utf-8")
            return f"Successfully wrote {len(content)} characters to '{path}'"
        except Exception as e:
            return f"Error writing file: {str(e)}"


class ListDirTool(Tool):
    """列出目录内容"""
    
    def __init__(self, workspace: str = "./workspace"):
        self.workspace = Path(workspace)
    
    @property
    def name(self) -> str:
        return "list_dir"
    
    @property
    def description(self) -> str:
        return "List files and directories in a workspace directory."
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "description": "Relative path to the directory from workspace root (default: root)",
                    "default": ".",
                }
            },
            "required": [],
        }
    
    @property
    def read_only(self) -> bool:
        return True
    
    async def execute(self, path: str = ".") -> str:
        safe_path = (self.workspace / path).resolve()
        if not str(safe_path).startswith(str(self.workspace.resolve())):
            return f"Error: path '{path}' is outside workspace"
        
        if not safe_path.exists():
            return f"Error: directory '{path}' not found"
        
        if not safe_path.is_dir():
            return f"Error: '{path}' is not a directory"
        
        try:
            items = []
            for item in sorted(safe_path.iterdir()):
                item_type = "📁" if item.is_dir() else "📄"
                items.append(f"{item_type} {item.name}")
            if not items:
                return f"Directory '{path}' is empty"
            return "\n".join(items)
        except Exception as e:
            return f"Error listing directory: {str(e)}"
