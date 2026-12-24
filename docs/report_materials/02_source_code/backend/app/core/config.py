import logging
import secrets
import sys
from pathlib import Path
from typing import List, Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[3]
# 深度学习模块 ml/ 位于项目根目录；后端从 backend/ 启动时需要把根目录加入导入路径。
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

logger = logging.getLogger("eduai.config")


def _load_or_create_jwt_secret() -> str:
    """开发环境缺少 JWT_SECRET 时，生成项目本地随机密钥并持久化。

    生产环境应通过环境变量显式提供密钥，避免依赖本地文件。
    """
    secret_file = DATA_DIR / ".jwt_secret"
    if secret_file.exists():
        secret = secret_file.read_text(encoding="utf-8").strip()
        if secret:
            return secret
    secret = secrets.token_urlsafe(48)
    secret_file.write_text(secret, encoding="utf-8")
    logger.warning("JWT_SECRET not provided, generated local development secret.")
    return secret


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BASE_DIR / ".env"), str(BASE_DIR / "backend" / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "EduAI"
    APP_VERSION: str = "0.1.0"
    API_V1_PREFIX: str = "/api/v1"
    DEBUG: bool = False

    DATABASE_URL: str = "sqlite:///" + str(DATA_DIR / "eduai.db").replace("\\", "/")

    JWT_SECRET: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 12 * 60

    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    @property
    def jwt_secret(self) -> str:
        if self.JWT_SECRET:
            return self.JWT_SECRET
        if not hasattr(self, "_local_secret"):
            object.__setattr__(self, "_local_secret", _load_or_create_jwt_secret())
        return self._local_secret  # type: ignore[attr-defined]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")


settings = Settings()
