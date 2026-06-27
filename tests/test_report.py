"""
测试报告生成器
"""
import os
import tempfile
import pytest
from painpoint_analytics.report.generator import ReportGenerator
from painpoint_analytics.schema import RawComment, PainPoint


class TestReportGenerator:
    """测试报告生成器"""

    @pytest.fixture
    def db_with_data(self, temp_db):
        """准备有数据的数据库"""
        pid = temp_db.create_project("测试报告项目", category="pet",
                                     client_name="品牌方A")
        comments = [
            RawComment(content="用了三天水泵异响质量堪忧", source="n1",
                       platform="xhs", likes=45, replies=12),
            RawComment(content="猫根本不喝摆在那吃灰", source="n1",
                       platform="xhs", likes=38, replies=8),
            RawComment(content="漏水漏了一滩水", source="n2",
                       platform="xhs", likes=67, replies=23),
        ]
        temp_db.import_comments(pid, comments)

        pain_points = [
            PainPoint(raw_text="水泵异响", dimension="产品质量", emotion_score=3,
                      comment_id=1, specific_scenario="夜间使用",
                      expectation_gap="期望静音"),
            PainPoint(raw_text="猫不喝", dimension="使用体验", emotion_score=2,
                      comment_id=2, specific_scenario="日常喂养",
                      expectation_gap="期望宠物喜欢"),
            PainPoint(raw_text="漏水", dimension="产品质量", emotion_score=3,
                      comment_id=3, specific_scenario="桌面使用",
                      expectation_gap="期望不漏水"),
        ]
        temp_db.save_pain_points(pid, pain_points)
        return pid, temp_db

    def test_generate_report(self, db_with_data):
        """生成报告的基础测试"""
        pid, db = db_with_data
        gen = ReportGenerator(db=db)

        with tempfile.NamedTemporaryFile(suffix=".html", delete=False) as f:
            output_path = f.name

        try:
            result = gen.generate(pid, output_path=output_path)
            assert os.path.exists(result)
            assert os.path.getsize(result) > 0

            with open(result, "r", encoding="utf-8") as f:
                content = f.read()
                # 验证关键内容
                assert "测试报告项目" in content
                assert "品牌方A" in content
                assert "3" in content  # 评论数/痛点数
                assert "产品质量" in content
                assert "使用体验" in content

        finally:
            if os.path.exists(output_path):
                os.unlink(output_path)

    def test_generate_report_no_data(self, temp_db):
        """无数据的项目不应生成报告"""
        pid = temp_db.create_project("空项目")
        gen = ReportGenerator(db=temp_db)

        with pytest.raises(ValueError, match="不存在"):
            gen.generate(999)

    def test_generate_report_default_output(self, db_with_data):
        """测试默认输出路径"""
        pid, db = db_with_data
        gen = ReportGenerator(db=db)

        result = gen.generate(pid)
        assert os.path.exists(result)
        assert result.endswith(".html")

        # 清理
        os.unlink(result)

    def test_emotion_distribution(self, temp_db):
        """测试情绪分布计算"""
        pid = temp_db.create_project("情绪测试")
        # 导入评论和痛点
        comments = [
            RawComment(content=f"评论{i}", source="n1", platform="xhs")
            for i in range(5)
        ]
        temp_db.import_comments(pid, comments)
        pains = [
            PainPoint(raw_text=f"痛点{i}", dimension="产品质量",
                      emotion_score=score, comment_id=i+1)
            for i, score in enumerate([3, 3, 2, 2, 1])
        ]
        temp_db.save_pain_points(pid, pains)

        gen = ReportGenerator(db=temp_db)
        dist = gen._calc_emotion_distribution(pid)
        assert len(dist) == 3  # 三个情绪级别

        scores = {d["score"]: d["count"] for d in dist}
        assert scores[1] == 1
        assert scores[2] == 2
        assert scores[3] == 2

    def test_quality_assessment(self, temp_db):
        """测试质量评估"""
        gen = ReportGenerator(db=temp_db)

        # 无数据
        q = gen._assess_quality({"valid_comments": 0, "total_pain_points": 0}, [])
        assert q["level"] == "insufficient"

        # 低提取率
        q = gen._assess_quality({"valid_comments": 100, "total_pain_points": 10}, [])
        assert q["level"] == "low"

        # 中等提取率
        q = gen._assess_quality({"valid_comments": 100, "total_pain_points": 40}, [])
        assert q["level"] == "medium"

        # 高提取率
        q = gen._assess_quality({"valid_comments": 100, "total_pain_points": 70}, [])
        assert q["level"] == "high"

    def test_exec_summary(self, db_with_data):
        """测试执行摘要生成"""
        pid, db = db_with_data
        gen = ReportGenerator(db=db)
        stats = db.get_project_stats(pid)
        total = stats["valid_comments"]
        pain_points = db.get_aggregated_pain_points(pid, total)
        dims = stats["dimension_distribution"]
        emotion_dist = gen._calc_emotion_distribution(pid)
        emotion_index = gen._calc_emotion_index(emotion_dist)
        top_dim = dims[0]["dimension"] if dims else "无"

        summary = gen._generate_exec_summary(
            total, pain_points, dims, emotion_index, top_dim
        )
        assert len(summary) > 30
        assert "共鸣指数" in summary or "痛点" in summary

    def test_recommendations(self, db_with_data):
        """测试行动建议生成"""
        pid, db = db_with_data
        gen = ReportGenerator(db=db)
        stats = db.get_project_stats(pid)
        total = stats["valid_comments"]
        pain_points = db.get_aggregated_pain_points(pid, total)
        dims = stats["dimension_distribution"]

        recs = gen._generate_recommendations(pain_points, dims)
        assert len(recs) <= 5
        if recs:
            assert "dimension" in recs[0]
            assert "suggestion" in recs[0]
