"""
命令扩展系统

使用策略模式 + 注册表模式，支持运行时动态注册新命令。
开发者只需实现 ICommandHandler 接口并注册，即可添加新命令。

设计原则:
1. 开闭原则: 新增命令无需修改核心代码
2. 依赖倒置: 依赖抽象接口而非具体实现
3. 单一职责: 每个命令处理器只负责一个命令
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Callable, Type
from enum import Enum
import logging
import json
import asyncio
from datetime import datetime

logger = logging.getLogger(__name__)


# 延迟导入避免循环依赖
def _get_device_command_registry():
    from app.services.device_command_registry import device_command_registry
    return device_command_registry

# 设备命令规格定义（用于自动注册到 device_command_registry）

# 信号动作枚举语义常量 (文档化用)
_SIGNAL_DIR_DESC = "方向枚举 0=东 1=西 2=南 3=北（开发板内部约定，后端只透传）"
_ADJUST_SIGNAL_DESC = (
    "信号动作 0=保持 1=延长绿灯 2=强制红灯 3=强制绿灯 "
    "4=强制黄灯 5=黄闪 6=全红 7=关灯（后端只校验范围 0-7）"
)

DEVICE_COMMAND_SPECS = {
    "adjust_signal": {
        "name": "adjust_signal",
        "description": (
            "调整指定路口某方向的信号配时 (spec v2: 整数枚举协议)"
        ),
        "category": "traffic",
        "params": [
            {"name": "intersection_id", "type": "string", "description": "路口ID"},
            {"name": "road_id", "type": "integer", "description": _SIGNAL_DIR_DESC, "enum": [0, 1, 2, 3], "default": 0},
            {"name": "adjust_signal", "type": "integer", "description": _ADJUST_SIGNAL_DESC,
             "enum": [0, 1, 2, 3, 4, 5, 6, 7], "default": 0},
            {"name": "reason", "type": "string", "description": "调整原因"},
            {"name": "priority", "type": "integer", "description": "优先级 1-10", "min": 1, "max": 10, "default": 5},
            {"name": "valid_seconds", "type": "integer", "description": "有效期(秒)", "min": 10, "max": 3600, "default": 300},
            {"name": "source", "type": "string", "description": "来源"},
        ],
        "required_params": ["intersection_id"],
        "optional_params": ["road_id", "adjust_signal", "reason", "priority", "valid_seconds", "source"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "intersection_id", "type": "string", "description": "回显路口ID"},
            {"name": "road_id", "type": "integer", "description": "回显方向"},
            {"name": "adjust_signal", "type": "integer", "description": "回显动作"},
            {"name": "previous_signal", "type": "integer", "description": "动作前状态"},
            {"name": "applied_at", "type": "string", "description": "执行时间 ISO"},
            {"name": "valid_seconds", "type": "integer", "description": "有效期回显"},
            {"name": "priority", "type": "integer", "description": "优先级回显"},
            {"name": "source", "type": "string", "description": "回显来源"},
            {"name": "reason", "type": "string", "description": "回显调整原因"},
            {"name": "signal_controller", "type": "object", "description": "信号机固件元信息",
             "fields": [
                 {"name": "model", "type": "string", "description": "信号机型号"},
                 {"name": "firmware", "type": "string", "description": "固件版本"},
                 {"name": "port", "type": "string", "description": "通信端口"},
             ]},
        ],
        "example_params": {
            "intersection_id": "INT_001",
            "road_id": 0,
            "adjust_signal": 3,
            "reason": "force_green",
            "priority": 8,
            "valid_seconds": 60,
            "source": "manual"
        },
        "since_version": "2.0.0",
    },
    "restart_process": {
        "name": "restart_process",
        "description": "重启设备主程序/服务进程",
        "category": "ops",
        "params": [
            {"name": "process_name", "type": "string", "description": "进程名称"},
            {"name": "reason", "type": "string", "description": "重启原因"},
        ],
        "required_params": ["process_name"],
        "optional_params": ["reason"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "new_pid", "type": "integer", "description": "新进程PID"},
        ],
        "example_params": {"process_name": "main_service", "reason": "配置更新"},
    },
    "sync_time": {
        "name": "sync_time",
        "description": "同步设备系统时间",
        "category": "ops",
        "params": [
            {"name": "ntp_server", "type": "string", "description": "NTP服务器地址"},
        ],
        "optional_params": ["ntp_server"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "offset_ms", "type": "integer", "description": "时间偏移(毫秒)"},
        ],
        "example_params": {"ntp_server": "time.google.com"},
    },
    "get_status": {
        "name": "get_status",
        "description": "获取设备状态信息",
        "category": "ops",
        "params": [],
        "optional_params": [],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "cpu_usage", "type": "number", "description": "CPU使用率"},
            {"name": "memory_usage", "type": "number", "description": "内存使用率"},
        ],
        "example_params": {},
    },
    "text_to_speech": {
        "name": "text_to_speech",
        "description": "[DEPRECATED 2026-07-22] 语音播报：请改用 send_broadcast 工具 / POST /api/v1/broadcast/send。本命令在新链路已废弃，旧路径只打日志不会真正下发。",
        "category": "traffic",
        "deprecated": True,  # 2026-07-22: 在新链路标记废弃
        "replacement": "send_broadcast",  # 替代：Agent 工具 / POST /api/v1/broadcast/send
        "params": [
            {"name": "intersection_id", "type": "string", "description": "路口ID（用于日志定位，可不执行）"},
            {"name": "text", "type": "string", "description": "播报文本内容，最大 500 字符", "maxLength": 500},
            {"name": "volume", "type": "integer", "description": "音量 0-100", "min": 0, "max": 100, "default": 80},
            {"name": "repeat", "type": "integer", "description": "重复次数 1-10", "min": 1, "max": 10, "default": 1},
        ],
        "required_params": ["text"],
        "optional_params": ["intersection_id", "volume", "repeat"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "intersection_id", "type": "string", "description": "回显路口ID"},
            {"name": "text", "type": "string", "description": "回显播报文本"},
            {"name": "played_at", "type": "string", "description": "播放时间 ISO"},
        ],
        "example_params": {
            "intersection_id": "INT_001",
            "text": "前方红灯，请注意安全",
            "volume": 80,
            "repeat": 1
        },
        "since_version": "2.0.0",
    },
    "start_voice_dialogue": {
        "name": "start_voice_dialogue",
        "description": "启动板端FiboASR语音助手",
        "category": "traffic",
        "params": [
            {"name": "source", "type": "string", "description": "启动来源"},
        ],
        "optional_params": ["source"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "state", "type": "string", "description": "starting/already_running"},
            {"name": "pid", "type": "integer", "description": "语音进程PID"},
            {"name": "started_at", "type": "string", "description": "启动时间 ISO"},
        ],
        "example_params": {"source": "frontend"},
        "since_version": "2.0.0",
    },
    "pause_voice_dialogue": {
        "name": "pause_voice_dialogue",
        "description": "暂停板端FiboASR语音助手并保留模型",
        "category": "traffic",
        "params": [
            {"name": "source", "type": "string", "description": "暂停来源"},
        ],
        "optional_params": ["source"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "state", "type": "string", "description": "paused/already_paused/already_stopped"},
            {"name": "pid", "type": "integer", "description": "语音进程PID"},
            {"name": "paused_at", "type": "string", "description": "暂停时间 ISO"},
        ],
        "example_params": {"source": "frontend"},
        "since_version": "2.0.0",
    },
    "resume_voice_dialogue": {
        "name": "resume_voice_dialogue",
        "description": "继续板端FiboASR语音助手",
        "category": "traffic",
        "params": [
            {"name": "source", "type": "string", "description": "继续来源"},
        ],
        "optional_params": ["source"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "state", "type": "string", "description": "resumed/not_started"},
            {"name": "pid", "type": "integer", "description": "语音进程PID"},
            {"name": "resumed_at", "type": "string", "description": "继续时间 ISO"},
        ],
        "example_params": {"source": "frontend"},
        "since_version": "2.0.0",
    },
    "stop_voice_dialogue": {
        "name": "stop_voice_dialogue",
        "description": "停止板端FiboASR语音助手",
        "category": "traffic",
        "params": [
            {"name": "source", "type": "string", "description": "停止来源"},
        ],
        "optional_params": ["source"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "state", "type": "string", "description": "stopped/already_stopped"},
            {"name": "pid", "type": "integer", "description": "已停止的语音进程PID"},
            {"name": "stopped_at", "type": "string", "description": "停止时间 ISO"},
        ],
        "example_params": {"source": "frontend"},
        "since_version": "2.0.0",
    },
    "start_detection": {
        "name": "start_detection",
        "description": "启动检测流程（车牌识别、流量统计等）",
        "category": "traffic",
        "params": [
            {"name": "intersection_id", "type": "string", "description": "路口ID（可选，不填则启动所有）"},
            {"name": "detection_type", "type": "string", "description": "检测类型: plate/lane/both"},
            {"name": "sensitivity", "type": "integer", "description": "检测灵敏度 1-10"},
            {"name": "source", "type": "string", "description": "启动来源"},
        ],
        "optional_params": ["intersection_id", "detection_type", "sensitivity", "source"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "started_at", "type": "string", "description": "启动时间"},
            {"name": "intersections", "type": "array", "description": "已启动的路口列表"},
        ],
        "example_params": {
            "intersection_id": "INT_001",
            "detection_type": "both",
            "sensitivity": 8,
            "source": "manual"
        },
    },
    "stop_detection": {
        "name": "stop_detection",
        "description": "关闭检测流程",
        "category": "traffic",
        "params": [
            {"name": "intersection_id", "type": "string", "description": "路口ID（可选，不填则关闭所有）"},
            {"name": "detection_type", "type": "string", "description": "检测类型: plate/lane/both"},
            {"name": "reason", "type": "string", "description": "关闭原因"},
        ],
        "optional_params": ["intersection_id", "detection_type", "reason"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "stopped_at", "type": "string", "description": "关闭时间"},
            {"name": "intersections", "type": "array", "description": "已关闭的路口列表"},
        ],
        "example_params": {
            "intersection_id": "INT_001",
            "reason": "maintenance"
        },
    },
    "demo_incident_detection": {
        "name": "demo_incident_detection",
        "description": "事故示例检测（演示用）：通过开发板模拟一次事故识别并上报，服务端预生成示例图",
        "category": "traffic",
        "params": [
            {"name": "intersection_id", "type": "string", "description": "路口ID（不填则使用设备绑定的第一个 active 路口）"},
            {"name": "incident_type", "type": "string", "description": "事故类型: accident/breakdown/hazard/congestion/emergency"},
            {"name": "severity", "type": "string", "description": "严重程度: critical/high/medium/low"},
            {"name": "road_id", "type": "string", "description": "道路ID（可选）"},
            {"name": "description", "type": "string", "description": "事故描述（可选，不填按类型/严重程度自动生成）"},
            {"name": "demo_image_url", "type": "string", "description": "服务端预生成的示例抓拍图 URL（开发板可拉取后转发为 base64 上报）"},
            {"name": "upload_endpoint", "type": "string", "description": "事故上报接口路径，默认 /api/v1/device-data/incident-alert"},
        ],
        "optional_params": ["intersection_id", "road_id", "description", "demo_image_url", "upload_endpoint"],
        "required_params": [],
        "response_fields": [
            {"name": "status", "type": "string", "description": "executed/failed"},
            {"name": "incident_id", "type": "string", "description": "创建的事故记录 ID"},
            {"name": "image_count", "type": "integer", "description": "上报并保存的抓拍图片数量"},
            {"name": "signal_adjusted", "type": "boolean", "description": "是否已联动信号调整"},
            {"name": "uploaded_at", "type": "string", "description": "上报时间"},
        ],
        "example_params": {
            "intersection_id": "INT_001",
            "incident_type": "accident",
            "severity": "high",
            "road_id": "R1",
            "description": "事故示例检测 [accident/high]",
            "demo_image_url": "http://localhost:8000/api/v1/device-data/images/demo_DEV_001_INT_001_accident.svg",
            "upload_endpoint": "/api/v1/device-data/incident-alert"
        },
    },
    # ====== Browser 类命令（代码浏览） ======
    "list_project_tree": {
        "name": "list_project_tree",
        "description": "列出设备上项目目录树结构",
        "category": "browser",
        "params": [
            {"name": "root", "type": "string", "description": "根路径标识，默认 repo"},
            {"name": "max_depth", "type": "integer", "description": "递归最大深度，默认 3"},
            {"name": "include_hidden", "type": "boolean", "description": "是否包含隐藏文件/目录"},
            {"name": "allowed_extensions", "type": "array", "description": "仅返回指定扩展名文件，如 ['.py', '.json']"},
        ],
        "optional_params": ["root", "max_depth", "include_hidden", "allowed_extensions"],
        "response_fields": [
            {"name": "root", "type": "string", "description": "根路径标识"},
            {"name": "project_root", "type": "string", "description": "设备上的实际根路径"},
            {"name": "tree", "type": "array", "description": "目录树节点列表"},
        ],
        "example_params": {
            "root": "repo",
            "max_depth": 3,
            "include_hidden": False,
            "allowed_extensions": [".py", ".json"]
        },
    },
    "read_project_file": {
        "name": "read_project_file",
        "description": "读取设备上项目文件的指定行范围内容",
        "category": "browser",
        "params": [
            {"name": "path", "type": "string", "description": "相对于项目根目录的文件路径（path 或 file_path 二选一）"},
            {"name": "file_path", "type": "string", "description": "相对于项目根目录的文件路径（path 或 file_path 二选一）"},
            {"name": "start_line", "type": "integer", "description": "起始行号（1-based），默认 1"},
            {"name": "limit_lines", "type": "integer", "description": "最多读取行数，默认 200，上限 200"},
            {"name": "encoding", "type": "string", "description": "文件编码，默认 utf-8"},
        ],
        "optional_params": ["path", "file_path", "start_line", "limit_lines", "encoding"],
        "response_fields": [
            {"name": "path", "type": "string", "description": "文件相对路径"},
            {"name": "start_line", "type": "integer", "description": "起始行号"},
            {"name": "end_line", "type": "integer", "description": "结束行号"},
            {"name": "content", "type": "string", "description": "文件内容（截断版）"},
        ],
        "example_params": {
            "path": "src/main.py",
            "start_line": 1,
            "limit_lines": 50,
            "encoding": "utf-8"
        },
    },
    # ====== System 类命令 ======
    "upgrade": {
        "name": "upgrade",
        "description": "设备固件 OTA 升级",
        "category": "system",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "version", "type": "string", "description": "目标固件版本"},
            {"name": "url", "type": "string", "description": "固件包下载地址"},
            {"name": "checksum", "type": "string", "description": "MD5 校验和（可选）"},
            {"name": "auto_reboot", "type": "boolean", "description": "下载完成后自动重启生效，默认 true"},
        ],
        "required_params": ["task_id", "version", "url"],
        "optional_params": ["checksum", "auto_reboot"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "执行结果描述"},
        ],
        "example_params": {
            "task_id": "UPG_001",
            "version": "v2.1.0",
            "url": "http://cdn.example.com/firmware/v2.1.0.bin",
            "auto_reboot": True
        },
    },
    "config_update": {
        "name": "config_update",
        "description": "更新设备配置文件",
        "category": "system",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "config_key", "type": "string", "description": "配置项键名"},
            {"name": "config_value", "type": "string", "description": "配置项新值"},
            {"name": "reason", "type": "string", "description": "更新原因（可选）"},
        ],
        "required_params": ["task_id", "config_key", "config_value"],
        "optional_params": ["reason"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "执行结果描述"},
        ],
        "example_params": {
            "task_id": "CFG_001",
            "config_key": "detection.sensitivity",
            "config_value": "8",
            "reason": "提高检测灵敏度"
        },
    },
    "reset": {
        "name": "reset",
        "description": "设备恢复出厂设置（保留网络配置）",
        "category": "system",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "keep_network", "type": "boolean", "description": "是否保留网络配置，默认 true"},
            {"name": "reason", "type": "string", "description": "重置原因"},
        ],
        "required_params": ["task_id"],
        "optional_params": ["keep_network", "reason"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "执行结果描述"},
        ],
        "example_params": {
            "task_id": "RST_001",
            "keep_network": True,
            "reason": "清除错误配置"
        },
    },
    # ====== Ops 类补充命令 ======
    "reboot": {
        "name": "reboot",
        "description": "设备系统重启（区别于 restart_process）",
        "category": "ops",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型，固定为 reboot"},
            {"name": "delay_seconds", "type": "integer", "description": "延迟重启秒数，默认 5"},
        ],
        "required_params": ["task_id"],
        "optional_params": ["operation", "delay_seconds"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "执行结果描述"},
        ],
        "example_params": {
            "task_id": "RB_001",
            "operation": "reboot",
            "delay_seconds": 5
        },
    },
    "restart": {
        "name": "restart",
        "description": "设备进程/服务重启（ops 层统一入口）",
        "category": "ops",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型，固定为 restart"},
            {"name": "service_name", "type": "string", "description": "服务名称（可选，不填则重启主进程）"},
        ],
        "required_params": ["task_id"],
        "optional_params": ["operation", "service_name"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "执行结果描述"},
            {"name": "action", "type": "string", "description": "动作标识"},
        ],
        "example_params": {
            "task_id": "RST_001",
            "operation": "restart",
            "service_name": "main"
        },
    },
    "view_log": {
        "name": "view_log",
        "description": "查看设备系统日志",
        "category": "ops",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型，固定为 view_log"},
            {"name": "lines", "type": "integer", "description": "日志行数，默认 50"},
            {"name": "level", "type": "string", "description": "日志级别过滤: DEBUG/INFO/WARN/ERROR"},
        ],
        "required_params": ["task_id"],
        "optional_params": ["operation", "lines", "level"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "日志内容"},
            {"name": "log_count", "type": "integer", "description": "日志条目数"},
        ],
        "example_params": {
            "task_id": "LOG_001",
            "operation": "view_log",
            "lines": 20,
            "level": "INFO"
        },
    },
    "check_process": {
        "name": "check_process",
        "description": "查看设备运行中的进程列表及状态",
        "category": "ops",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型，固定为 check_process"},
        ],
        "required_params": ["task_id"],
        "optional_params": ["operation"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "进程状态摘要"},
            {"name": "processes", "type": "array", "description": "进程详情列表"},
        ],
        "example_params": {
            "task_id": "PROC_001",
            "operation": "check_process"
        },
    },
    "check_network": {
        "name": "check_network",
        "description": "检测设备网络连通性",
        "category": "ops",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型，固定为 check_network"},
            {"name": "target", "type": "string", "description": "目标地址（可选，默认 8.8.8.8）"},
        ],
        "required_params": ["task_id"],
        "optional_params": ["operation", "target"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "网络检测结果摘要"},
            {"name": "interfaces", "type": "array", "description": "网络接口列表"},
        ],
        "example_params": {
            "task_id": "NET_001",
            "operation": "check_network",
            "target": "8.8.8.8"
        },
    },
    "clear_cache": {
        "name": "clear_cache",
        "description": "清理设备缓存目录",
        "category": "ops",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型，固定为 clear_cache"},
        ],
        "required_params": ["task_id"],
        "optional_params": ["operation"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "清理结果描述"},
            {"name": "cleared_files", "type": "integer", "description": "清理的文件数量"},
        ],
        "example_params": {
            "task_id": "CAC_001",
            "operation": "clear_cache"
        },
    },
    "pull_code": {
        "name": "pull_code",
        "description": "从远程仓库拉取最新代码",
        "category": "ops",
        "params": [
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型，固定为 pull_code"},
            {"name": "branch", "type": "string", "description": "目标分支，默认 main"},
        ],
        "required_params": ["task_id"],
        "optional_params": ["operation", "branch"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "task_id", "type": "string", "description": "任务ID"},
            {"name": "operation", "type": "string", "description": "操作类型"},
            {"name": "output", "type": "string", "description": "拉取结果描述"},
            {"name": "branch", "type": "string", "description": "当前分支"},
            {"name": "commit", "type": "string", "description": "最新 commit hash"},
            {"name": "changes", "type": "object", "description": "变更统计"},
        ],
        "example_params": {
            "task_id": "PULL_001",
            "operation": "pull_code",
            "branch": "main"
        },
    },
    "clear_signal": {
        "name": "clear_signal",
        "description": "清除指定路口/道路的信号调整，恢复正常调度",
        "category": "traffic",
        "params": [
            {"name": "intersection_id", "type": "string", "description": "路口ID"},
            {"name": "road_id", "type": "string", "description": "道路ID（可选，不填则清除该路口所有调整）"},
        ],
        "required_params": ["intersection_id"],
        "optional_params": ["road_id"],
        "response_fields": [
            {"name": "status", "type": "string", "description": "success/failed"},
            {"name": "intersection_id", "type": "string", "description": "路口ID"},
            {"name": "road_id", "type": "string", "description": "道路ID"},
            {"name": "cleared_at", "type": "string", "description": "清除时间"},
            {"name": "message", "type": "string", "description": "操作结果消息"},
        ],
        "example_params": {
            "intersection_id": "INT_001",
            "road_id": "R001"
        },
    },
}


def _register_device_specs():
    """注册所有设备命令规格"""
    try:
        registry = _get_device_command_registry()
        for spec_dict in DEVICE_COMMAND_SPECS.values():
            from app.services.device_command_registry import CommandSpec
            spec = CommandSpec(**spec_dict)
            registry.register(spec)
        logger.info(f"Registered {len(DEVICE_COMMAND_SPECS)} device command specs")
    except Exception as e:
        logger.warning(f"Failed to register device specs: {e}")


# 模块加载时自动注册
_register_device_specs()


# ==================== 基础类型定义 ====================

class CommandPriority(Enum):
    """命令优先级"""
    CRITICAL = 10   # 紧急车辆、重大事故
    HIGH = 8        # 信号调整、拥堵疏导
    NORMAL = 5      # 普通运维命令
    LOW = 3         # 日志查询等低优先级
    BACKGROUND = 1   # 后台任务


class CommandStatus(Enum):
    """命令状态"""
    PENDING = "pending"       # 待执行
    EXECUTING = "executing"   # 执行中
    EXECUTED = "executed"     # 已执行
    FAILED = "failed"        # 执行失败
    EXPIRED = "expired"       # 已过期
    CANCELLED = "cancelled"   # 已取消


@dataclass
class CommandContext:
    """命令执行上下文"""
    command_id: str
    device_id: str
    command: str                          # 命令类型
    params: Dict[str, Any] = field(default_factory=dict)
    priority: CommandPriority = CommandPriority.NORMAL
    status: CommandStatus = CommandStatus.PENDING
    created_at: datetime = field(default_factory=datetime.now)
    executed_at: Optional[datetime] = None
    expired_at: Optional[datetime] = None
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3
    
    # 扩展字段 (用于命令间传递数据)
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class CommandResult:
    """命令执行结果"""
    success: bool
    message: str
    data: Optional[Dict[str, Any]] = None
    error_code: Optional[str] = None


# ==================== 命令处理器接口 ====================

class ICommandHandler(ABC):
    """
    命令处理器接口
    
    所有命令处理器必须实现此接口。
    通过 @CommandRegistry.register 装饰器注册到系统。
    """
    
    @property
    @abstractmethod
    def command_type(self) -> str:
        """命令类型标识，必须唯一"""
        pass
    
    @property
    def description(self) -> str:
        """命令描述，用于文档和调试"""
        return f"Handler for command: {self.command_type}"
    
    @property
    def priority(self) -> CommandPriority:
        """默认优先级"""
        return CommandPriority.NORMAL
    
    @property
    def default_timeout(self) -> int:
        """默认超时时间(秒)"""
        return 30
    
    @property
    def retry_on_failure(self) -> bool:
        """失败时是否自动重试"""
        return False
    
    @abstractmethod
    async def execute(self, context: CommandContext) -> CommandResult:
        """
        执行命令
        
        Args:
            context: 命令执行上下文，包含设备ID、参数等信息
            
        Returns:
            CommandResult: 执行结果
        """
        pass
    
    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        """
        验证参数
        
        Args:
            params: 命令参数
            
        Returns:
            None 表示验证通过，str 表示错误信息
        """
        return None
    
    def on_before_execute(self, context: CommandContext) -> None:
        """执行前钩子"""
        pass
    
    def on_after_execute(self, context: CommandContext, result: CommandResult) -> None:
        """执行后钩子"""
        pass


class BaseCommandHandler(ICommandHandler):
    """命令处理器基类，提供通用功能"""
    
    async def execute(self, context: CommandContext) -> CommandResult:
        """默认实现，子类需覆盖"""
        raise NotImplementedError(f"{self.__class__.__name__} must implement execute()")


# ==================== 命令注册表 ====================

class CommandRegistry:
    """
    命令注册表 (Singleton)
    
    管理所有已注册的命令处理器。
    开发者通过 @CommandRegistry.register 装饰器注册新命令。
    """
    
    _instance: Optional['CommandRegistry'] = None
    _lock = asyncio.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._handlers: Dict[str, ICommandHandler] = {}
        self._device_handlers: Dict[str, Dict[str, ICommandHandler]] = {}  # 设备级别处理器
        self._middleware: List[Callable] = []
        self._initialized = True
        logger.info("CommandRegistry initialized")
    
    @classmethod
    def get_instance(cls) -> 'CommandRegistry':
        """获取单例实例"""
        return cls()
    
    def register(self, handler: ICommandHandler, device_id: Optional[str] = None) -> None:
        """
        注册命令处理器
        
        Args:
            handler: 命令处理器实例
            device_id: 可选，设备级别处理器
        """
        cmd_type = handler.command_type
        
        if device_id:
            # 设备级别处理器
            if device_id not in self._device_handlers:
                self._device_handlers[device_id] = {}
            self._device_handlers[device_id][cmd_type] = handler
            logger.info(f"Registered device-level handler: {cmd_type} for device {device_id}")
        else:
            # 全局处理器
            if cmd_type in self._handlers:
                logger.warning(f"Overriding existing handler for command: {cmd_type}")
            self._handlers[cmd_type] = handler
            logger.info(f"Registered global handler: {cmd_type}")
    
    def unregister(self, command_type: str, device_id: Optional[str] = None) -> bool:
        """注销命令处理器"""
        if device_id:
            if device_id in self._device_handlers:
                if command_type in self._device_handlers[device_id]:
                    del self._device_handlers[device_id][command_type]
                    logger.info(f"Unregistered device-level handler: {command_type}")
                    return True
        else:
            if command_type in self._handlers:
                del self._handlers[command_type]
                logger.info(f"Unregistered handler: {command_type}")
                return True
        return False
    
    def get_handler(self, command_type: str, device_id: Optional[str] = None) -> Optional[ICommandHandler]:
        """获取命令处理器（优先设备级别，后全局）"""
        # 优先查找设备级别处理器
        if device_id and device_id in self._device_handlers:
            if command_type in self._device_handlers[device_id]:
                return self._device_handlers[device_id][command_type]
        
        # 回退到全局处理器
        return self._handlers.get(command_type)
    
    def list_commands(self, device_id: Optional[str] = None) -> List[Dict[str, Any]]:
        """列出所有可用命令"""
        commands = []

        # 全局命令
        for cmd_type, handler in self._handlers.items():
            commands.append({
                "command": cmd_type,
                "description": handler.description,
                "priority": handler.priority.value,
                "timeout": handler.default_timeout,
                "scope": "global",
                # 2026-07-22: 暴露 deprecated 标记，便于前端识别
                "deprecated": getattr(handler, "deprecated", False),
            })
        
        # 设备级别命令
        if device_id and device_id in self._device_handlers:
            for cmd_type, handler in self._device_handlers[device_id].items():
                commands.append({
                    "command": cmd_type,
                    "description": handler.description,
                    "priority": handler.priority.value,
                    "timeout": handler.default_timeout,
                    "scope": "device",
                    "deprecated": getattr(handler, "deprecated", False),
                })
        
        return commands
    
    def add_middleware(self, middleware: Callable[[CommandContext], Optional[CommandResult]]) -> None:
        """
        添加中间件
        
        中间件在命令执行前被调用，返回 None 表示继续执行，
        返回 CommandResult 表示短路返回。
        """
        self._middleware.append(middleware)
    
    async def execute_with_middleware(self, context: CommandContext) -> Optional[CommandResult]:
        """通过中间件链执行"""
        for middleware in self._middleware:
            result = middleware(context)
            if result is not None:
                return result
        return None


# ==================== 装饰器 ====================

def register_command(
    command_type: str,
    priority: CommandPriority = CommandPriority.NORMAL,
    timeout: int = 30
):
    """
    命令处理器装饰器
    
    使用方式:
        @register_command("restart_process", priority=CommandPriority.HIGH)
        class RestartHandler(BaseCommandHandler):
            command_type = "restart_process"
            ...
    
    Args:
        command_type: 命令类型标识
        priority: 默认优先级
        timeout: 默认超时时间
    """
    def decorator(cls: Type[ICommandHandler]):
        # 创建实例
        instance = cls()
        
        # 如果没有设置 command_type，使用装饰器指定的
        if not hasattr(instance, 'command_type') or not instance.command_type:
            instance.command_type = command_type
        
        # 注册到全局
        CommandRegistry.get_instance().register(instance)
        
        # 如果处理器声明了设备规格，注册到设备命令注册表
        device_spec = getattr(instance, '_device_command_spec', None)
        if device_spec:
            try:
                registry = _get_device_command_registry()
                registry.register(device_spec)
                logger.info(f"Registered device spec for command: {command_type}")
            except Exception as e:
                logger.warning(f"Failed to register device spec: {e}")
        
        return cls
    return decorator


# ==================== 命令执行器 ====================

class CommandExecutor:
    """
    命令执行器
    
    负责从数据库读取命令、调用处理器执行、记录结果。
    """
    
    def __init__(self):
        self.registry = CommandRegistry.get_instance()
        self._running_tasks: Dict[str, asyncio.Task] = {}
    
    async def execute_command(
        self,
        context: CommandContext,
        db_session = None
    ) -> CommandResult:
        """
        执行单个命令
        
        Args:
            context: 命令上下文
            db_session: 可选的数据库会话
            
        Returns:
            CommandResult: 执行结果
        """
        handler = self.registry.get_handler(context.command, context.device_id)
        
        if not handler:
            logger.warning(f"No handler found for command: {context.command}")
            return CommandResult(
                success=False,
                message=f"Unknown command: {context.command}",
                error_code="UNKNOWN_COMMAND"
            )
        
        # 参数验证
        error = handler.validate_params(context.params)
        if error:
            return CommandResult(
                success=False,
                message=f"Invalid params: {error}",
                error_code="INVALID_PARAMS"
            )
        
        # 执行前钩子
        handler.on_before_execute(context)
        
        try:
            # 执行命令
            logger.info(f"Executing command: {context.command} for device {context.device_id}")
            result = await asyncio.wait_for(
                handler.execute(context),
                timeout=handler.default_timeout
            )
            
            # 更新上下文
            context.status = CommandStatus.EXECUTED if result.success else CommandStatus.FAILED
            context.result = result.data
            if not result.success:
                context.error_message = result.message
            
            # 执行后钩子
            handler.on_after_execute(context, result)
            
            # 更新数据库
            if db_session:
                await self._update_command_status(db_session, context)
            
            return result
            
        except asyncio.TimeoutError:
            logger.error(f"Command timeout: {context.command}")
            context.status = CommandStatus.FAILED
            context.error_message = "Command execution timeout"
            return CommandResult(
                success=False,
                message="Command execution timeout",
                error_code="TIMEOUT"
            )
        except Exception as e:
            logger.error(f"Command execution error: {e}", exc_info=True)
            context.status = CommandStatus.FAILED
            context.error_message = str(e)
            return CommandResult(
                success=False,
                message=f"Execution error: {str(e)}",
                error_code="EXECUTION_ERROR"
            )
    
    async def _update_command_status(self, db_session, context: CommandContext) -> None:
        """更新命令状态到数据库"""
        # 具体实现取决于 ORM，这里是接口定义
        pass


# ==================== 命令队列管理器 ====================

class CommandQueueManager:
    """
    命令队列管理器
    
    负责管理设备的命令队列，支持优先级排序和顺序执行。
    每个设备有独立的命令队列。
    """
    
    def __init__(self):
        self._device_queues: Dict[str, asyncio.PriorityQueue] = {}
        self._device_executors: Dict[str, asyncio.Task] = {}
        self._device_locks: Dict[str, asyncio.Lock] = {}
        self._running = False
        self._executor = CommandExecutor()
        logger.info("CommandQueueManager initialized")
    
    async def start(self) -> None:
        """启动队列管理器"""
        if self._running:
            return
        self._running = True
        logger.info("CommandQueueManager started")
    
    async def stop(self) -> None:
        """停止队列管理器"""
        self._running = False
        # 取消所有执行任务
        for task in self._device_executors.values():
            task.cancel()
        self._device_executors.clear()
        logger.info("CommandQueueManager stopped")
    
    def _get_or_create_queue(self, device_id: str) -> asyncio.PriorityQueue:
        """获取或创建设备命令队列"""
        if device_id not in self._device_queues:
            # maxsize=0 表示无限制
            self._device_queues[device_id] = asyncio.PriorityQueue(maxsize=0)
            self._device_locks[device_id] = asyncio.Lock()
        return self._device_queues[device_id]
    
    def _get_or_create_lock(self, device_id: str) -> asyncio.Lock:
        """获取或创建设备锁"""
        if device_id not in self._device_locks:
            self._device_locks[device_id] = asyncio.Lock()
        return self._device_locks[device_id]
    
    async def enqueue(self, context: CommandContext) -> None:
        """
        将命令加入设备队列
        
        命令按优先级排序（优先级越高，排序越靠前）。
        同优先级的命令按创建时间顺序执行。
        
        Args:
            context: 命令上下文
        """
        queue = self._get_or_create_queue(context.device_id)
        
        # 使用序列号确保可比较性
        if not hasattr(self, '_sequence'):
            self._sequence = {}
        if context.device_id not in self._sequence:
            self._sequence[context.device_id] = 0
        
        # 优先级队列：(priority, sequence, device_id)
        # priority 取负数实现降序（高优先级先执行）
        priority = -context.priority.value
        sequence = self._sequence[context.device_id]
        self._sequence[context.device_id] += 1
        
        # 存储上下文以便 worker 获取
        if not hasattr(self, '_contexts'):
            self._contexts = {}
        self._contexts[(context.device_id, sequence)] = context
        
        await queue.put((priority, sequence, context.device_id))
        
        logger.info(f"Command enqueued: {context.command_id} -> {context.device_id}/{context.command}, "
                   f"priority={context.priority.value}")
        
        # 启动该设备的执行器（如果尚未运行）
        if context.device_id not in self._device_executors or \
           self._device_executors[context.device_id].done():
            self._device_executors[context.device_id] = asyncio.create_task(
                self._device_worker(context.device_id)
            )
    
    async def _device_worker(self, device_id: str) -> None:
        """
        设备命令执行器
        
        持续从队列中取出命令并执行。
        """
        queue = self._get_or_create_queue(device_id)
        lock = self._get_or_create_lock(device_id)
        
        logger.info(f"Device worker started: {device_id}")
        
        while self._running:
            try:
                # 从队列取出命令
                priority, sequence, dev_id = await asyncio.wait_for(
                    queue.get(),
                    timeout=5.0
                )
                
                # 获取存储的上下文
                context = self._contexts.pop((device_id, sequence))
                
                async with lock:
                    # 更新状态
                    context.status = CommandStatus.EXECUTING
                    logger.info(f"Executing command: {context.command} ({context.command_id})")
                    
                    # 执行命令
                    result = await self._executor.execute_command(context)
                    
                    # 标记任务完成
                    queue.task_done()
                    
                    logger.info(f"Command executed: {context.command_id}, success={result.success}")
                    
            except asyncio.TimeoutError:
                # 队列为空，继续等待
                continue
            except asyncio.CancelledError:
                logger.info(f"Device worker cancelled: {device_id}")
                break
            except Exception as e:
                logger.error(f"Device worker error for {device_id}: {e}", exc_info=True)
        
        logger.info(f"Device worker stopped: {device_id}")
    
    async def get_queue_status(self, device_id: str) -> Dict[str, Any]:
        """获取设备命令队列状态"""
        if device_id not in self._device_queues:
            return {
                "device_id": device_id,
                "queue_size": 0,
                "is_executing": False,
                "commands": []
            }
        
        queue = self._device_queues[device_id]
        
        # 估算队列中的命令
        commands = []
        # 注意：PriorityQueue.qsize() 是近似值
        size = queue.qsize()
        
        return {
            "device_id": device_id,
            "queue_size": size,
            "is_executing": device_id in self._device_executors and \
                           not self._device_executors[device_id].done(),
            "commands": commands  # 实际应该通过其他方式获取
        }
    
    async def clear_queue(self, device_id: str) -> int:
        """
        清空设备命令队列
        
        Returns:
            int: 被清除的命令数量
        """
        if device_id not in self._device_queues:
            return 0
        
        queue = self._device_queues[device_id]
        cleared = queue.qsize()
        
        # 简单方法：创建一个新队列替换
        self._device_queues[device_id] = asyncio.PriorityQueue(maxsize=0)
        
        logger.info(f"Cleared {cleared} commands from queue: {device_id}")
        return cleared


# 全局命令队列管理器
command_queue_manager = CommandQueueManager()


# ==================== 预置命令处理器 ====================

@register_command("restart_process", priority=CommandPriority.HIGH, timeout=60)
class RestartProcessHandler(BaseCommandHandler):
    """重启进程命令处理器"""
    
    command_type = "restart_process"
    
    @property
    def description(self) -> str:
        return "Restart specified process on the device"
    
    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "process_name" not in params:
            return "Missing required param: process_name"
        return None
    
    async def execute(self, context: CommandContext) -> CommandResult:
        process_name = context.params["process_name"]
        logger.info(f"Restarting process: {process_name}")
        
        # 模拟执行
        await asyncio.sleep(1)
        
        return CommandResult(
            success=True,
            message=f"Process {process_name} restarted",
            data={"new_pid": 12345}
        )


@register_command("adjust_signal", priority=CommandPriority.HIGH, timeout=30)
class AdjustSignalHandler(BaseCommandHandler):
    """信号调整命令处理器"""
    
    command_type = "adjust_signal"
    
    @property
    def description(self) -> str:
        return "Adjust traffic signal plan"
    
    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "plan" not in params:
            return "Missing required param: plan"
        valid_plans = ["adaptive", "plan1", "plan2", "plan3", "flash", "allred", "off"]
        if params["plan"] not in valid_plans:
            return f"Invalid plan: {params['plan']}. Valid: {valid_plans}"
        return None
    
    async def execute(self, context: CommandContext) -> CommandResult:
        plan = context.params["plan"]
        mode = context.params.get("mode", "adaptive")
        emergency = context.params.get("emergency_override", False)
        
        logger.info(f"Adjusting signal to plan: {plan}, mode: {mode}, emergency: {emergency}")
        
        # 模拟执行
        await asyncio.sleep(0.5)
        
        return CommandResult(
            success=True,
            message=f"Signal adjusted to {plan}",
            data={"plan": plan, "applied": True}
        )


@register_command("sync_time", priority=CommandPriority.LOW, timeout=30)
class SyncTimeHandler(BaseCommandHandler):
    """同步时间命令处理器"""
    
    command_type = "sync_time"
    
    @property
    def description(self) -> str:
        return "Synchronize device time with server"
    
    async def execute(self, context: CommandContext) -> CommandResult:
        server_time = datetime.now().isoformat()
        logger.info(f"Syncing time, server time: {server_time}")
        
        return CommandResult(
            success=True,
            message="Time synchronized",
            data={"server_time": server_time, "device_time_synced": True}
        )


@register_command("get_status", priority=CommandPriority.LOW, timeout=30)
class GetStatusHandler(BaseCommandHandler):
    """获取状态命令处理器"""

    command_type = "get_status"

    @property
    def description(self) -> str:
        return "Get device status information"

    async def execute(self, context: CommandContext) -> CommandResult:
        return CommandResult(
            success=True,
            message="Status retrieved",
            data={
                "cpu_usage": 35.2,
                "memory_usage": 62.5,
                "uptime": 86400,
                "timestamp": datetime.now().isoformat()
            }
        )


@register_command("text_to_speech", priority=CommandPriority.HIGH, timeout=30)
class TextToSpeechHandler(BaseCommandHandler):
    """语音播报命令处理器（**DEPRECATED 2026-07-22**）

    **DEPRECATED**: 本 handler 只打服务端日志，不会真正下发到设备。

    原因：此 handler 属于老命令系统 (`/api/v1/commands/send` → 内存 command_store →
    `/{command_id}/execute`)，命令存在内存里，开发板 HTTP poll 链路 (`/devices/self/commands`)
    拿不到。

    **正确的播报路径**：
    - Agent 工具: `send_broadcast` → `device_command_service` → `device_commands` 表
    - 前端 REST: `POST /api/v1/broadcast/send`
    - 都会真正下发到设备，由开发板本地执行 TTS。

    保留本 handler 是为了不让 `/api/v1/commands/send?command=text_to_speech` 报
    `Unknown command`。如果调用方仍走老路径，会返回 success=True 但实际上设备不会播放。
    后续考虑彻底删除。
    """

    # 2026-07-22: 标 deprecated, 让 list_commands 接口能识别
    deprecated = True
    command_type = "text_to_speech"

    @property
    def description(self) -> str:
        return "语音播报：设备将文本通过扬声器播放"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if not params.get("text"):
            return "Missing required param: text"
        if len(params["text"]) > 500:
            return "text exceeds max length 500"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        text = context.params["text"]
        volume = context.params.get("volume", 80)
        repeat = context.params.get("repeat", 1)
        intersection_id = context.params.get("intersection_id")

        logger.info(
            f"[TTS] intersection={intersection_id}, volume={volume}, "
            f"repeat={repeat}, text={text[:50]!r}..."
        )

        return CommandResult(
            success=True,
            message="TTS command queued",
            data={
                "status": "success",
                "intersection_id": intersection_id,
                "text": text,
                "played_at": datetime.now().isoformat(),
            }
        )


@register_command("start_detection", priority=CommandPriority.HIGH, timeout=30)
class StartDetectionHandler(BaseCommandHandler):
    """启动检测流程命令处理器"""

    command_type = "start_detection"

    @property
    def description(self) -> str:
        return "Start detection process (plate recognition, traffic statistics)"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        valid_types = ["plate", "lane", "both"]
        detection_type = params.get("detection_type")
        if detection_type and detection_type not in valid_types:
            return f"Invalid detection_type: {detection_type}. Valid: {valid_types}"
        sensitivity = params.get("sensitivity")
        if sensitivity and (not isinstance(sensitivity, int) or sensitivity < 1 or sensitivity > 10):
            return "sensitivity must be an integer between 1 and 10"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        intersection_id = context.params.get("intersection_id")
        detection_type = context.params.get("detection_type", "both")
        sensitivity = context.params.get("sensitivity", 5)
        source = context.params.get("source", "command")

        logger.info(f"Starting detection: intersection={intersection_id}, type={detection_type}, sensitivity={sensitivity}")

        await asyncio.sleep(0.5)

        intersections = [intersection_id] if intersection_id else ["INT_001", "INT_002", "INT_003"]

        return CommandResult(
            success=True,
            message="Detection started",
            data={
                "started_at": datetime.now().isoformat(),
                "intersections": intersections,
                "detection_type": detection_type,
                "sensitivity": sensitivity,
                "source": source
            }
        )


@register_command("stop_detection", priority=CommandPriority.NORMAL, timeout=30)
class StopDetectionHandler(BaseCommandHandler):
    """关闭检测流程命令处理器"""

    command_type = "stop_detection"

    @property
    def description(self) -> str:
        return "Stop detection process"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        valid_types = ["plate", "lane", "both"]
        detection_type = params.get("detection_type")
        if detection_type and detection_type not in valid_types:
            return f"Invalid detection_type: {detection_type}. Valid: {valid_types}"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        intersection_id = context.params.get("intersection_id")
        detection_type = context.params.get("detection_type", "both")
        reason = context.params.get("reason", "command")

        logger.info(f"Stopping detection: intersection={intersection_id}, type={detection_type}, reason={reason}")

        await asyncio.sleep(0.3)

        intersections = [intersection_id] if intersection_id else ["INT_001", "INT_002", "INT_003"]

        return CommandResult(
            success=True,
            message="Detection stopped",
            data={
                "stopped_at": datetime.now().isoformat(),
                "intersections": intersections,
                "detection_type": detection_type,
                "reason": reason
            }
        )


@register_command("clear_signal", priority=CommandPriority.HIGH, timeout=30)
class ClearSignalHandler(BaseCommandHandler):
    """清除信号调整命令处理器"""

    command_type = "clear_signal"

    @property
    def description(self) -> str:
        return "Clear traffic signal adjustment and restore normal scheduling"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "intersection_id" not in params:
            return "Missing required param: intersection_id"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        intersection_id = context.params["intersection_id"]
        road_id = context.params.get("road_id")

        logger.info(f"Clearing signal adjustment: intersection={intersection_id}, road={road_id}")

        await asyncio.sleep(0.2)

        return CommandResult(
            success=True,
            message=f"路口 {intersection_id} 信号调整已清除",
            data={
                "intersection_id": intersection_id,
                "road_id": road_id,
                "cleared_at": datetime.now().isoformat(),
                "message": f"路口 {intersection_id} 道路 {road_id or '全部'} 信号调整已清除，恢复正常调度"
            }
        )


# ==================== Browser 类命令处理器 ====================

@register_command("list_project_tree", priority=CommandPriority.LOW, timeout=30)
class ListProjectTreeHandler(BaseCommandHandler):
    """列出项目目录树命令处理器"""

    command_type = "list_project_tree"

    @property
    def description(self) -> str:
        return "List project directory tree on device"

    async def execute(self, context: CommandContext) -> CommandResult:
        root = context.params.get("root", "repo")
        max_depth = int(context.params.get("max_depth", 3))
        include_hidden = bool(context.params.get("include_hidden", False))
        allowed_exts = context.params.get("allowed_extensions")

        logger.info(f"Listing project tree: root={root}, max_depth={max_depth}")

        # 模拟返回目录树（实际固件会真实读取文件系统）
        mock_tree = [
            {"name": "src", "path": "src", "type": "directory", "children": [
                {"name": "main.py", "path": "src/main.py", "type": "file"},
                {"name": "services", "path": "src/services", "type": "directory", "children": [
                    {"name": "device.py", "path": "src/services/device.py", "type": "file"}
                ]}
            ]},
            {"name": "config", "path": "config", "type": "directory", "children": [
                {"name": "app.json", "path": "config/app.json", "type": "file"}
            ]},
            {"name": "README.md", "path": "README.md", "type": "file"},
        ]

        return CommandResult(
            success=True,
            message="Project tree listed",
            data={
                "root": root,
                "project_root": "/workspace/project",
                "tree": mock_tree
            }
        )


@register_command("read_project_file", priority=CommandPriority.LOW, timeout=30)
class ReadProjectFileHandler(BaseCommandHandler):
    """读取项目文件命令处理器"""

    command_type = "read_project_file"

    @property
    def description(self) -> str:
        return "Read file content from device project directory"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if not params.get("path") and not params.get("file_path"):
            return "Missing required param: path or file_path"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        path = context.params.get("path") or context.params.get("file_path")
        start_line = max(1, int(context.params.get("start_line", 1)))
        limit_lines = max(1, min(200, int(context.params.get("limit_lines", 200))))

        logger.info(f"Reading file: {path}, lines {start_line}-{start_line + limit_lines - 1}")

        # 模拟返回文件内容（实际固件会真实读取）
        mock_content = f"# Mock file content for {path}\n# Line 2\n# Line 3\n# ... (total ~{limit_lines} lines)"

        return CommandResult(
            success=True,
            message="File content retrieved",
            data={
                "path": path,
                "start_line": start_line,
                "end_line": start_line + min(limit_lines, 4) - 1,
                "content": mock_content
            }
        )


# ==================== System 类命令处理器 ====================

@register_command("upgrade", priority=CommandPriority.HIGH, timeout=300)
class UpgradeHandler(BaseCommandHandler):
    """固件 OTA 升级命令处理器"""

    command_type = "upgrade"

    @property
    def description(self) -> str:
        return "Device firmware OTA upgrade"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "task_id" not in params:
            return "Missing required param: task_id"
        if "version" not in params:
            return "Missing required param: version"
        if "url" not in params:
            return "Missing required param: url"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]
        version = context.params["version"]
        url = context.params["url"]
        auto_reboot = context.params.get("auto_reboot", True)

        logger.info(f"OTA upgrade: task={task_id}, version={version}, url={url}, auto_reboot={auto_reboot}")

        await asyncio.sleep(0.5)

        return CommandResult(
            success=True,
            message=f"Firmware download started: {version}",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "upgrade",
                "output": f"固件 {version} 下载中，{'下载完成后将自动重启' if auto_reboot else '需手动重启生效'}",
            }
        )


@register_command("config_update", priority=CommandPriority.NORMAL, timeout=30)
class ConfigUpdateHandler(BaseCommandHandler):
    """配置更新命令处理器"""

    command_type = "config_update"

    @property
    def description(self) -> str:
        return "Update device configuration"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        required = ["task_id", "config_key", "config_value"]
        missing = [k for k in required if k not in params]
        if missing:
            return f"Missing required params: {missing}"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]
        config_key = context.params["config_key"]
        config_value = context.params["config_value"]
        reason = context.params.get("reason", "")

        logger.info(f"Config update: {config_key} = {config_value} (reason: {reason})")

        await asyncio.sleep(0.3)

        return CommandResult(
            success=True,
            message="Configuration updated",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "config_update",
                "output": f"配置项 {config_key} 已更新为 {config_value}"
            }
        )


@register_command("reset", priority=CommandPriority.CRITICAL, timeout=60)
class ResetHandler(BaseCommandHandler):
    """恢复出厂设置命令处理器"""

    command_type = "reset"

    @property
    def description(self) -> str:
        return "Factory reset (optionally keep network config)"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "task_id" not in params:
            return "Missing required param: task_id"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]
        keep_network = context.params.get("keep_network", True)
        reason = context.params.get("reason", "")

        logger.warning(f"Factory reset requested: task={task_id}, keep_network={keep_network}")

        await asyncio.sleep(0.5)

        return CommandResult(
            success=True,
            message="Factory reset initiated",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "reset",
                "output": f"设备将于 10 秒后恢复出厂设置（{'保留' if keep_network else '清除'}网络配置）"
            }
        )


# ==================== Ops 类补充命令处理器 ====================

@register_command("reboot", priority=CommandPriority.HIGH, timeout=60)
class RebootHandler(BaseCommandHandler):
    """系统重启命令处理器"""

    command_type = "reboot"

    @property
    def description(self) -> str:
        return "Device system reboot (full restart)"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "task_id" not in params:
            return "Missing required param: task_id"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]
        delay = context.params.get("delay_seconds", 5)

        logger.info(f"System reboot: task={task_id}, delay={delay}s")

        await asyncio.sleep(0.3)

        return CommandResult(
            success=True,
            message="Reboot scheduled",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "reboot",
                "output": f"设备将在 {delay} 秒后重启"
            }
        )


@register_command("restart", priority=CommandPriority.HIGH, timeout=60)
class RestartHandler(BaseCommandHandler):
    """进程/服务重启命令处理器"""

    command_type = "restart"

    @property
    def description(self) -> str:
        return "Restart device process/service"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "task_id" not in params:
            return "Missing required param: task_id"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]
        service_name = context.params.get("service_name", "main")

        logger.info(f"Restart process: task={task_id}, service={service_name}")

        await asyncio.sleep(0.5)

        return CommandResult(
            success=True,
            message=f"Process {service_name} restarted",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "restart",
                "action": "restart_process",
                "output": f"进程 {service_name} 已重启，PID: 1234"
            }
        )


@register_command("view_log", priority=CommandPriority.LOW, timeout=30)
class ViewLogHandler(BaseCommandHandler):
    """查看日志命令处理器"""

    command_type = "view_log"

    @property
    def description(self) -> str:
        return "View device system logs"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "task_id" not in params:
            return "Missing required param: task_id"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]
        lines = context.params.get("lines", 50)
        level = context.params.get("level", "INFO")

        logger.info(f"View log: task={task_id}, lines={lines}, level={level}")

        await asyncio.sleep(0.2)

        return CommandResult(
            success=True,
            message="Logs retrieved",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "view_log",
                "output": f"[INFO] 系统运行正常\n[WARN] CPU 使用率 45%\n[INFO] 内存使用率 38%\n[INFO] 心跳 #9999 已发送",
                "log_count": 4
            }
        )


@register_command("check_process", priority=CommandPriority.LOW, timeout=30)
class CheckProcessHandler(BaseCommandHandler):
    """查看进程命令处理器"""

    command_type = "check_process"

    @property
    def description(self) -> str:
        return "Check running processes on device"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "task_id" not in params:
            return "Missing required param: task_id"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]

        logger.info(f"Check process: task={task_id}")

        await asyncio.sleep(0.2)

        return CommandResult(
            success=True,
            message="Process list retrieved",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "check_process",
                "output": "进程状态: main(running), mqtt_client(running), signal_control(running)",
                "processes": [
                    {"name": "main", "pid": 1234, "status": "running", "cpu": 2.1, "mem": 15},
                    {"name": "mqtt_client", "pid": 1235, "status": "running", "cpu": 0.5, "mem": 8},
                    {"name": "signal_control", "pid": 1236, "status": "running", "cpu": 1.2, "mem": 12},
                ]
            }
        )


@register_command("check_network", priority=CommandPriority.LOW, timeout=30)
class CheckNetworkHandler(BaseCommandHandler):
    """网络检测命令处理器"""

    command_type = "check_network"

    @property
    def description(self) -> str:
        return "Check device network connectivity"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "task_id" not in params:
            return "Missing required param: task_id"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]
        target = context.params.get("target", "8.8.8.8")

        logger.info(f"Check network: task={task_id}, target={target}")

        await asyncio.sleep(0.3)

        return CommandResult(
            success=True,
            message="Network check completed",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "check_network",
                "output": f"ping {target} (3/3 OK, rtt: 45ms)",
                "interfaces": [
                    {"name": "eth0", "status": "up", "ip": "192.168.1.100", "loss": "0%"},
                    {"name": "wlan0", "status": "down", "ip": None, "loss": None},
                ]
            }
        )


@register_command("clear_cache", priority=CommandPriority.LOW, timeout=30)
class ClearCacheHandler(BaseCommandHandler):
    """清理缓存命令处理器"""

    command_type = "clear_cache"

    @property
    def description(self) -> str:
        return "Clear device cache directory"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "task_id" not in params:
            return "Missing required param: task_id"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]

        logger.info(f"Clear cache: task={task_id}")

        await asyncio.sleep(0.3)

        return CommandResult(
            success=True,
            message="Cache cleared",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "clear_cache",
                "output": "缓存清理完成，释放空间: 12.3 MB",
                "cleared_files": 47
            }
        )


@register_command("pull_code", priority=CommandPriority.NORMAL, timeout=60)
class PullCodeHandler(BaseCommandHandler):
    """拉取代码命令处理器"""

    command_type = "pull_code"

    @property
    def description(self) -> str:
        return "Pull latest code from remote repository"

    def validate_params(self, params: Dict[str, Any]) -> Optional[str]:
        if "task_id" not in params:
            return "Missing required param: task_id"
        return None

    async def execute(self, context: CommandContext) -> CommandResult:
        task_id = context.params["task_id"]
        branch = context.params.get("branch", "main")

        logger.info(f"Pull code: task={task_id}, branch={branch}")

        await asyncio.sleep(0.5)

        return CommandResult(
            success=True,
            message="Code pulled",
            data={
                "status": "success",
                "task_id": task_id,
                "operation": "pull_code",
                "output": f"代码拉取完成: branch={branch}, commit=a1b2c3d",
                "branch": branch,
                "commit": "a1b2c3d",
                "changes": {"files": 2, "added": 15, "removed": 3}
            }
        )


# ==================== 使用示例 ====================

async def example():
    """使用示例"""
    
    # 1. 获取注册表
    registry = CommandRegistry.get_instance()
    
    # 2. 列出所有可用命令
    print("Available commands:")
    for cmd in registry.list_commands():
        print(f"  - {cmd['command']}: {cmd['description']}")
    
    # 3. 创建自定义处理器
    @register_command("custom_report", priority=CommandPriority.NORMAL, timeout=60)
    class CustomReportHandler(BaseCommandHandler):
        command_type = "custom_report"
        
        @property
        def description(self) -> str:
            return "Generate custom report"
        
        async def execute(self, context: CommandContext) -> CommandResult:
            report_type = context.params.get("type", "summary")
            logger.info(f"Generating {report_type} report")
            
            return CommandResult(
                success=True,
                message=f"{report_type} report generated",
                data={"report_url": f"/reports/{report_type}.pdf"}
            )
    
    # 4. 执行命令
    context = CommandContext(
        command_id="test_cmd_001",
        device_id="DEV_001",
        command="adjust_signal",
        params={"plan": "adaptive"}
    )
    
    executor = CommandExecutor()
    result = await executor.execute_command(context)
    print(f"Result: {result.success}, {result.message}")


if __name__ == "__main__":
    asyncio.run(example())
