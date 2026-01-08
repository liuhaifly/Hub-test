"""
日志配置
"""

import logging
import sys
from pathlib import Path
from typing import Optional


def setup_logging(
    level: str = "INFO",
    logs_dir: str = "./logs",
    log_file: Optional[str] = None
) -> None:
    """设置日志配置"""
    
    # 创建日志目录
    logs_path = Path(logs_dir)
    logs_path.mkdir(exist_ok=True)
    
    # 设置日志级别
    log_level = getattr(logging, level.upper())
    
    # 配置日志格式
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    # 配置根日志器
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    
    # 清除现有处理器
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)
    
    # 文件处理器
    if log_file:
        file_handler = logging.FileHandler(logs_path / log_file)
        file_handler.setLevel(log_level)
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    else:
        # 默认日志文件
        default_file_handler = logging.FileHandler(logs_path / "graph_rag.log")
        default_file_handler.setLevel(log_level)
        default_file_handler.setFormatter(formatter)
        root_logger.addHandler(default_file_handler)


def get_logger(name: str) -> logging.Logger:
    """获取日志器"""
    return logging.getLogger(name)