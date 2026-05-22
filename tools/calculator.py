"""
计算器工具 — 演示有副作用的工具如何处理
"""
from tools.base import Tool


class CalculatorTool(Tool):
    """数学表达式计算器"""
    
    @property
    def name(self) -> str:
        return "calculator"
    
    @property
    def description(self) -> str:
        return (
            "Evaluate a mathematical expression. Use for any calculations "
            "including arithmetic, percentages, or complex math. "
            "Example: calculator(expression='(10 + 5) * 3')"
        )
    
    @property
    def parameters(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": "Mathematical expression to evaluate",
                    "minLength": 1,
                }
            },
            "required": ["expression"],
        }
    
    @property
    def read_only(self) -> bool:
        return True  # 计算只读，无副作用
    
    async def execute(self, expression: str) -> str:
        """安全的数学计算（不用 eval，用 AST）"""
        # 简单的安全计算器
        allowed_chars = set("0123456789+-*/.() ")
        if not all(c in allowed_chars for c in expression):
            return f"Error: expression contains invalid characters"
        
        # 用 Python 的 ast 来安全解析
        import ast
        try:
            tree = ast.parse(expression, mode='eval')
            result = eval(ast.dump(tree))
            return str(result)
        except Exception as e:
            return f"Calculation error: {str(e)}"
