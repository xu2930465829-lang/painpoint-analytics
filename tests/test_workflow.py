"""
集成测试 — 端到端工作流验证
"""
import os
import json
import tempfile
import pytest
from unittest.mock import patch, MagicMock

from painpoint_analytics.storage.database import Database
from painpoint_analytics.collector.importer import import_from_csv
from painpoint_analytics.analysis.taxonomy import Taxonomy
from painpoint_analytics.analysis.engine import AnalysisEngine
from painpoint_analytics.report.generator import ReportGenerator
from painpoint_analytics.crm.tracker import LeadTracker
from painpoint_analytics.schema import RawComment


# 模拟 API 响应
MOCK_API_RESPONSE = {
    "choices": [{
        "message": {
            "content": json.dumps({
                "pain_points": [
                    {"comment_id": 1, "raw_text": "水泵异响",
                     "dimension": "产品质量", "emotion_score": 3,
                     "specific_scenario": "夜间使用",
                     "expectation_gap": "期望静音"},
                    {"comment_id": 2, "raw_text": "猫不喝水",
                     "dimension": "使用体验", "emotion_score": 2,
                     "specific_scenario": "日常喂养",
                     "expectation_gap": "期望宠物喜欢"},
                    {"comment_id": 3, "raw_text": "漏水严重",
                     "dimension": "产品质量", "emotion_score": 3,
                     "specific_scenario": "桌面使用",
                     "expectation_gap": "期望不漏水"},
                ],
                "summary": {
                    "analyzed_count": 3, "pain_point_count": 3,
                    "dominant_dimension": "产品质量",
                    "keywords": ["噪音", "漏水"]
                }
            })
        }
    }],
    "usage": {"total_tokens": 400}
}


