"""
配置管理 — 从 .env 和环境变量加载配置
"""
import os
from pathlib import Path

# 项目根目录
ROOT_DIR = Path(__file__).resolve().parent.parent

# 尝试加载 .env 文件
try:
    from dotenv import load_dotenv
    env_path = ROOT_DIR / ".env"
    if env_path.exists():
        load_dotenv(env_path)
except ImportError:
    pass


class Settings:
    """应用配置，从环境变量读取"""

    # --- AI API ---
    DEEPSEEK_API_KEY: str = os.getenv("DEEPSEEK_API_KEY", "")
    CLAUDE_API_KEY: str = os.getenv("CLAUDE_API_KEY", "")

    # --- AI 模型 ---
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "deepseek").lower()
    DEFAULT_MODEL: str = os.getenv("DEFAULT_MODEL", "deepseek-chat")

    # --- 数据库 ---
    _db_path = os.getenv("DATABASE_PATH", "")
    if _db_path:
        DATABASE_PATH: str = _db_path
    else:
        DATABASE_PATH: str = str(ROOT_DIR / "data" / "painpoint.db")

    # --- 日志 ---
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

    # --- API 端点 ---
    DEEPSEEK_BASE_URL: str = "https://api.deepseek.com"
    CLAUDE_API_URL: str = "https://api.anthropic.com/v1/messages"

    # --- AI 分析参数 ---
    AI_MAX_RETRIES: int = 3
    AI_TIMEOUT: int = 60
    AI_TEMPERATURE: float = 0.1
    AI_MAX_TOKENS: int = 4096
    AI_BATCH_SIZE: int = 50  # 每批分析的评论数

    @property
    def is_deepseek_configured(self) -> bool:
        return bool(self.DEEPSEEK_API_KEY) and self.DEEPSEEK_API_KEY != "sk-your-deepseek-api-key"

    @property
    def is_claude_configured(self) -> bool:
        return bool(self.CLAUDE_API_KEY) and "sk-ant" in self.CLAUDE_API_KEY

    @property
    def is_ai_configured(self) -> bool:
        if self.AI_PROVIDER == "claude":
            return self.is_claude_configured
        return self.is_deepseek_configured


settings = Settings()
