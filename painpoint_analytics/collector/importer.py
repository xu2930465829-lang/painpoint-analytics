"""
数据采集模块 — 从 CSV/Excel 导入评论数据
"""
import csv
import os
from typing import List, Optional
from ..schema import RawComment


def import_from_csv(file_path: str, source: str = "",
                    platform: str = "") -> List[RawComment]:
    """
    从 CSV 文件导入评论

    CSV 必须包含以下列之一：
      - content / 内容 / 评论 / comment
    可选列：
      - likes / 点赞 / 赞
      - replies / 回复
      - source / 来源 / 笔记ID
      - platform / 平台
      - timestamp / 时间 / date

    支持 UTF-8 和 GBK 编码自动检测
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")

    comments = []
    encoding = _detect_encoding(file_path)

    with open(file_path, "r", encoding=encoding) as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError("CSV 文件为空或格式不正确")

        col_map = _build_column_map(reader.fieldnames)

        if "content" not in col_map:
            raise ValueError(
                f"CSV 缺少内容列。找到的列: {reader.fieldnames}。"
                f"需要包含: content/内容/评论/comment"
            )

        for row_num, row in enumerate(reader, start=2):
            content = row.get(col_map["content"], "").strip()
            if not content:
                continue

            try:
                likes = int(row.get(col_map.get("likes", ""), 0) or 0)
            except (ValueError, TypeError):
                likes = 0

            try:
                replies = int(row.get(col_map.get("replies", ""), 0) or 0)
            except (ValueError, TypeError):
                replies = 0

            comment = RawComment(
                content=content,
                source=row.get(col_map.get("source", ""), source or ""),
                platform=row.get(col_map.get("platform", ""), platform or "unknown"),
                likes=likes,
                replies=replies,
                timestamp=row.get(col_map.get("timestamp", ""), ""),
            )
            comments.append(comment)

    return comments


def _detect_encoding(file_path: str) -> str:
    """自动检测文件编码"""
    # 尝试常见编码
    for enc in ["utf-8-sig", "utf-8", "gbk", "gb2312", "utf-16"]:
        try:
            with open(file_path, "r", encoding=enc) as f:
                f.read(1024)
            return enc
        except (UnicodeDecodeError, UnicodeError):
            continue
    return "utf-8"


def _build_column_map(fieldnames: List[str]) -> dict:
    """将多种可能的列名映射到标准列名"""
    mapping = {}
    name_maps = {
        "content": ["content", "内容", "评论", "comment", "评论内容", "文本", "正文"],
        "likes": ["likes", "点赞", "赞", "like", "点赞数", "赞数", "喜欢"],
        "replies": ["replies", "回复", "reply", "回复数", "评论数"],
        "source": ["source", "来源", "笔记id", "笔记ID", "note_id", "id", "帖子ID"],
        "platform": ["platform", "平台", "渠道"],
        "timestamp": ["timestamp", "时间", "日期", "date", "time", "创建时间", "发布时间"],
    }

    for std_name, aliases in name_maps.items():
        for fn in fieldnames:
            fn_clean = fn.strip().lower()
            if fn_clean in [a.lower() for a in aliases]:
                mapping[std_name] = fn
                break

    return mapping
