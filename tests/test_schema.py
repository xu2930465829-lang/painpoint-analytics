"""
测试数据模型模块
"""
import pytest
from painpoint_analytics.schema import RawComment, PainPoint, ScoredPainPoint


class TestRawComment:
    """测试 RawComment 数据模型"""

    def test_create_valid(self):
        c = RawComment(content="测试评论", source="note_001", platform="xhs",
                       likes=10, replies=2)
        assert c.content == "测试评论"
        assert c.likes == 10
        assert c.replies == 2
        assert c.url_hash  # 自动生成
        assert len(c.url_hash) == 16

    def test_empty_content_raises(self):
        with pytest.raises(ValueError, match="不能为空"):
            RawComment(content="")

    def test_whitespace_content_raises(self):
        with pytest.raises(ValueError, match="不能为空"):
            RawComment(content="   ")

    def test_negative_likes_raises(self):
        with pytest.raises(ValueError, match="不能为负数"):
            RawComment(content="test", likes=-1)

    def test_negative_replies_raises(self):
        with pytest.raises(ValueError, match="不能为负数"):
            RawComment(content="test", replies=-5)

    def test_url_hash_uniqueness(self):
        c1 = RawComment(content="相同内容", source="a", platform="xhs")
        c2 = RawComment(content="相同内容", source="a", platform="xhs")
        c3 = RawComment(content="不同内容", source="a", platform="xhs")
        assert c1.url_hash == c2.url_hash
        assert c1.url_hash != c3.url_hash

    def test_url_hash_diff_source(self):
        c1 = RawComment(content="内容", source="a", platform="xhs")
        c2 = RawComment(content="内容", source="b", platform="xhs")
        assert c1.url_hash != c2.url_hash

    def test_default_values(self):
        c = RawComment(content="测试")
        assert c.source == ""
        assert c.platform == "unknown"
        assert c.likes == 0
        assert c.replies == 0
        assert c.id is None


class TestPainPoint:
    """测试 PainPoint 数据模型"""

    def test_create_valid(self):
        p = PainPoint(raw_text="噪音大", dimension="产品质量", emotion_score=3,
                      comment_id=1, specific_scenario="夜间",
                      expectation_gap="期望静音")
        assert p.raw_text == "噪音大"
        assert p.emotion_score == 3

    def test_empty_raw_text_raises(self):
        with pytest.raises(ValueError, match="不能为空"):
            PainPoint(raw_text="", dimension="产品质量", emotion_score=2, comment_id=1)

    def test_empty_dimension_raises(self):
        with pytest.raises(ValueError, match="不能为空"):
            PainPoint(raw_text="噪音", dimension="", emotion_score=2, comment_id=1)

    @pytest.mark.parametrize("score", [0, 4, -1, 100])
    def test_invalid_emotion_score_raises(self, score):
        with pytest.raises(ValueError, match="情绪评分必须为"):
            PainPoint(raw_text="test", dimension="质量", emotion_score=score, comment_id=1)

    @pytest.mark.parametrize("score", [1, 2, 3])
    def test_valid_emotion_scores(self, score):
        p = PainPoint(raw_text="test", dimension="质量", emotion_score=score, comment_id=1)
        assert p.emotion_score == score

    def test_negative_comment_id_raises(self):
        with pytest.raises(ValueError, match="不能为负数"):
            PainPoint(raw_text="test", dimension="质量", emotion_score=2, comment_id=-1)


class TestScoredPainPoint:
    """测试 ScoredPainPoint 数据模型"""

    def test_create_valid(self):
        sp = ScoredPainPoint(dimension="产品质量", pain_description="噪音大",
                             frequency=5, total_likes=100, total_replies=20,
                             avg_emotion=2.5, resonance_score=8.5,
                             confidence=60.0, priority_score=5.1)
        assert sp.dimension == "产品质量"
        assert sp.frequency == 5
        assert sp.priority_score == 5.1

    def test_empty_dimension_raises(self):
        with pytest.raises(ValueError, match="不能为空"):
            ScoredPainPoint(dimension="", pain_description="test")

    def test_zero_frequency_raises(self):
        with pytest.raises(ValueError, match="不能小于1"):
            ScoredPainPoint(dimension="质量", pain_description="test", frequency=0)

    def test_low_emotion_raises(self):
        with pytest.raises(ValueError, match="超出范围"):
            ScoredPainPoint(dimension="质量", pain_description="test", avg_emotion=0.5)

    def test_high_emotion_raises(self):
        with pytest.raises(ValueError, match="超出范围"):
            ScoredPainPoint(dimension="质量", pain_description="test", avg_emotion=3.5)

    def test_sample_quotes_default(self):
        sp = ScoredPainPoint(dimension="质量", pain_description="test")
        assert sp.sample_quotes == []
        assert sp.specific_scenarios == []
