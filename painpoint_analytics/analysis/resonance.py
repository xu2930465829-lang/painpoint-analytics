"""
共鸣权重公式模块 — 从频次到商业价值的量化
"""
import math
from typing import List
from ..schema import ScoredPainPoint


def resonance_formula(likes: int, replies: int, emotion: float) -> float:
    """
    共鸣指数(R) = ln(互动总量 + 1) × 情绪系数(e)

    情绪系数:
      avg_emotion ∈ [1.0, 1.5) → 0.5 (轻微吐槽)
      avg_emotion ∈ [1.5, 2.5) → 1.0 (明显不满)
      avg_emotion ∈ [2.5, 3.0] → 2.0 (强烈愤怒)
    """
    engagement = likes + replies
    log_engagement = math.log(max(engagement, 0) + 1)

    if emotion >= 2.5:
        coeff = 2.0
    elif emotion >= 1.5:
        coeff = 1.0
    else:
        coeff = 0.5

    return round(log_engagement * coeff, 2)


def calculate_priority(resonance: float, confidence: float) -> float:
    """
    最终优先级得分(P) = R × C / 100

    R: 共鸣指数 (resonance)
    C: 置信度百分比 (confidence)
    """
    return round(resonance * confidence / 100, 2)


def rank_pain_points(points: List[ScoredPainPoint], total_comments: int) -> List[ScoredPainPoint]:
    """
    对痛点列表进行完整评分和排序

    参数:
      points: 未评分的痛点列表（需有 frequency, total_likes, total_replies, avg_emotion）
      total_comments: 总评论数（用于计算置信度）

    返回:
      按 priority_score 降序排列的完整评分列表
    """
    for p in points:
        p.resonance_score = resonance_formula(p.total_likes, p.total_replies, p.avg_emotion)
        p.confidence = min(p.frequency / max(total_comments, 1) * 100, 100.0)
        p.priority_score = calculate_priority(p.resonance_score, p.confidence)

    points.sort(key=lambda x: x.priority_score, reverse=True)
    return points
