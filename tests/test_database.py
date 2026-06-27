"""
测试数据库模块
"""
import os
import pytest
from painpoint_analytics.storage.database import Database, resonance_formula
from painpoint_analytics.schema import RawComment, PainPoint


class TestDatabaseInit:
    """测试数据库初始化"""

    def test_init_creates_tables(self, temp_db):
        """初始化后应自动建表"""
        conn = temp_db._connect()
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
        ).fetchall()
        conn.close()
        table_names = [t["name"] for t in tables]
        assert "projects" in table_names
        assert "raw_comments" in table_names
        assert "pain_points" in table_names
        assert "leads" in table_names

    def test_custom_path(self):
        """自定义数据库路径"""
        import tempfile
        import gc
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        db = Database(db_path=path)
        assert os.path.exists(path)
        del db
        gc.collect()
        for suffix in ["", "-wal", "-shm"]:
            try:
                os.unlink(path + suffix)
            except (PermissionError, FileNotFoundError):
                pass


class TestProjectCRUD:
    """测试项目的增删改查"""

    def test_create_project(self, temp_db):
        pid = temp_db.create_project("测试项目", category="pet", client_name="客户A")
        assert pid > 0

    def test_get_project(self, temp_db):
        pid = temp_db.create_project("项目A", category="cat_a")
        p = temp_db.get_project(pid)
        assert p is not None
        assert p["name"] == "项目A"
        assert p["category"] == "cat_a"

    def test_get_nonexistent_project(self, temp_db):
        p = temp_db.get_project(999)
        assert p is None

    def test_list_projects(self, temp_db):
        assert temp_db.list_projects() == []
        temp_db.create_project("P1")
        temp_db.create_project("P2")
        assert len(temp_db.list_projects()) == 2

    def test_update_project(self, temp_db):
        pid = temp_db.create_project("旧名")
        temp_db.update_project(pid, name="新名", status="completed")
        p = temp_db.get_project(pid)
        assert p["name"] == "新名"
        assert p["status"] == "completed"

    def test_update_project_invalid_field(self, temp_db):
        pid = temp_db.create_project("测试")
        result = temp_db.update_project(pid, nonexistent="value")
        assert result is False

    def test_delete_project(self, temp_db):
        pid = temp_db.create_project("待删除")
        assert temp_db.delete_project(pid) is True
        assert temp_db.get_project(pid) is None

    def test_delete_nonexistent_project(self, temp_db):
        assert temp_db.delete_project(999) is False


class TestCommentCRUD:
    """测试评论管理"""

    def test_import_comments(self, temp_db, sample_comments):
        pid = temp_db.create_project("测试")
        imported = temp_db.import_comments(pid, sample_comments)
        assert imported == 8
        assert temp_db.count_comments(pid) == 8

    def test_import_deduplication(self, temp_db, sample_comments):
        pid = temp_db.create_project("测试")
        temp_db.import_comments(pid, sample_comments)
        second_import = temp_db.import_comments(pid, sample_comments)
        assert second_import == 0  # 全部去重
        assert temp_db.count_comments(pid) == 8

    def test_get_comments_ordered_by_likes(self, temp_db, sample_comments):
        pid = temp_db.create_project("测试")
        temp_db.import_comments(pid, sample_comments)
        comments = temp_db.get_comments(pid, limit=5)
        assert len(comments) == 5
        # 按点赞数降序排列
        likes = [c["likes"] for c in comments]
        assert likes == sorted(likes, reverse=True)

    def test_get_comments_valid_only(self, temp_db, sample_comments):
        pid = temp_db.create_project("测试")
        temp_db.import_comments(pid, sample_comments)
        # 先获取全部
        all_comments = temp_db.get_comments(pid, valid_only=False)
        assert len(all_comments) == 8

    def test_delete_comment(self, temp_db, sample_comments):
        pid = temp_db.create_project("测试")
        temp_db.import_comments(pid, sample_comments)
        comments = temp_db.get_comments(pid)
        cid = comments[0]["id"]
        assert temp_db.delete_comment(cid) is True
        assert temp_db.count_comments(pid) == 7


class TestPainPointCRUD:
    """测试痛点管理"""

    def test_save_and_get_pain_points(self, temp_db, sample_comments, sample_pain_points):
        pid = temp_db.create_project("测试")
        temp_db.import_comments(pid, sample_comments)

        # 保存痛点
        saved = temp_db.save_pain_points(pid, sample_pain_points)
        assert saved == 3

        # 获取
        pains = temp_db.get_pain_points(pid)
        assert len(pains) == 3

    def test_get_pain_points_by_dimension(self, temp_db, sample_comments, sample_pain_points):
        pid = temp_db.create_project("测试")
        temp_db.import_comments(pid, sample_comments)
        temp_db.save_pain_points(pid, sample_pain_points)

        quality_pains = temp_db.get_pain_points(pid, dimension="产品质量")
        assert len(quality_pains) == 2

        experience_pains = temp_db.get_pain_points(pid, dimension="使用体验")
        assert len(experience_pains) == 1

    def test_aggregated_pain_points(self, temp_db, sample_comments, sample_pain_points):
        pid = temp_db.create_project("测试")
        temp_db.import_comments(pid, sample_comments)
        temp_db.save_pain_points(pid, sample_pain_points)

        total = temp_db.count_comments(pid)
        aggregated = temp_db.get_aggregated_pain_points(pid, total)
        assert len(aggregated) == 3
        # 按优先级排序
        assert aggregated[0].priority_score >= aggregated[1].priority_score

    def test_aggregated_empty(self, temp_db):
        pid = temp_db.create_project("空项目")
        aggregated = temp_db.get_aggregated_pain_points(pid, 0)
        assert aggregated == []


