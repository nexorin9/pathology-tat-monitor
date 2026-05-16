"""
统一日志工具
级别：DEBUG/INFO/WARNING/ERROR
"""

import logging
import sys
from pathlib import Path
from typing import Optional


def setup_logger(
    name: str = "pathology-tat-monitor",
    log_file: Optional[str] = None,
    level: int = logging.INFO
) -> logging.Logger:
    """
    设置并返回日志记录器

    Args:
        name: 日志记录器名称
        log_file: 日志文件路径（可选，为None时只输出到控制台）
        level: 日志级别（默认INFO）

    Returns:
        logging.Logger: 配置好的日志记录器
    """
    logger = logging.getLogger(name)
    logger.setLevel(level)

    # 清除已有的处理器，避免重复
    if logger.handlers:
        logger.handlers.clear()

    # 格式
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # 控制台处理器
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(level)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 文件处理器（可选）
    if log_file:
        log_path = Path(log_file)
        # 不自动创建目录，只在父目录存在时创建文件
        if log_path.parent.exists():
            file_handler = logging.FileHandler(log_file, encoding="utf-8")
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        else:
            # 父目录不存在，仅输出到控制台，不报错
            pass

    return logger


def get_logger(name: str = "pathology-tat-monitor") -> logging.Logger:
    """
    获取日志记录器（如果已存在则直接返回）

    Args:
        name: 日志记录器名称

    Returns:
        logging.Logger: 日志记录器
    """
    return logging.getLogger(name)