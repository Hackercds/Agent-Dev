"""
工具基类 — 参考 nanobot tools/base.py 设计
"""
from abc import ABC, abstractmethod
from typing import Any


class Schema:
    """JSON Schema 校验工具"""
    
    @staticmethod
    def validate_value(val: Any, schema: dict[str, Any], path: str = "") -> list[str]:
        """校验值是否符合 schema，返回错误列表（空=通过）"""
        errors = []
        t = schema.get("type")
        label = path or "parameter"
        
        # 必填检查
        if schema.get("required") and val is None:
            errors.append(f"{label} is required")
            return errors
        
        if val is None:
            return errors
        
        # 类型检查
        if t == "string" and not isinstance(val, str):
            errors.append(f"{label} must be string")
        elif t == "integer" and not (isinstance(val, int) and not isinstance(val, bool)):
            errors.append(f"{label} must be integer")
        elif t == "number" and not isinstance(val, (int, float)):
            errors.append(f"{label} must be number")
        elif t == "boolean" and not isinstance(val, bool):
            errors.append(f"{label} must be boolean")
        elif t == "array" and not isinstance(val, list):
            errors.append(f"{label} must be array")
        elif t == "object" and not isinstance(val, dict):
            errors.append(f"{label} must be object")
        
        # 枚举检查
        if "enum" in schema and val not in schema["enum"]:
            errors.append(f"{label} must be one of {schema['enum']}")
        
        # 范围检查
        if t in ("integer", "number") and isinstance(val, (int, float)):
            if "min" in schema and val < schema["min"]:
                errors.append(f"{label} must be >= {schema['min']}")
            if "max" in schema and val > schema["max"]:
                errors.append(f"{label} must be <= {schema['max']}")
        
        # 字符串长度检查
        if t == "string":
            if "minLength" in schema and len(val) < schema["minLength"]:
                errors.append(f"{label} must be at least {schema['minLength']} chars")
            if "maxLength" in schema and len(val) > schema["maxLength"]:
                errors.append(f"{label} must be at most {schema['maxLength']} chars")
        
        return errors


class Tool(ABC):
    """工具基类 — 参考 nanobot Tool 设计"""
    
    @property
    @abstractmethod
    def name(self) -> str:
        """工具名称，LLM 用这个名字调用"""
        ...
    
    @property
    @abstractmethod
    def description(self) -> str:
        """工具描述，告诉 LLM 这个工具是干什么的"""
        ...
    
    @property
    def parameters(self) -> dict[str, Any]:
        """JSON Schema 格式的参数定义"""
        return {"type": "object", "properties": {}}
    
    @property
    def read_only(self) -> bool:
        """是否只读（无副作用）"""
        return False
    
    @property
    def exclusive(self) -> bool:
        """是否独占（不可与其他工具并行）"""
        return False
    
    def validate_params(self, params: dict[str, Any]) -> list[str]:
        """验证参数，返回错误列表"""
        schema = self.parameters
        if schema.get("type") != "object":
            return []
        return Schema.validate_value(params, {**schema, "required": schema.get("required", [])}, "")
    
    async def execute(self, **kwargs: Any) -> Any:
        """执行工具，返回结果字符串"""
        raise NotImplementedError
