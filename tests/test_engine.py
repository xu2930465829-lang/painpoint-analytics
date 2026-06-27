"""
测试 AI 分析引擎（Mock API 调用）
"""
import json
import pytest
from unittest.mock import patch, MagicMock

from painpoint_analytics.analysis.engine import AnalysisEngine
from painpoint_analytics.analysis.taxonomy import Taxonomy
from painpoint_analytics.schema import RawComment


# 模拟 DeepSeek API 响应
MOCK_API_RESPONSE = {
    "choices": [{
        "message": {
            "content": json.dumps({
                "pain_points": [
                    {
                        "comment_id": 1,
                        "raw_text": "水泵异响严重",
                        "dimension": "产品质量",
                        "emotion_score": 3,
                        "specific_scenario": "夜间使用",
                        "expectation_gap": "期望静音但噪音大"
                    },
                    {
                        "comment_id": 2,
                        "raw_text": "猫不喝水",
                        "dimension": "使用体验",
                        "emotion_score": 2,
                        "specific_scenario": "日常喂养",
                        "expectation_gap": "希望宠物接受"
                    },
                    {
                        "comment_id": 3,
                        "raw_text": "漏水问题",
                        "dimension": "产品质量",
                        "emotion_score": 3,
                        "specific_scenario": "桌面使用",
                        "expectation_gap": "期望密封良好"
                    }
                ],
                "summary": {
                    "analyzed_count": 3,
                    "pain_point_count": 3,
                    "dominant_dimension": "产品质量",
                    "keywords": ["噪音", "漏水", "不喝"]
                }
            })
        }
    }],
    "usage": {
        "total_tokens": 500
    }
}


