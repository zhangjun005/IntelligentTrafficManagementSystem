"""
日志配置
"""
import sys
import logging
import structlog
from pythonjsonlogger import jsonlogger


def setup_logging():
    """设置结构化日志"""
    # 配置 stdlib logging 根 logger 到 INFO（默认是 WARNING，导致业务 INFO 日志被过滤）
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        stream=sys.stdout,
        force=True,
    )

    # 配置structlog
    shared_processors = [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
    ]

    # 生产环境使用JSON格式
    if sys.stderr.isatty():
        # 开发环境使用彩色控制台输出
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(colors=True)
        ]
    else:
        # 生产环境使用JSON输出
        processors = shared_processors + [
            jsonlogger.JsonFormatter()
        ]

    structlog.configure(
        processors=processors,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )
