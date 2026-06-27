"""
pytest 共享夹具
"""
import os
import sys
import tempfile
import json
import pytest

# 确保项目在路径中
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from painpoint_analytics.storage.database import Database
from painpoint_analytics.schema import RawComment, PainPoint, ScoredPainPoint


@pytest.fixture
def temp_db():
    """使用临时文件的数据库（自动清理）"""
    import gc
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    db = Database(db_path=db_path)
    yield db
    # 清理所有 SQLite 相关文件
    del db
    gc.collect()
    for suffix in ["", "-wal", "-shm"]:
        path = db_path + suffix
        try:
            if os.path.exists(path):
                os.unlink(path)
        except PermissionError:
            pass  # Windows 文件锁定，忽略


@pytest.fixture
def sample_comments():
    """示例评论数据"""
    return [
        RawComment(content="用了三天水泵就开始有异响了质量堪忧啊", source="note_001",
                   platform="xhs", likes=45, replies=12),
        RawComment(content="猫根本不喝摆在那吃灰", source="note_001",
                   platform="xhs", likes=38, replies=8),
        RawComment(content="漏水！放在桌子上漏了一滩水", source="note_002",
                   platform="xhs", likes=67, replies=23),
        RawComment(content="水泵噪音太大了晚上放卧室根本睡不着", source="note_004",
                   platform="bilibili", likes=73, replies=26),
        RawComment(content="千万别买漏水漏电吓死人了", source="note_003",
                   platform="xhs", likes=89, replies=34),
        RawComment(content="价格还行但是滤芯三个月就要换一次耗材太贵了", source="note_002",
                   platform="xhs", likes=44, replies=18),
        RawComment(content="清洗太麻烦了死角太多根本刷不干净", source="note_007",
                   platform="bilibili", likes=48, replies=17),
        RawComment(content="客服说这是正常的那为什么别人的不响", source="note_001",
                   platform="xhs", likes=31, replies=7),
    ]


@pytest.fixture
def sample_pain_points():
    """示例痛点数据"""
    return [
        PainPoint(raw_text="水泵异响", dimension="产品质量", emotion_score=3,
                  comment_id=1, specific_scenario="夜间使用",
                  expectation_gap="期望静音但实际噪音大"),
        PainPoint(raw_text="猫不喝", dimension="使用体验", emotion_score=2,
                  comment_id=2, specific_scenario="日常使用",
                  expectation_gap="期望宠物喜欢但不适应"),
        PainPoint(raw_text="漏水", dimension="产品质量", emotion_score=3,
                  comment_id=3, specific_scenario="桌面放置",
                  expectation_gap="期望不漏水但实际漏水"),
    ]


@pytest.fixture
def project_with_data(temp_db, sample_comments):
    """创建项目并导入评论"""
    pid = temp_db.create_project("测试项目", category="pet_water_fountain",
                                  client_name="测试客户")
    temp_db.import_comments(pid, sample_comments)
    return pid, temp_db


@pytest.fixture
def sample_taxonomy_file():
    """临时标签体系文件"""
    data = {
        "test_category": {
            "version": "1.0",
            "dimensions": {
                "产品质量": {
                    "aliases": ["质量", "品质", "漏水"],
                    "sub_dims": ["噪音", "漏水"],
                    "description": "产品质量问题"
                },
                "使用体验": {
                    "aliases": ["体验", "使用", "清洁"],
                    "sub_dims": ["清洗", "操作"],
                    "description": "使用体验问题"
                },
            }
        }
    }
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json",
                                     encoding="utf-8", delete=False) as f:
        json.dump(data, f, ensure_ascii=False)
        path = f.name
    yield path
    if os.path.exists(path):
        os.unlink(path)