class TestEndToEndWorkflow:
    """端到端工作流测试"""

    @pytest.fixture
    def db(self):
        """为每个测试创建独立数据库（Windows自动清理）"""
        import gc
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        db = Database(db_path=path)
        yield db
        del db
        gc.collect()
        for suffix in ["", "-wal", "-shm"]:
            try:
                os.unlink(path + suffix)
            except (PermissionError, FileNotFoundError):
                pass

    def test_full_workflow(self, db):
        """完整工作流：创建项目 → 导入 → 分析 → 报告 → CRM"""
        # 1. 创建项目
        pid = db.create_project("集成测试项目", category="default",
                                client_name="测试客户")
        assert pid > 0

        # 2. 导入评论
        comments = [
            RawComment(content="用了三天水泵就开始有异响了", source="n1",
                       platform="xhs", likes=45, replies=12),
            RawComment(content="猫根本不喝摆在那吃灰", source="n1",
                       platform="xhs", likes=38, replies=8),
            RawComment(content="漏水！放在桌子上漏了一滩水", source="n2",
                       platform="xhs", likes=67, replies=23),
        ]
        imported = db.import_comments(pid, comments)
        assert imported == 3
        assert db.count_comments(pid) == 3

        # 3. 运行 AI 分析（Mock API）
        tax = Taxonomy(category="default")
        engine = AnalysisEngine(taxonomy=tax, provider="deepseek")

        with patch("painpoint_analytics.analysis.engine.requests.post") as mock_post:
            mock_resp = MagicMock()
            mock_resp.status_code = 200
            mock_resp.json.return_value = MOCK_API_RESPONSE
            mock_post.return_value = mock_resp

            with patch("painpoint_analytics.analysis.engine.settings.DEEPSEEK_API_KEY", "sk-test-key"):
                db_comments = db.get_comments(pid)
                raw_comments = [
                    RawComment(id=c["id"], content=c["content"],
                               source=c.get("source", ""),
                               likes=c.get("likes", 0),
                               replies=c.get("replies", 0))
                    for c in db_comments
                ]
                result = engine.analyze_batch(raw_comments, project_id=pid)

        assert result.success is True
        assert len(result.pain_points) == 3

        # 4. 保存痛点到数据库
        saved = db.save_pain_points(pid, result.pain_points)
        assert saved == 3

        # 5. 验证聚合评分
        total = db.count_comments(pid)
        aggregated = db.get_aggregated_pain_points(pid, total)
        assert len(aggregated) > 0

        # 验证评分计算
        for sp in aggregated:
            assert sp.resonance_score > 0
            assert sp.confidence > 0
            assert sp.priority_score > 0

        # 6. 验证项目统计
        stats = db.get_project_stats(pid)
        assert stats["total_pain_points"] == 3
        assert len(stats["dimension_distribution"]) > 0

        # 7. 生成报告
        report_gen = ReportGenerator(db=db)
        with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
            report_path = f.name

        try:
            output = report_gen.generate(pid, output_path=report_path)
            assert os.path.exists(output)
            assert os.path.getsize(output) > 0
            # 验证是有效的 HTML
            with open(output, "r", encoding="utf-8") as f:
                content = f.read()
                assert "<html" in content.lower() or "<!DOCTYPE html" in content
                assert "集成测试项目" in content
        finally:
            if os.path.exists(report_path):
                os.unlink(report_path)

        # 8. 测试 CRM
        tracker = LeadTracker(db=db)
        lid = tracker.add_lead("测试客户公司", contact_channel="xhs",
                               contact_value="@test", project_id=pid,
                               estimated_value=5000)
        assert lid > 0

        tracker.update_status(lid, "contacted")
        leads = tracker.list_leads()
        assert len(leads) == 1
        assert leads[0]["status"] == "contacted"

        funnel = tracker.get_funnel()
        assert funnel.get("contacted", 0) == 1

        # 9. 验证可以同时查询所有数据
        project = db.get_project(pid)
        assert project is not None
        assert project["name"] == "集成测试项目"

    def test_csv_import_to_report(self, db):
        """从 CSV 导入到生成报告的完整流程"""
        # 1. 创建项目
        pid = db.create_project("CSV导入测试")

        # 2. 创建临时 CSV
        csv_content = (
            "source,platform,content,likes,replies,timestamp\n"
            "n1,xhs,产品质量太差了两天就坏了,30,5,2025-01-01\n"
            "n1,xhs,客服态度很差根本不解决问题,20,3,2025-01-01\n"
            "n2,xhs,价格偏贵性价比不高,15,2,2025-01-02\n"
        )
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv",
                                         encoding="utf-8", delete=False) as f:
            f.write(csv_content)
            csv_path = f.name

        try:
            # 3. 导入 CSV
            comments = import_from_csv(csv_path)
            assert len(comments) == 3

            imported = db.import_comments(pid, comments)
            assert imported == 3

            # 4. 验证评论数据
            db_comments = db.get_comments(pid)
            assert len(db_comments) == 3

            # 5. 验证点赞数正确解析
            likes = [c["likes"] for c in db_comments]
            assert 30 in likes
            assert 20 in likes
            assert 15 in likes

        finally:
            if os.path.exists(csv_path):
                os.unlink(csv_path)

    def test_csv_import_missing_column(self, db):
        """测试缺少必要列时的错误提示"""
        csv_content = "name,age\nAlice,25\n"
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv",
                                         encoding="utf-8", delete=False) as f:
            f.write(csv_content)
            csv_path = f.name

        try:
            with pytest.raises(ValueError, match="缺少内容列"):
                import_from_csv(csv_path)
        finally:
            if os.path.exists(csv_path):
                os.unlink(csv_path)

    def test_duplicate_detection(self, db):
        """测试导入去重功能"""
        pid = db.create_project("去重测试")
        comments = [
            RawComment(content="评论1", source="n1", platform="xhs"),
            RawComment(content="评论2", source="n1", platform="xhs"),
        ]
        assert db.import_comments(pid, comments) == 2
        assert db.import_comments(pid, comments) == 0  # 全部去重
        assert db.count_comments(pid) == 2

    def test_cascade_delete(self, db):
        """测试级联删除"""
        from painpoint_analytics.schema import PainPoint
        pid = db.create_project("级联删除测试")
        comments = [RawComment(content="测试评论", source="n1", platform="xhs")]
        db.import_comments(pid, comments)
        db.save_pain_points(pid, [
            PainPoint(raw_text="测试痛点", dimension="产品质量",
                      emotion_score=2, comment_id=1, project_id=pid)
        ])

        # 删除项目
        db.delete_project(pid)

        # 验证评论和痛点也被删除了
        assert db.get_comments(pid) == []
        assert db.get_pain_points(pid) == []
