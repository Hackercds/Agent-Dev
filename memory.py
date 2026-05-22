"""
记忆系统 — 参考 nanobot memory.py 的三层记忆设计
"""
import json
import os
from pathlib import Path
from datetime import datetime


class MemoryStore:
    """
    三层记忆系统：
    - Layer 1: SOUL.md / USER.md — 身份和用户信息
    - Layer 2: MEMORY.md — 长时记忆（LLM 总结的事实）
    - Layer 3: history.jsonl — 短期记忆（原始对话记录）
    """
    
    def __init__(self, workspace: str = "./workspace"):
        self.workspace = Path(workspace)
        self.memory_dir = self.workspace / "memory"
        self.memory_dir.mkdir(parents=True, exist_ok=True)
        
        # 文件路径
        self.memory_file = self.memory_dir / "MEMORY.md"
        self.history_file = self.memory_dir / "history.jsonl"
        self.soul_file = self.workspace / "SOUL.md"
        self.user_file = self.workspace / "USER.md"
        self.cursor_file = self.memory_dir / ".cursor"
        
        # 确保文件存在
        for f in [self.memory_file, self.soul_file, self.user_file]:
            f.touch(exist_ok=True)
    
    # ===== Layer 1: 身份记忆 =====
    
    def read_soul(self) -> str:
        """读取 Agent 身份"""
        return self.soul_file.read_text(encoding="utf-8") or ""
    
    def write_soul(self, content: str) -> None:
        """写入 Agent 身份"""
        self.soul_file.write_text(content, encoding="utf-8")
    
    def read_user(self) -> str:
        """读取用户信息"""
        return self.user_file.read_text(encoding="utf-8") or ""
    
    def write_user(self, content: str) -> None:
        """写入用户信息"""
        self.user_file.write_text(content, encoding="utf-8")
    
    # ===== Layer 2: 长时记忆 =====
    
    def read_memory(self) -> str:
        """读取长时记忆"""
        return self.memory_file.read_text(encoding="utf-8") or ""
    
    def write_memory(self, content: str) -> None:
        """写入长时记忆"""
        self.memory_file.write_text(content, encoding="utf-8")
    
    def append_memory(self, new_facts: str) -> None:
        """追加新事实到记忆"""
        existing = self.read_memory()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        entry = f"\n\n## [{timestamp}] New Facts\n\n{new_facts}"
        self.write_memory(existing + entry)
    
    # ===== Layer 3: 短期记忆（对话历史）=====
    
    def _get_cursor(self) -> int:
        """获取当前游标位置"""
        if self.cursor_file.exists():
            try:
                return int(self.cursor_file.read_text().strip())
            except ValueError:
                pass
        return 0
    
    def _set_cursor(self, cursor: int) -> None:
        """设置游标位置"""
        self.cursor_file.write_text(str(cursor))
    
    def append_history(self, role: str, content: str, tools_used: list[str] = None) -> int:
        """
        添加一条历史记录到 history.jsonl
        返回新的游标位置
        """
        cursor = self._get_cursor()
        
        # 读取现有历史
        entries = self._read_entries()
        
        # 添加新条目
        entry = {
            "cursor": cursor + 1,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "role": role,
            "content": content,
            "tools": tools_used or [],
        }
        entries.append(entry)
        
        # 只保留最近 1000 条
        if len(entries) > 1000:
            entries = entries[-1000:]
            # 更新游标
            new_cursor = entries[-1]["cursor"]
            self._set_cursor(new_cursor)
        
        # 写回文件（原子写入）
        self._write_entries(entries)
        
        return cursor + 1
    
    def read_recent_history(self, limit: int = 50) -> list[dict]:
        """读取最近的 N 条历史"""
        entries = self._read_entries()
        return entries[-limit:] if entries else []
    
    def _read_entries(self) -> list[dict]:
        """读取所有历史条目"""
        if not self.history_file.exists():
            return []
        
        entries = []
        with open(self.history_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return entries
    
    def _write_entries(self, entries: list[dict]) -> None:
        """原子写入历史（先写临时文件再 rename）"""
        tmp = self.history_file.with_suffix(".jsonl.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            for entry in entries:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        tmp.replace(self.history_file)
    
    def summarize_and_consolidate(self, llm_call) -> bool:
        """
        当历史太长时，调用 LLM 总结旧历史，写入 MEMORY.md
        这是 nanobot Consolidator 的简化版
        """
        entries = self._read_entries()
        if len(entries) < 20:
            return False  # 不需要压缩
        
        # 取最早的 30 条和最新的 10 条
        recent = entries[-10:]
        to_summarize = entries[:-10]
        
        # 构造摘要请求
        history_text = "\n".join(
            f"[{e['timestamp']}] {e['role']}: {e['content'][:200]}"
            for e in to_summarize
        )
        
        summary_prompt = f"""Please summarize the following conversation history into key facts and important information.
Format as bullet points. Focus on what the user cares about and what decisions were made.

Conversation:
{history_text}

Summary:"""
        
        # 调用 LLM 总结
        import asyncio
        response = asyncio.get_event_loop().run_until_complete(
            llm_call([{"role": "user", "content": summary_prompt}], tools=None)
        )
        
        if response.content:
            # 写入 MEMORY.md
            self.append_memory(f"### Summary of {len(to_summarize)} older exchanges:\n{response.content}")
            
            # 只保留最近的条目
            self._write_entries(recent)
            new_cursor = recent[-1]["cursor"] if recent else 0
            self._set_cursor(new_cursor)
            return True
        
        return False
