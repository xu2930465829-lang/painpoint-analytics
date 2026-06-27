"""
客户线索跟踪器（CRM Lite）
基于 SQLite 的轻量级客户关系管理。
"""
from typing import List, Optional, Dict
from ..storage.database import Database


class LeadTracker:
    """线索管理器"""

    def __init__(self, db: Optional[Database] = None):
        self.db = db or Database()

    def add_lead(self, company_name: str, contact_channel: str = "",
                 contact_value: str = "", lead_source: str = "",
                 project_id: Optional[int] = None,
                 estimated_value: float = 0.0) -> int:
        """添加新线索"""
        return self.db.create_lead(
            company_name=company_name,
            contact_channel=contact_channel,
            contact_value=contact_value,
            lead_source=lead_source,
            project_id=project_id,
            estimated_value=estimated_value,
        )

    def update_status(self, lead_id: int, status: str, notes: str = "") -> bool:
        """更新线索状态"""
        return self.db.update_lead_status(lead_id, status, notes)

    def list_leads(self, status: Optional[str] = None) -> List[Dict]:
        """列出线索"""
        return self.db.list_leads(status)

    def get_funnel(self) -> Dict[str, int]:
        """获取转化漏斗"""
        return self.db.get_lead_funnel()

    def get_summary(self) -> str:
        """获取线索概况文本"""
        funnel = self.get_funnel()
        all_leads = self.db.list_leads()
        total = len(all_leads)

        if total == 0:
            return "暂无客户线索。使用 `painpoint leads add` 添加。"

        closed = funnel.get("closed", 0)
        negotiating = funnel.get("negotiating", 0)
        new = funnel.get("new", 0)

        total_value = sum(
            l.get("estimated_value", 0) or 0
            for l in all_leads if l.get("status") in ("negotiating", "closed")
        )

        return (
            f"📊 线索概况：共 {total} 条 | "
            f"新线索 {new} | 谈判中 {negotiating} | 已成交 {closed} | "
            f"预估价值 ¥{total_value:,.0f}"
        )