class TestAnalysisEngine:
    """测试分析引擎"""

    @pytest.fixture
    def engine(self):
        tax = Taxonomy(category="default")
        return AnalysisEngine(taxonomy=tax, provider="deepseek")

    @pytest.fixture
    def sample_comments(self):
        return [
            RawComment(id=1, content="用了三天水泵就开始有异响了", source="n1",
                       platform="xhs", likes=45, replies=12),
            RawComment(id=2, content="猫根本不喝摆在那吃灰", source="n1",
                       platform="xhs", likes=38, replies=8),
            RawComment(id=3, content="漏水！放在桌子上漏了一滩水", source="n2",
                       platform="xhs", likes=67, replies=23),
        ]

    def test_init(self, engine):
        assert engine.provider == "deepseek"
        assert engine.max_retries == 3
        assert engine.metrics["total_calls"] == 0

    @patch("painpoint_analytics.analysis.engine.requests.post")
    def test_analyze_batch_success(self, mock_post, engine, sample_comments):
        """测试批量分析成功"""
        # Mock API 响应
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = MOCK_API_RESPONSE
        mock_post.return_value = mock_resp

        # 通过设置 API Key 来让 is_deepseek_configured 返回 True
        with patch("painpoint_analytics.analysis.engine.settings.DEEPSEEK_API_KEY", "sk-test-key"):
            result = engine.analyze_batch(sample_comments, project_id=1)

        assert result.success is True
        assert len(result.pain_points) == 3
        assert result.batch_summary["pain_point_count"] == 3
        assert result.error is None
        assert result.latency_ms >= 0  # Mock 响应可能为 0ms

        # 验证 API 被调用
        mock_post.assert_called_once()

        # 验证 PainPoint 数据正确
        pp = result.pain_points[0]
        assert pp.dimension == "产品质量"
        assert pp.emotion_score == 3
        assert pp.comment_id == 1
        assert pp.project_id == 1

    @patch("painpoint_analytics.analysis.engine.requests.post")
    def test_analyze_empty_batch(self, mock_post, engine):
        """测试空批次"""
        result = engine.analyze_batch([], project_id=1)
        assert result.success is True
        assert result.pain_points == []
        mock_post.assert_not_called()  # 不应该调用 API

    @patch("painpoint_analytics.analysis.engine.requests.post")
    def test_api_error_retry(self, mock_post, engine, sample_comments):
        """测试 API 错误重试"""
        # 模拟连续失败
        mock_post.side_effect = Exception("Connection Error")

        with patch("painpoint_analytics.analysis.engine.settings.DEEPSEEK_API_KEY", "sk-test-key"):
            result = engine.analyze_batch(sample_comments, project_id=1)

        assert result.success is False
        assert result.pain_points == []
        assert "失败" in (result.error or "")
        # 应该重试了 3 次
        assert mock_post.call_count == engine.max_retries

    @patch("painpoint_analytics.analysis.engine.requests.post")
    def test_api_timeout_retry(self, mock_post, engine, sample_comments):
        """测试超时重试"""
        from requests.exceptions import Timeout
        mock_post.side_effect = Timeout("timeout")

        with patch("painpoint_analytics.analysis.engine.settings.DEEPSEEK_API_KEY", "sk-test-key"):
            result = engine.analyze_batch(sample_comments, project_id=1)

        assert result.success is False
        assert mock_post.call_count == engine.max_retries

    @patch("painpoint_analytics.analysis.engine.requests.post")
    def test_402_error_no_retry(self, mock_post, engine, sample_comments):
        """测试 4xx 错误（非429）不应重试"""
        mock_resp = MagicMock()
        mock_resp.status_code = 402
        mock_resp.text = "insufficient_balance"
        mock_post.return_value = mock_resp

        from requests.exceptions import HTTPError
        mock_resp.raise_for_status.side_effect = HTTPError(response=mock_resp)

        with patch("painpoint_analytics.analysis.engine.settings.DEEPSEEK_API_KEY", "sk-test-key"):
            result = engine.analyze_batch(sample_comments, project_id=1)

        assert result.success is False
        # 4xx 非429 只尝试一次
        assert mock_post.call_count == 1

    @patch("painpoint_analytics.analysis.engine.requests.post")
    def test_malformed_response(self, mock_post, engine, sample_comments):
        """测试畸形响应"""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "不是JSON格式的响应"}}]
        }
        mock_post.return_value = mock_resp

        with patch("painpoint_analytics.analysis.engine.settings.DEEPSEEK_API_KEY", "sk-test-key"):
            result = engine.analyze_batch(sample_comments, project_id=1)

        assert result.success is False
        # 畸形响应会触发重试后返回通用错误
        assert result.error is not None

    def test_metrics_report(self, engine):
        """测试指标报告"""
        metrics = engine.get_metrics_report()
        assert "total_calls" in metrics
        assert "failed_calls" in metrics
        assert "avg_latency_ms" in metrics
        assert "failure_rate" in metrics

    @patch("painpoint_analytics.analysis.engine.requests.post")
    def test_metrics_tracking(self, mock_post, engine, sample_comments):
        """测试指标追踪"""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = MOCK_API_RESPONSE
        mock_post.return_value = mock_resp

        with patch("painpoint_analytics.analysis.engine.settings.DEEPSEEK_API_KEY", "sk-test-key"):
            engine.analyze_batch(sample_comments, project_id=1)

        metrics = engine.get_metrics_report()
        assert metrics["total_calls"] == 1
        assert metrics["failed_calls"] == 0
        assert metrics["total_tokens"] == 500
        assert metrics["avg_latency_ms"] >= 0

    def test_extract_json_from_text(self, engine):
        """测试从文本提取 JSON"""
        text = '{"key": "value"}'
        result = engine._extract_json_from_text(text)
        assert result == {"key": "value"}

    def test_extract_json_from_code_block(self, engine):
        """测试从代码块提取 JSON"""
        text = '```json\n{"key": "value"}\n```'
        result = engine._extract_json_from_text(text)
        assert result == {"key": "value"}

    def test_extract_json_from_text_with_extra(self, engine):
        """测试从包含额外文本的内容中提取 JSON"""
        text = '一些前面的文字{"key": "value"}后面的文字'
        result = engine._extract_json_from_text(text)
        assert result == {"key": "value"}
