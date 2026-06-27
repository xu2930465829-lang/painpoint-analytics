"""
测试标签体系模块
"""
import json
import os
import tempfile
import pytest
from painpoint_analytics.analysis.taxonomy import Taxonomy

# 基准标签体系数据（每个测试的独立副本）
BASE_TAXONOMY = {
    "test": {
        "version": "1.0",
        "dimensions": {
            "产品质量": {
                "aliases": ["质量", "品质", "做工"],
                "sub_dims": ["噪音", "漏水"],
                "description": "产品本身的物理质量和可靠性",
            },
            "使用体验": {
                "aliases": ["体验", "使用"],
                "sub_dims": ["清洁", "操作"],
                "description": "用户在实际使用中的体验问题",
            },
            "价格性价比": {
                "aliases": ["价格", "性价比", "贵"],
                "sub_dims": [],
                "description": "价格感知和价值判断",
            },
            "售后服务": {
                "aliases": ["售后", "客服"],
                "sub_dims": [],
                "description": "售后服务和客户支持体验",
            },
        },
    }
}


@pytest.fixture
def tax():
    """每个测试获取一个独立的临时标签体系"""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json",
                                     encoding="utf-8", delete=False) as f:
        json.dump(BASE_TAXONOMY, f, ensure_ascii=False)
        tmp_path = f.name
    t = Taxonomy(category="test", file_path=tmp_path)
    yield t
    # 清理
    try:
        os.unlink(tmp_path)
    except (PermissionError, FileNotFoundError):
        pass


class TestTaxonomy:
    """测试标签体系管理器（使用独立临时文件）"""

    def test_init_default(self):
        """使用默认品类初始化"""
        tax = Taxonomy(category="default")
        dims = tax.get_dimensions()
        assert len(dims) > 0
        assert "产品质量" in dims

    def test_get_dimensions(self, tax):
        dims = tax.get_dimensions()
        assert isinstance(dims, list)
        assert all(isinstance(d, str) for d in dims)
        assert len(dims) == 4

    def test_get_sub_dimensions(self, tax):
        sub = tax.get_sub_dimensions("产品质量")
        assert isinstance(sub, list)
        assert len(sub) == 2

    def test_get_sub_dimensions_nonexistent(self, tax):
        sub = tax.get_sub_dimensions("不存在的维度")
        assert sub == []

    def test_get_description(self, tax):
        desc = tax.get_dimension_description("产品质量")
        assert "物理质量" in desc

    def test_get_description_nonexistent(self, tax):
        desc = tax.get_dimension_description("不存在的")
        assert desc == ""

    def test_match_dimension_exact(self, tax):
        assert tax.match_dimension("产品质量") == "产品质量"
        assert tax.match_dimension("使用体验") == "使用体验"

    def test_match_dimension_by_alias(self, tax):
        assert tax.match_dimension("这个产品质量太差了") == "产品质量"
        assert tax.match_dimension("这价格太贵了") == "价格性价比"
        assert tax.match_dimension("客服态度很差") == "售后服务"

    def test_match_dimension_no_match(self, tax):
        assert tax.match_dimension("今天天气真好") is None

    def test_get_all_aliases(self, tax):
        aliases = tax.get_all_aliases()
        assert "产品质量" in aliases
        assert len(aliases["产品质量"]) > 0

    def test_get_dimensions_json(self, tax):
        json_str = tax.get_dimensions_json()
        parsed = json.loads(json_str)
        assert "产品质量" in parsed
        assert "aliases" in parsed["产品质量"]

    def test_add_dimension(self, tax):
        result = tax.add_dimension("新维度", aliases=["新"], sub_dims=["子1"],
                                   description="测试新维度")
        assert result is True
        assert "新维度" in tax.get_dimensions()

    def test_add_duplicate_dimension(self, tax):
        result = tax.add_dimension("产品质量")  # 已存在
        assert result is False

    def test_update_dimension(self, tax):
        result = tax.update_dimension("产品质量", description="新描述")
        assert result is True
        assert tax.get_dimension_description("产品质量") == "新描述"

    def test_update_nonexistent_dimension(self, tax):
        result = tax.update_dimension("不存在的", description="test")
        assert result is False

    def test_bump_version(self, tax):
        old_ver = tax.data.get("version", "1.0")
        tax.add_dimension("另一个维度")
        assert tax.data["version"] != old_ver

    def test_custom_category_file(self):
        """从自定义文件加载"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json",
                                         encoding="utf-8", delete=False) as f:
            json.dump({
                "custom_cat": {
                    "version": "1.0",
                    "dimensions": {
                        "维度A": {"aliases": ["A"], "sub_dims": [], "description": ""},
                        "维度B": {"aliases": ["B"], "sub_dims": [], "description": ""},
                    },
                }
            }, f, ensure_ascii=False)
            tmp_path = f.name

        try:
            tax = Taxonomy(category="custom_cat", file_path=tmp_path)
            assert "维度A" in tax.get_dimensions()
            assert "维度B" in tax.get_dimensions()
        finally:
            try:
                os.unlink(tmp_path)
            except (PermissionError, FileNotFoundError):
                pass
