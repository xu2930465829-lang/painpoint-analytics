"""
报告生成器 — 将分析结果渲染为专业 HTML 报告
可直接打印为 PDF 或通过浏览器预览。

v2.0 — 新增：执行摘要、优先级矩阵、用户画像、行动建议
"""
import os
import json
from datetime import datetime
from typing import List, Optional, Dict
from jinja2 import Environment, FileSystemLoader

from ..schema import ScoredPainPoint, PainPoint, EMOTION_LABELS
from ..storage.database import Database

TEMPLATE_DIR = os.path.join(os.path.dirname(__file__), "templates")


class ReportGenerator:
    """HTML 报告生成器 v2"""

    def __init__(self, db: Optional[Database] = None, output_dir: Optional[str] = None):
        self.db = db or Database()
        self.output_dir = output_dir or os.path.join(
            os.path.dirname(self.db.db_path), "..", "reports"
        )
        self.env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=True)

    def generate(self, project_id: int, output_path: Optional[str] = None) -> str:
        project = self.db.get_project(project_id)
        if not project:
            raise ValueError(f"项目不存在: project_id={project_id}")

        stats = self.db.get_project_stats(project_id)
        total_comments = stats.get("valid_comments", 0)
        pain_points = self.db.get_aggregated_pain_points(project_id, total_comments)
        raw_pains = self.db.get_pain_points(project_id)
        comments = self.db.get_comments(project_id, limit=50)

        # === 核心指标 ===
        top_pains = pain_points[:5] if pain_points else []
        emotion_dist = self._calc_emotion_distribution(project_id)
        dim_dist = stats.get("dimension_distribution", [])
        quality = self._assess_quality(stats, pain_points)

        # === 补充指标 ===
        emotion_index = self._calc_emotion_index(emotion_dist)
        top_dim = dim_dist[0]["dimension"] if dim_dist else "无"
        top_dim_count = dim_dist[0]["cnt"] if dim_dist else 0
        extraction_rate = (stats.get("total_pain_points", 0) /
                          max(stats.get("valid_comments", 0), 1))

        # === 优先级矩阵（供可视化用） ===
        matrix_items = []
        for pp in pain_points:
            matrix_items.append({
                "label": pp.pain_description[:20],
                "dimension": pp.dimension,
                "x": round(pp.confidence, 1),
                "y": round(pp.resonance_score, 1),
                "size": pp.frequency,
                "priority": pp.priority_score,
            })

        # === 行动建议 ===
        recommendations = self._generate_recommendations(pain_points, dim_dist)

        # === 用户画像 ===
        personas = self._generate_personas(raw_pains, dim_dist)

        # === 执行摘要 ===
        exec_summary = self._generate_exec_summary(
            total_comments, pain_points, dim_dist, emotion_index, top_dim
        )

        # === 渲染 ===
        template = self.env.get_template("report.html")
        html = template.render(
            project=project,
            stats=stats,
            total_comments=total_comments,
            pain_points=pain_points,
            top_pains=top_pains,
            emotion_distribution=emotion_dist,
            dimension_distribution=dim_dist,
            quality=quality,
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M"),
            generated_at_cn=datetime.now().strftime("%Y年%m月%d日"),
            EMOTION_LABELS=EMOTION_LABELS,
            # === 新指标 ===
            emotion_index=emotion_index,
            top_dimension=top_dim,
            top_dimension_count=top_dim_count,
            extraction_rate=round(extraction_rate * 100, 1),
            matrix_items=matrix_items,
            recommendations=recommendations,
            personas=personas,
            exec_summary=exec_summary,
            pain_count=len(pain_points),
            # 高共鸣痛点示例（用于用户原声墙）
            top_quotes=self._collect_top_quotes(raw_pains, comments),
        )

        # === 写入 ===
        if not output_path:
            safe_name = project["name"].replace(" ", "_").replace("/", "_")
            date_str = datetime.now().strftime("%Y%m%d_%H%M")
            os.makedirs(self.output_dir, exist_ok=True)
            output_path = os.path.join(self.output_dir, f"{safe_name}_{date_str}.html")

        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html)
        return output_path

    # ==================== 指标计算 ====================

    def _calc_emotion_distribution(self, project_id: int) -> List[Dict]:
        pains = self.db.get_pain_points(project_id)
        dist = {1: 0, 2: 0, 3: 0}
        for p in pains:
            s = p.get("emotion_score", 2)
            dist[s] = dist.get(s, 0) + 1
        total = sum(dist.values()) or 1
        return [
            {"score": k, "label": EMOTION_LABELS.get(k, ""), "count": v,
             "pct": round(v / total * 100, 1)}
            for k, v in sorted(dist.items())
        ]

    def _calc_emotion_index(self, emotion_dist: List[Dict]) -> float:
        """加权平均情绪指数（1.0-3.0）"""
        total = sum(e["count"] for e in emotion_dist) or 1
        weighted = sum(e["score"] * e["count"] for e in emotion_dist)
        return round(weighted / total, 2)

    def _assess_quality(self, stats: Dict, pain_points: List) -> Dict:
        total = stats.get("valid_comments", 0)
        pain_count = stats.get("total_pain_points", 0)
        if total == 0:
            return {"level": "insufficient", "label": "数据不足", "message": "请先导入评论数据"}
        rate = pain_count / max(total, 1)
        if rate < 0.3:
            return {"level": "low", "label": "偏低", "message": f"痛点提取率 {rate:.0%}"}
        elif rate < 0.6:
            return {"level": "medium", "label": "正常", "message": f"痛点提取率 {rate:.0%}，数据质量良好"}
        else:
            return {"level": "high", "label": "优秀", "message": f"痛点提取率 {rate:.0%}，评论质量很高"}

    # ==================== 洞察生成 ====================

    def _generate_exec_summary(self, total_comments: int,
                                pain_points: List[ScoredPainPoint],
                                dim_dist: List[Dict],
                                emotion_index: float,
                                top_dim: str) -> str:
        if total_comments == 0 or not pain_points:
            return "暂无足够数据生成执行摘要。"

        top = pain_points[0]
        parts = []
        parts.append(f"本次研究共分析 **{total_comments} 条** 用户评论，提取 **{len(pain_points)} 类** 核心痛点。")

        parts.append(
            f"最突出的用户怨念集中在 **「{top.dimension}」** 领域（{top.pain_description}），"
            f"共鸣指数达到 **{top.resonance_score}**，置信度 **{top.confidence:.0f}%**。"
        )

        if dim_dist:
            parts.append(
                f"从维度分布看，**「{dim_dist[0]['dimension']}」** 提及率最高（{dim_dist[0]['cnt']}次），"
                f"其次为 **「{dim_dist[1]['dimension']}」**（{dim_dist[1]['cnt']}次）。" if len(dim_dist) > 1 else ""
            )

        if emotion_index:
            level = "偏负面" if emotion_index > 2.0 else "中等" if emotion_index > 1.5 else "温和"
            parts.append(f"用户整体情绪指数为 **{emotion_index}**（{level}），需重点关注高情绪分值段的具体问题。")

        parts.append(
            "建议优先解决 **共鸣指数 × 置信度** 加权排名 Top 3 的问题，"
            "这些问题正在直接影响核心用户的留存意愿和口碑传播。"
        )
        return "".join(parts)

    def _generate_recommendations(self, pain_points: List[ScoredPainPoint],
                                   dim_dist: List[Dict]) -> List[Dict]:
        """生成行动建议"""
        recs = []
        dim_suggestions = {
            "产品质量": "加强 QC 检测流程，针对高频故障点做专项改进；建立用户反馈闭环",
            "使用体验": "优化产品交互设计，简化操作流程；增加使用引导和教育内容",
            "售后服务": "缩短响应时间，建立 48h 内必响应机制；优化退换货流程",
            "价格性价比": "考虑推出基础版/Pro版分层定价；增加套餐组合优惠",
            "外观设计": "在保持颜值优势的同时，优化人机工程学设计",
            "物流交付": "升级包装材质，增加运输保护；提供物流实时追踪",
            "其他": "深入分析用户反馈，识别未被覆盖的需求维度",
        }

        for i, pp in enumerate(pain_points[:5]):
            dim = pp.dimension
            suggestion = dim_suggestions.get(dim, "深入分析用户反馈，制定针对性改进方案")
            recs.append({
                "rank": i + 1,
                "dimension": dim,
                "issue": pp.pain_description,
                "suggestion": suggestion,
                "priority_score": pp.priority_score,
                "impact": "高" if pp.priority_score >= 5 else ("中" if pp.priority_score >= 2 else "低"),
                "effort": "中" if dim in ("产品质量", "价格性价比") else "低",
            })
        return recs

    def _generate_personas(self, raw_pains: List[Dict],
                            dim_dist: List[Dict]) -> List[Dict]:
        """基于痛点数据生成用户画像"""
        if not raw_pains:
            return []

        total = len(raw_pains)
        personas = []

        # 按维度聚类成画像
        dim_counts = {}
        for p in raw_pains:
            d = p.get("dimension", "其他")
            dim_counts[d] = dim_counts.get(d, 0) + 1

        sorted_dims = sorted(dim_counts.items(), key=lambda x: x[1], reverse=True)

        persona_templates = {
            "产品质量": {
                "name": "品质敏感型用户",
                "icon": "🔧",
                "desc": "对产品做工和可靠性要求高，一旦出现质量问题会迅速流失并产生负面口碑。",
            },
            "使用体验": {
                "name": "体验导向型用户",
                "icon": "💡",
                "desc": "注重日常使用的便利性和舒适度，愿意为好体验付费但容忍度低。",
            },
            "售后服务": {
                "name": "服务依赖型用户",
                "icon": "🤝",
                "desc": "购买决策受售后政策影响大，好的服务体验能带来复购和推荐。",
            },
            "价格性价比": {
                "name": "价值敏感型用户",
                "icon": "💰",
                "desc": "精打细算，会在多个品牌间比价，需要明确的性价比说服力。",
            },
            "外观设计": {
                "name": "颜值驱动型用户",
                "icon": "🎨",
                "desc": "第一印象决定购买，但若体验跟不上会迅速失望并给出差评。",
            },
        }

        for dim, count in sorted_dims[:3]:
            template = persona_templates.get(dim, {
                "name": dim,
                "icon": "📋",
                "desc": "关注此维度的用户群。",
            })
            personas.append({
                **template,
                "dimension": dim,
                "count": count,
                "pct": round(count / total * 100, 1),
            })
        return personas

    def _collect_top_quotes(self, raw_pains: List[Dict],
                             comments: List[Dict]) -> List[Dict]:
        """收集高情绪值的用户原声"""
        sorted_pains = sorted(raw_pains, key=lambda x: x.get("emotion_score", 0), reverse=True)
        quotes = []
        seen = set()
        for p in sorted_pains:
            text = p.get("raw_text", "")
            if text and text not in seen and len(quotes) < 8:
                seen.add(text)
                quotes.append({
                    "text": text,
                    "dimension": p.get("dimension", ""),
                    "emotion": p.get("emotion_score", 2),
                })
        return quotes