class TestLeadCRUD:
    """测试线索管理"""

    def test_create_lead(self, temp_db):
        lid = temp_db.create_lead("测试公司", contact_channel="xhs",
                                  contact_value="@test", lead_source="主动搜索",
                                  estimated_value=5000)
        assert lid > 0

    def test_update_lead_status(self, temp_db):
        lid = temp_db.create_lead("公司A")
        assert temp_db.update_lead_status(lid, "contacted") is True
        assert temp_db.update_lead_status(lid, "negotiating") is True

    def test_update_lead_invalid_status(self, temp_db):
        lid = temp_db.create_lead("公司A")
        with pytest.raises(ValueError, match="无效"):
            temp_db.update_lead_status(lid, "invalid_status")

    def test_list_leads(self, temp_db):
        temp_db.create_lead("公司A", estimated_value=1000)
        temp_db.create_lead("公司B", estimated_value=2000)
        temp_db.create_lead("公司C", estimated_value=3000)
        leads = temp_db.list_leads()
        assert len(leads) == 3

    def test_list_leads_by_status(self, temp_db):
        l1 = temp_db.create_lead("公司A")
        l2 = temp_db.create_lead("公司B")
        temp_db.update_lead_status(l2, "negotiating")
        new_leads = temp_db.list_leads(status="new")
        assert len(new_leads) == 1
        assert new_leads[0]["id"] == l1

    def test_lead_funnel(self, temp_db):
        temp_db.create_lead("A")
        temp_db.create_lead("B")
        l3 = temp_db.create_lead("C")
        temp_db.update_lead_status(l3, "closed")
        funnel = temp_db.get_lead_funnel()
        assert funnel.get("new", 0) == 2
        assert funnel.get("closed", 0) == 1


class TestProjectStats:
    """测试项目统计"""

    def test_empty_project_stats(self, temp_db):
        pid = temp_db.create_project("空项目")
        stats = temp_db.get_project_stats(pid)
        assert stats["total_comments"] == 0
        assert stats["total_pain_points"] == 0
        assert stats["dimension_distribution"] == []

    def test_project_stats_with_data(self, temp_db, sample_comments, sample_pain_points):
        pid = temp_db.create_project("测试")
        temp_db.import_comments(pid, sample_comments)
        temp_db.save_pain_points(pid, sample_pain_points)
        stats = temp_db.get_project_stats(pid)
        assert stats["total_comments"] == 8
        assert stats["total_pain_points"] == 3
        assert len(stats["dimension_distribution"]) == 2  # 两个维度


class TestResonanceFormula:
    """测试共鸣公式"""

    def test_basic_formula(self):
        # ln(100 + 20 + 1) * 1.0 (emotion=2)
        score = resonance_formula(likes=100, replies=20, emotion=2.0)
        assert score > 0
        import math
        expected = round(math.log(121) * 1.0, 2)
        assert score == expected

    def test_high_emotion_coefficient(self):
        # emotion >= 2.5 → coeff=2.0
        score_high = resonance_formula(likes=50, replies=10, emotion=2.8)
        score_low = resonance_formula(likes=50, replies=10, emotion=1.2)
        assert score_high > score_low

    def test_zero_interaction(self):
        score = resonance_formula(likes=0, replies=0, emotion=2.0)
        import math
        assert score == round(math.log(1) * 1.0, 2)
        assert score == 0.0

    def test_large_numbers(self):
        score = resonance_formula(likes=99999, replies=99999, emotion=3.0)
        import math
        expected = round(math.log(199999) * 2.0, 2)
        assert score == expected

    def test_negative_values(self):
        # 应该被 max(x, 0) 保护
        score = resonance_formula(likes=-5, replies=-3, emotion=2.0)
        import math
        assert score == round(math.log(1) * 1.0, 2)
        assert score == 0.0

    @pytest.mark.parametrize("emotion,expected_coeff", [
        (1.0, 0.5),
        (1.4, 0.5),
        (1.5, 1.0),
        (2.0, 1.0),
        (2.4, 1.0),
        (2.5, 2.0),
        (3.0, 2.0),
    ])
    def test_emotion_thresholds(self, emotion, expected_coeff):
        import math
        score = resonance_formula(likes=10, replies=0, emotion=emotion)
        expected = round(math.log(11) * expected_coeff, 2)
        assert score == expected
