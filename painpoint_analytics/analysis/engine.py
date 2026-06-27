"""
AI 分析引擎 — 调用大模型进行结构化痛点提取

核心能力：
  - 统一接口，支持 DeepSeek / Claude / OpenAI 兼容 API
  - JSON 结构化输出强制
  - 自动重试 + 指数退避
  - 分批处理大评论集
  - 可观测性埋点
"""
import json
import time
import logging
from typing import List, Optional, Dict, Any
from dataclasses import dataclass

import requests

from ..config import settings
from ..schema import RawComment, PainPoint, EMOTION_LABELS

logger = logging.getLogger("painpoint.analysis")


@dataclass
class AnalysisResult:
    """一次 AI 分析的结果"""
    pain_points: List[PainPoint]
    batch_summary: dict
    success: bool
    error: Optional[str] = None
    latency_ms: int = 0


class AnalysisEngine:
    """
    AI 分析引擎

    用法:
        engine = AnalysisEngine(taxonomy=my_taxonomy, provider="deepseek")
        results = engine.analyze_batch(comments, project_id=1)
    """

    def __init__(self, taxonomy=None, provider: str = "deepseek",
                 model: Optional[str] = None):
        self.taxonomy = taxonomy
        self.provider = provider.lower()
        self.model = model or settings.DEFAULT_MODEL
        self.max_retries = settings.AI_MAX_RETRIES
        self.timeout = settings.AI_TIMEOUT
        self.temperature = settings.AI_TEMPERATURE
        self.max_tokens = settings.AI_MAX_TOKENS
        self.metrics = {
            "total_calls": 0,
            "failed_calls": 0,
            "total_tokens": 0,
            "total_latency_ms": 0,
        }

    # ==================== 核心分析接口 ====================

    def analyze_batch(self, comments: List[RawComment],
                      project_id: int,
                      custom_prompt: Optional[str] = None) -> AnalysisResult:
        """
        分析一批评论，返回结构化痛点

        参数:
          comments: 原始评论列表（每批建议 ≤50 条）
          project_id: 项目ID
          custom_prompt: 自定义提示词（可选）

        返回:
          AnalysisResult 包含提取的痛点和统计信息
        """
        if not comments:
            return AnalysisResult(pain_points=[], batch_summary={}, success=True)

        start_time = time.time()
        self.metrics["total_calls"] += 1

        # 准备评论数据
        comment_texts = [
            {"id": c.id, "content": c.content, "likes": c.likes}
            for c in comments
        ]

        # 构建 Prompt
        system_prompt = custom_prompt or self._build_system_prompt()
        user_prompt = self._build_user_prompt(comment_texts)

        # 调用 API（带重试）
        response_data = self._call_api_with_retry(system_prompt, user_prompt)

        latency = int((time.time() - start_time) * 1000)
        self.metrics["total_latency_ms"] += latency

        if response_data is None:
            self.metrics["failed_calls"] += 1
            return AnalysisResult(
                pain_points=[], batch_summary={}, success=False,
                error="API 调用失败（已重试）", latency_ms=latency
            )

        # 解析响应
        try:
            pain_points, summary = self._parse_response(
                response_data, comments, project_id
            )
            return AnalysisResult(
                pain_points=pain_points,
                batch_summary=summary,
                success=True,
                latency_ms=latency,
            )
        except Exception as e:
            self.metrics["failed_calls"] += 1
            logger.error(f"解析 AI 响应失败: {e}")
            return AnalysisResult(
                pain_points=[], batch_summary={}, success=False,
                error=f"解析失败: {str(e)}", latency_ms=latency,
            )

    # ==================== Prompt 构建 ====================

    def _build_system_prompt(self) -> str:
        """构建系统提示词"""
        dims_json = "{}"
        if self.taxonomy:
            dims_json = self.taxonomy.get_dimensions_json()

        return f"""你是一位资深的用户体验研究员和产品分析师，擅长从用户评论中精确识别和分类痛点。

## 核心任务
分析用户评论，提取痛点，并按标准维度归类。

## 痛点维度定义
{dims_json}

## 情绪强度定义
{json.dumps(EMOTION_LABELS, ensure_ascii=False)}

## 分析规则
1. 只提取有实质性内容的痛点（排除"哈哈哈"、"已入"、"不错"等无意义评论）
2. 一条评论可能包含多个痛点，每个单独提取
3. 如果评论完全是正面/无实质内容，pain_points 数组可以为空
4. specific_scenario 填写具体的使用场景（如：通勤路上、睡前、办公室、厨房）
5. expectation_gap 填写用户期望与现实之间的差距（简短概括）
6. 归类到最匹配的维度，如果明显不属于已知维度则归为"其他"

## 输出格式
你必须输出严格的 JSON，不包含任何其他内容。"""

    def _build_user_prompt(self, comments: List[dict]) -> str:
        """构建用户提示词（包含评论数据）"""
        return f"""请分析以下 {len(comments)} 条用户评论，提取其中的痛点。

评论列表：
{json.dumps(comments, ensure_ascii=False)}

请以 JSON 格式输出（严格遵循此结构）：
{{
  "pain_points": [
    {{
      "comment_id": "评论ID（数字）",
      "raw_text": "用户原话（不超过40字）",
      "dimension": "所属维度",
      "emotion_score": 1-3,
      "specific_scenario": "使用场景",
      "expectation_gap": "期望与现实差距"
    }}
  ],
  "summary": {{
    "analyzed_count": 实际分析条数,
    "pain_point_count": 提取的痛点总数,
    "dominant_dimension": "最突出的维度",
    "keywords": ["关键词1", "关键词2"]
  }}
}}"""

    # ==================== API 调用 ====================

    def _call_api_with_retry(self, system_prompt: str,
                             user_prompt: str) -> Optional[dict]:
        """调用 API，带重试和指数退避"""
        last_error = None

        for attempt in range(self.max_retries):
            try:
                if self.provider == "claude":
                    return self._call_claude(system_prompt, user_prompt)
                else:
                    return self._call_deepseek(system_prompt, user_prompt)

            except requests.exceptions.Timeout:
                last_error = "API 超时"
                logger.warning(f"[Attempt {attempt + 1}] API 超时，重试中...")
            except requests.exceptions.ConnectionError:
                last_error = "网络连接失败"
                logger.warning(f"[Attempt {attempt + 1}] 网络错误，重试中...")
            except requests.exceptions.HTTPError as e:
                status = e.response.status_code if e.response else "?"
                last_error = f"HTTP {status}"
                logger.warning(f"[Attempt {attempt + 1}] HTTP 错误 {status}")

                # 4xx 错误不重试（除了 429）
                if e.response and 400 <= e.response.status_code < 500:
                    if e.response.status_code != 429:
                        logger.error(f"API 返回 {status}，停止重试: {e.response.text[:200]}")
                        return None
            except Exception as e:
                last_error = str(e)[:100]
                logger.warning(f"[Attempt {attempt + 1}] 未知错误: {e}")

            if attempt < self.max_retries - 1:
                sleep_time = 2 ** attempt  # 指数退避: 1s, 2s, 4s
                time.sleep(sleep_time)

        logger.error(f"API 调用失败，已重试 {self.max_retries} 次: {last_error}")
        return None

    def _call_deepseek(self, system_prompt: str, user_prompt: str) -> dict:
        """调用 DeepSeek API"""
        if not settings.is_deepseek_configured:
            raise RuntimeError("DeepSeek API Key 未配置")

        headers = {
            "Authorization": f"Bearer {settings.DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "response_format": {"type": "json_object"},
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        resp = requests.post(
            f"{settings.DEEPSEEK_BASE_URL}/chat/completions",
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()

        # 记录 token 用量
        if "usage" in data:
            self.metrics["total_tokens"] += data["usage"].get("total_tokens", 0)

        content = data["choices"][0]["message"]["content"]
        return json.loads(content)

    def _call_claude(self, system_prompt: str, user_prompt: str) -> dict:
        """调用 Claude API"""
        if not settings.is_claude_configured:
            raise RuntimeError("Claude API Key 未配置")

        headers = {
            "x-api-key": settings.CLAUDE_API_KEY,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
        }

        resp = requests.post(
            settings.CLAUDE_API_URL,
            headers=headers,
            json=payload,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()

        # Claude 返回格式不同
        content_text = ""
        for block in data.get("content", []):
            if block.get("type") == "text":
                content_text += block.get("text", "")

        # 尝试从文本中提取 JSON
        return self._extract_json_from_text(content_text)

    # ==================== 响应解析 ====================

    def _parse_response(self, data: dict, comments: List[RawComment],
                        project_id: int) -> tuple:
        """解析 API 响应为 PainPoint 列表"""
        pain_points = []
        summary = data.get("summary", {})

        # 构建 comment_id → RawComment 映射
        comment_map = {c.id: c for c in comments if c.id is not None}

        for item in data.get("pain_points", []):
            try:
                comment_id = int(item.get("comment_id", 0))
                # 验证 comment_id 存在于输入中
                if comment_id not in comment_map:
                    logger.warning(f"comment_id {comment_id} 不在输入评论中，跳过")
                    continue

                pp = PainPoint(
                    raw_text=str(item.get("raw_text", ""))[:40],
                    dimension=str(item.get("dimension", "其他")),
                    emotion_score=int(item.get("emotion_score", 2)),
                    comment_id=comment_id,
                    specific_scenario=str(item.get("specific_scenario", "")),
                    expectation_gap=str(item.get("expectation_gap", "")),
                    project_id=project_id,
                )
                pain_points.append(pp)
            except (ValueError, KeyError) as e:
                logger.warning(f"解析痛点条目失败: {e}, 数据: {item}")
                continue

        return pain_points, summary

    @staticmethod
    def _extract_json_from_text(text: str) -> dict:
        """从文本中提取 JSON（Claude 兼容）"""
        # 尝试直接解析
        text = text.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # 尝试查找 JSON 代码块
        import re
        json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
        if json_match:
            try:
                return json.loads(json_match.group(1))
            except json.JSONDecodeError:
                pass

        # 尝试查找最外层的 {}
        brace_match = re.search(r'\{.*\}', text, re.DOTALL)
        if brace_match:
            try:
                return json.loads(brace_match.group(0))
            except json.JSONDecodeError:
                pass

        raise ValueError(f"无法从文本中提取 JSON: {text[:200]}")

    def get_metrics_report(self) -> dict:
        """获取引擎性能指标"""
        avg_latency = 0
        if self.metrics["total_calls"] > 0:
            avg_latency = self.metrics["total_latency_ms"] // self.metrics["total_calls"]
        return {
            **self.metrics,
            "avg_latency_ms": avg_latency,
            "failure_rate": round(
                self.metrics["failed_calls"] / max(self.metrics["total_calls"], 1) * 100, 1
            ),
        }
