"""
日志系统 — 全链路可观测性
"""
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from ..config import settings


def setup_logging(name: str = "painpoint", level: str = None) -> logging.Logger:
    """
    配置并返回日志记录器

    参数:
      name: 日志记录器名称
      level: 日志级别 (DEBUG/INFO/WARNING/ERROR)

    返回:
      logging.Logger 实例
    """
    level = level or settings.LOG_LEVEL
    log_level = getattr(logging, level.upper(), logging.INFO)

    logger = logging.getLogger(name)
    logger.setLevel(log_level)

    # 避免重复添加 Handler
    if logger.handlers:
        return logger

    # 控制台 Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)
    console_fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-5s | %(message)s",
        datefmt="%H:%M:%S",
    )
    console_handler.setFormatter(console_fmt)
    logger.addHandler(console_handler)

    # 文件 Handler
    log_dir = os.path.join(os.path.dirname(settings.DATABASE_PATH), "..", "logs")
    log_dir = os.path.abspath(log_dir)
    os.makedirs(log_dir, exist_ok=True)

    log_file = os.path.join(log_dir, f"{name}_{datetime.now().strftime('%Y%m%d')}.log")
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)  # 文件记录所有级别
    file_fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-5s | %(name)s | %(filename)s:%(lineno)d | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    file_handler.setFormatter(file_fmt)
    logger.addHandler(file_handler)

    return logger


def get_logger(name: str = "painpoint") -> logging.Logger:
    """获取已配置的日志记录器"""
    return logging.getLogger(name)
