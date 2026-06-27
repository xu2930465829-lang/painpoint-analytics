"""
📊 用户痛点分析工具 — 精益数据分析变现平台
===========================================
从社交媒体评论中精确捕捉用户痛点，量化共鸣强度，
生成可交付的专业分析报告。
"""

__version__ = "0.1.0"
__author__ = "PainPoint Analytics"

from .config import settings
from .schema import RawComment, PainPoint, ScoredPainPoint
