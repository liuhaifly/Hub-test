"""
统一日志系统配置
"""

import sys
from loguru import logger
from typing import Optional


def setup_logging(level: str = "INFO", logs_dir: str = "./logs", log_file: Optional[str] = None):
    """设置日志系统"""
    
    # 移除默认处理器
    logger.remove()
    
    # 控制台日志格式
    console_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
        "<level>{message}</level>"
    )
    
    # 文件日志格式
    file_format = (
        "{time:YYYY-MM-DD HH:mm:ss} | "
        "{level: <8} | "
        "{name}:{function}:{line} | "
        "{message}"
    )
    
    # 添加控制台处理器
    logger.add(
        sys.stdout,
        format=console_format,
        level=level,
        colorize=True
    )
    
    # 添加文件处理器
    if log_file:
        logger.add(
            f"{logs_dir}/{log_file}",
            format=file_format,
            level=level,
            rotation="10 MB",
            retention="30 days",
            compression="zip",
            encoding="utf-8"
        )
    else:
        logger.add(
            f"{logs_dir}/app.log",
            format=file_format,
            level=level,
            rotation="10 MB",
            retention="30 days",
            compression="zip",
            encoding="utf-8"
        )
    
    return logger


def get_logger(name: str):
    """获取指定名称的日志器"""
    return logger.bind(name=name)