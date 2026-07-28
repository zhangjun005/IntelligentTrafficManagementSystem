"""
设备命令注册表

集中管理服务器下发给开发板的命令规格。
规格在 command_system.py 的 DEVICE_COMMAND_SPECS 中定义，
启动时自动注册到这里。
"""
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field
import logging

logger = logging.getLogger(__name__)


@dataclass
class CommandSpec:
    """命令规格定义"""
    name: str                                    # 命令名称
    description: str                              # 命令描述
    category: str                                 # 分类: traffic/ops/system/browser
    params: List[Dict[str, Any]] = field(default_factory=list)  # 参数列表
    required_params: List[str] = field(default_factory=list)     # 必填参数
    optional_params: List[str] = field(default_factory=list)    # 可选参数
    response_fields: List[Dict[str, str]] = field(default_factory=list)  # 响应字段
    example_params: Dict[str, Any] = field(default_factory=dict)  # 示例参数
    example_response: Dict[str, Any] = field(default_factory=dict)  # 示例响应
    since_version: str = "1.0.0"                  # 支持的最低版本
    deprecated: bool = False                      # 是否已废弃
    replacement: Optional[str] = None              # 替代命令


class DeviceCommandRegistry:
    """设备命令注册表"""

    def __init__(self):
        self._commands: Dict[str, CommandSpec] = {}
        self._initialized = False

    def _ensure_initialized(self):
        """延迟初始化：确保 command_system 已加载并收集规格"""
        if self._initialized:
            return
        
        self._initialized = True
        
        try:
            # 导入 command_system 会触发 DEVICE_COMMAND_SPECS 注册
            from app.services import command_system
            logger.info("Device command registry initialized from command_system")
        except Exception as e:
            logger.warning(f"Failed to initialize device command registry: {e}")

    def register(self, spec: CommandSpec):
        """注册命令"""
        self._commands[spec.name] = spec
        logger.debug(f"Registered device command: {spec.name}")

    def get_command(self, name: str) -> Optional[CommandSpec]:
        """获取命令规格"""
        self._ensure_initialized()
        return self._commands.get(name)

    def list_commands(
        self, 
        category: Optional[str] = None,
        include_deprecated: bool = False,
        min_version: Optional[str] = None
    ) -> List[CommandSpec]:
        """列出命令"""
        self._ensure_initialized()
        commands = list(self._commands.values())
        
        if category:
            commands = [c for c in commands if c.category == category]
        
        if not include_deprecated:
            commands = [c for c in commands if not c.deprecated]
        
        return sorted(commands, key=lambda c: (c.category, c.name))

    def get_all_categories(self) -> List[str]:
        """获取所有分类"""
        self._ensure_initialized()
        categories = set(c.category for c in self._commands.values())
        return sorted(categories)

    def to_dict(self, include_deprecated: bool = False) -> Dict[str, Any]:
        """转换为字典格式（用于API响应）"""
        self._ensure_initialized()
        commands = []
        for spec in self._commands.values():
            if not include_deprecated and spec.deprecated:
                continue
            
            cmd_dict = {
                "name": spec.name,
                "description": spec.description,
                "category": spec.category,
                "required_params": spec.required_params,
                "optional_params": spec.optional_params,
                "params_detail": spec.params,
                "response_fields": spec.response_fields,
                "example_params": spec.example_params,
                "since_version": spec.since_version,
            }
            if spec.deprecated:
                cmd_dict["deprecated"] = True
                if spec.replacement:
                    cmd_dict["replacement"] = spec.replacement
            commands.append(cmd_dict)
        
        return {
            "commands": commands,
            "categories": self.get_all_categories(),
            "total_count": len(commands),
        }


# 全局单例
device_command_registry = DeviceCommandRegistry()
