"""
数据模型定义 — 核心数据结构的契约
所有模块通过这里定义的模型进行数据交换，保证上下游一致性。
"""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List
import hashlib


@dataclass
class RawComment:
    """原始评论数据模型"""
    content: str
    source: str = ""
    platform: str = "unknown"
    likes: int = 0
    replies: int = 0
    timestamp: Optional[str] = None
    id: Optional[int] = None
    project_id: Optional[int] = None

    def __post_init__(self):
        if not self.content or not self.content.strip():
            raise ValueError("评论内容不能为空")
        if self.likes < 0:
            raise ValueError(f"点赞数不能为负数: {self.likes}")
        if self.replies < 0:
            raise ValueError(f"回复数不能为负数: {self.replies}")

    @property
    def url_hash(self) -> str:
        """生成用于去重的短哈希"""
        raw = f"{self.platform}:{self.source}:{self.content.strip()[:100]}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]


@dataclass
class PainPoint:
    """AI 分析出的单个痛点"""
    raw_text: str
    dimension: str
    emotion_score: int
    comment_id: int
    specific_scenario: str = ""
    expectation_gap: str = ""
    id: Optional[int] = None
    project_id: Optional[int] = None

    def __post_init__(self):
        if not self.raw_text or not self.raw_text.strip():
            raise ValueError("痛点原文不能为空")
        if not self.dimension:
            raise ValueError("痛点维度不能为空")
        if self.emotion_score not in (1, 2, 3):
            raise ValueError(f"情绪评分必须为 1/2/3，收到: {self.emotion_score}")
        if self.comment_id < 0:
            raise ValueError(f"评论ID不能为负数: {self.comment_id}")


@dataclass
class ScoredPainPoint:
    """经过共鸣权重计算后的痛点（含聚合统计）"""
    dimension: str
    pain_description: str
    frequency: int = 1
    total_likes: int = 0
    total_replies: int = 0
    avg_emotion: float = 1.0
    resonance_score: float = 0.0
    confidence: float = 0.0
    priority_score: float = 0.0
    sample_quotes: List[str] = field(default_factory=list)
    specific_scenarios: List[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.dimension:
            raise ValueError("维度不能为空")
        if self.frequency < 1:
            raise ValueError(f"频次不能小于1: {self.frequency}")
        if self.avg_emotion < 1.0 or self.avg_emotion > 3.0:
            raise ValueError(f"平均情绪分超出范围 [1.0, 3.0]: {self.avg_emotion}")


# ============================================
# 通用枚举常量
# ============================================

EMOTION_LABELS = {
    1: "轻微吐槽",
    2: "明显不满",
    3: "强烈愤怒",
}

EMOTION_COEFFICIENTS = {
    1: 0.5,
    2: 1.0,
    3: 2.0,
}

PAIN_POINT_STATUS = [
    "pending",      # 待分析
    "analyzed",     # 已分析
    "reviewed",     # 已人工审核
    "reported",     # 已写入报告
]

LEAD_STATUS = [
    "new",          # 新线索
    "contacted",    # 已联系
    "replied",      # 已回复
    "negotiating",  # 谈判中
    "closed",       # 已成交
    "lost",         # 已丢失
]
