"""
标签体系管理（Taxonomy）
每个品类维护自己的维度定义、同义词映射、子维度层级。
这是项目最核心的"知识资产"，每做一个项目就迭代一次。
"""
import json
import os
from typing import Dict, List, Optional

DEFAULT_TAXONOMY_PATH = os.path.join(
    os.path.dirname(__file__), "..", "..", "data", "default_taxonomy.json"
)


class Taxonomy:
    """品类标签体系管理器"""

    def __init__(self, category: str = "default", file_path: Optional[str] = None):
        self.category = category
        self.file_path = file_path or DEFAULT_TAXONOMY_PATH
        self.data = self._load()

    def _load(self) -> dict:
        """加载标签体系文件"""
        if os.path.exists(self.file_path):
            with open(self.file_path, "r", encoding="utf-8") as f:
                all_data = json.load(f)
        else:
            all_data = {"default": self._default_taxonomy()}

        # 找到对应品类，找不到就创建
        if self.category not in all_data:
            all_data[self.category] = self._default_taxonomy()
            self._save(all_data)

        return all_data[self.category]

    def _save(self, data: Optional[dict] = None):
        """持久化到文件"""
        target = data or {self.category: self.data}
        if data is None:
            # 读取现有文件，更新当前品类
            if os.path.exists(self.file_path):
                with open(self.file_path, "r", encoding="utf-8") as f:
                    existing = json.load(f)
            else:
                existing = {}
            existing[self.category] = self.data
            target = existing

        os.makedirs(os.path.dirname(self.file_path), exist_ok=True)
        with open(self.file_path, "w", encoding="utf-8") as f:
            json.dump(target, f, ensure_ascii=False, indent=2)

    @staticmethod
    def _default_taxonomy() -> dict:
        """默认标签体系（通用消费品）"""
        return {
            "version": "1.0",
            "dimensions": {
                "产品质量": {
                    "aliases": ["质量", "品质", "做工", "用料", "材质"],
                    "sub_dims": ["工艺", "耐用性", "材质", "功能"],
                    "description": "产品本身的物理质量和可靠性",
                },
                "使用体验": {
                    "aliases": ["体验", "使用", "操作", "便利性"],
                    "sub_dims": ["上手难度", "日常操作", "清洁维护", "收纳"],
                    "description": "用户在实际使用中的体验问题",
                },
                "售后服务": {
                    "aliases": ["售后", "客服", "服务", "退换", "保修"],
                    "sub_dims": ["响应速度", "退货政策", "保修", "维修"],
                    "description": "售后服务和客户支持体验",
                },
                "价格性价比": {
                    "aliases": ["价格", "性价比", "定价", "贵", "值", "不值"],
                    "sub_dims": ["初始价格", "耗材成本", "维护费用"],
                    "description": "价格感知和价值判断",
                },
                "外观设计": {
                    "aliases": ["外观", "颜值", "设计", "颜值", "好看", "颜色", "造型"],
                    "sub_dims": ["造型", "颜色", "尺寸", "包装"],
                    "description": "产品视觉和工业设计",
                },
                "物流交付": {
                    "aliases": ["物流", "快递", "包装", "发货", "配送"],
                    "sub_dims": ["配送速度", "包装保护", "发货准确"],
                    "description": "物流和交付环节的问题",
                },
            },
        }

    # ==================== 维度查询 ====================

    def get_dimensions(self) -> List[str]:
        """获取所有一级维度名"""
        return list(self.data["dimensions"].keys())

    def get_sub_dimensions(self, dimension: str) -> List[str]:
        """获取指定维度的子维度"""
        dim = self.data["dimensions"].get(dimension, {})
        return dim.get("sub_dims", [])

    def get_dimension_description(self, dimension: str) -> str:
        """获取维度描述"""
        dim = self.data["dimensions"].get(dimension, {})
        return dim.get("description", "")

    def match_dimension(self, text: str) -> Optional[str]:
        """
        将文本匹配到最近的维度
        先精确匹配维度名，再匹配别名
        """
        text_lower = text.strip().lower()
        for dim_name, dim_info in self.data["dimensions"].items():
            if dim_name in text:
                return dim_name
            for alias in dim_info.get("aliases", []):
                if alias in text:
                    return dim_name
        return None

    def get_all_aliases(self) -> Dict[str, List[str]]:
        """获取所有维度及其别名（用于构建 Prompt）"""
        result = {}
        for dim_name, dim_info in self.data["dimensions"].items():
            result[dim_name] = dim_info.get("aliases", [])
        return result

    def get_dimensions_json(self) -> str:
        """获取维度信息的 JSON 字符串（用于填充 Prompt）"""
        dims = {}
        for name, info in self.data["dimensions"].items():
            dims[name] = {
                "aliases": info.get("aliases", []),
                "sub_dims": info.get("sub_dims", []),
                "description": info.get("description", ""),
            }
        return json.dumps(dims, ensure_ascii=False)

    # ==================== 标签体系维护 ====================

    def add_dimension(self, name: str, aliases: Optional[List[str]] = None,
                      sub_dims: Optional[List[str]] = None,
                      description: str = "") -> bool:
        """添加新维度"""
        if name in self.data["dimensions"]:
            return False
        self.data["dimensions"][name] = {
            "aliases": aliases or [],
            "sub_dims": sub_dims or [],
            "description": description,
        }
        self.data["version"] = self._bump_version()
        self._save()
        return True

    def update_dimension(self, name: str, **kwargs) -> bool:
        """更新已有维度"""
        if name not in self.data["dimensions"]:
            return False
        for key, value in kwargs.items():
            if key in ("aliases", "sub_dims", "description"):
                self.data["dimensions"][name][key] = value
        self.data["version"] = self._bump_version()
        self._save()
        return True

    def _bump_version(self) -> str:
        """小版本号递增"""
        parts = self.data.get("version", "1.0").split(".")
        try:
            minor = int(parts[-1]) + 1
            return f"{parts[0]}.{minor}"
        except (IndexError, ValueError):
            return "1.1"
