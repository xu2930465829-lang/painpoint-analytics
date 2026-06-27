"""
质量检测模块 — 评估 AI 分析的精确率和召回率

核心方法：
  1. 从同一批评论中抽取样本
  2. 手工标注痛点（作为 Ground Truth）
  3. 与 AI 分析结果比对
  4. 计算精确率(Precision)、召回率(Recall)和 F1 值
"""
from typing import List, Optional, Dict, Tuple
from dataclasses import dataclass
from ..schema import PainPoint
from ..storage.database import Database


@dataclass
class QualityReport:
    """质量检测报告"""
    sample_size: int
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float
    f1_score: float
    dimension_accuracy: Dict[str, float]
    details: List[Dict]


class QualityTester:
    """
    质量检测器

    手动标注格式:
    [
        {
            "comment_id": 1,
            "expected_pains": [
                {"raw_text": "水泵异响", "dimension": "产品质量", "emotion_score": 3},
                ...
            ]
        },
        ...
    ]
    """

    def __init__(self, db: Optional[Database] = None):
        self.db = db or Database()

    def evaluate(self, project_id: int,
                 ground_truth: List[Dict]) -> QualityReport:
        """
        将 AI 分析结果与人工标注比对

        参数:
          project_id: 项目 ID
          ground_truth: 人工标注数据

        返回:
          QualityReport 包含精确率、召回率、F1 等
        """
        # 获取 AI 分析结果
        db_pains = self.db.get_pain_points(project_id)

        # 构建 comment_id -> 实际 AI 提取的痛点列表
        ai_pains_by_comment: Dict[int, List[Dict]] = {}
        for p in db_pains:
            cid = p["comment_id"]
            if cid not in ai_pains_by_comment:
                ai_pains_by_comment[cid] = []
            ai_pains_by_comment[cid].append(p)

        # 构建 comment_id -> 人工标注的痛点列表
        gt_by_comment: Dict[int, List[Dict]] = {}
        for item in ground_truth:
            cid = item["comment_id"]
            gt_by_comment[cid] = item.get("expected_pains", [])

        tp = 0  # AI 命中且正确
        fp = 0  # AI 提取了但人工没标（可能是误报）
        fn = 0  # 人工标了但 AI 没提取

        dim_correct: Dict[str, int] = {}
        dim_total: Dict[str, int] = {}

        details = []

        all_comment_ids = set(list(ai_pains_by_comment.keys()) + list(gt_by_comment.keys()))

        for cid in all_comment_ids:
            ai_items = ai_pains_by_comment.get(cid, [])
            gt_items = gt_by_comment.get(cid, [])

            # 用 raw_text 模糊匹配
            gt_texts = {g["raw_text"]: g for g in gt_items}
            ai_texts = {a["raw_text"]: a for a in ai_items}

            # TP: AI 提取且在 GT 中
            comment_tp = 0
            for ai_text, ai_item in ai_texts.items():
                # 检查是否在 GT 中（部分匹配）
                matched = False
                for gt_text, gt_item in gt_texts.items():
                    if (ai_text in gt_text or gt_text in ai_text
                            or self._similar(ai_text, gt_text) > 0.6):
                        matched = True
                        # 检查维度是否正确
                        dim = ai_item.get("dimension", "")
                        gt_dim = gt_item.get("dimension", "")
                        if dim and gt_dim:
                            dim_total[gt_dim] = dim_total.get(gt_dim, 0) + 1
                            if dim == gt_dim:
                                dim_correct[gt_dim] = dim_correct.get(gt_dim, 0) + 1
                        break
                if matched:
                    comment_tp += 1

            tp += comment_tp

            # FP: AI 提取了但不在 GT 中
            ai_matched = set()
            for ai_text in ai_texts:
                found = False
                for gt_text in gt_texts:
                    if (ai_text in gt_text or gt_text in ai_text
                            or self._similar(ai_text, gt_text) > 0.6):
                        found = True
                        break
                if not found:
                    ai_matched.add(ai_text)
            fp += len(ai_matched)

            # FN: GT 有但 AI 没提取
            gt_matched = set()
            for gt_text in gt_texts:
                found = False
                for ai_text in ai_texts:
                    if (gt_text in ai_text or ai_text in gt_text
                            or self._similar(gt_text, ai_text) > 0.6):
                        found = True
                        break
                if not found:
                    gt_matched.add(gt_text)
            fn += len(gt_matched)

            details.append({
                "comment_id": cid,
                "ai_count": len(ai_items),
                "gt_count": len(gt_items),
                "tp": comment_tp,
                "fp": len(ai_matched),
                "fn": len(gt_matched),
            })

        total_samples = len(all_comment_ids)
        precision = tp / max(tp + fp, 1)
        recall = tp / max(tp + fn, 1)
        f1 = 2 * precision * recall / max(precision + recall, 0.001)

        dim_accuracy = {}
        for dim, total in dim_total.items():
            dim_accuracy[dim] = round(dim_correct.get(dim, 0) / max(total, 1), 2)

        return QualityReport(
            sample_size=total_samples,
            true_positives=tp,
            false_positives=fp,
            false_negatives=fn,
            precision=round(precision, 3),
            recall=round(recall, 3),
            f1_score=round(f1, 3),
            dimension_accuracy=dim_accuracy,
            details=details,
        )

    @staticmethod
    def _similar(a: str, b: str) -> float:
        """简单文本相似度（基于公共子串比例）"""
        a, b = a.lower(), b.lower()
        if not a or not b:
            return 0.0
        # 最长公共子序列比例
        m, n = len(a), len(b)
        dp = [[0] * (n + 1) for _ in range(m + 1)]
        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if a[i - 1] == b[j - 1]:
                    dp[i][j] = dp[i - 1][j - 1] + 1
                else:
                    dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])
        lcs = dp[m][n]
        return lcs / max(len(a), len(b))

    def print_report(self, report: QualityReport):
        """打印可读的质量检测报告"""
        print("=" * 50)
        print("  质量检测报告")
        print("=" * 50)
        print(f"  样本量:    {report.sample_size} 条评论")
        print(f"  精确率:    {report.precision:.1%}")
        print(f"  召回率:    {report.recall:.1%}")
        print(f"  F1 值:     {report.f1_score:.3f}")
        print(f"  TP: {report.true_positives}  FP: {report.false_positives}  FN: {report.false_negatives}")
        if report.dimension_accuracy:
            print(f"\n  维度准确率:")
            for dim, acc in sorted(report.dimension_accuracy.items()):
                print(f"    {dim}: {acc:.0%}")
        print("=" * 50)

        if report.precision < 0.8:
            print("  ⚠️  精确率低于 80%，建议检查 AI Prompt 或增加维度约束")
        if report.recall < 0.7:
            print("  ⚠️  召回率低于 70%，建议检查评论质量或调整情绪阈值")
        if report.f1_score >= 0.8:
            print("  ✅ F1 >= 0.8，分析质量优秀，可以交付")
        elif report.f1_score >= 0.6:
            print("  📋 F1 >= 0.6，分析质量可接受，建议人工复核关键维度")
        else:
            print("  ❌ F1 < 0.6，分析质量偏低，强烈建议调整后重新分析")
        print("=" * 50)
