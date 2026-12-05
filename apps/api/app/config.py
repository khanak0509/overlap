from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

API_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = API_ROOT.parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(REPO_ROOT / ".env", API_ROOT / ".env"), extra="ignore")

    data_dir: Path = API_ROOT / "data"

    ollama_base_url: str = "http://localhost:11434"
    gen_model: str = "qwen3:8b"
    judge_model: str = "qwen3:8b"
    embed_model: str = "nomic-embed-text"
    num_ctx: int = 8192
    keep_alive: str = "30m"
    ollama_parallel: int = 1
    llm_timeout_s: int = 180

    send_mode: Literal["sandbox", "self"] = "sandbox"
    self_email: str = ""
    sender_name: str = ""
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_starttls: bool = False
    imap_host: str = "imap.gmail.com"
    imap_user: str = ""
    imap_password: str = ""
    reply_poll_seconds: int = 120

    follow_up_days: int = 4
    smtp_probe_enabled: bool = False
    crawler_user_agent: str = "OverlapResearchBot/0.1 (student project; respects robots.txt)"
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @model_validator(mode="after")
    def share_gmail_app_password(self) -> "Settings":
        same_account = self.smtp_user and self.smtp_user.lower() == self.imap_user.lower()
        if same_account and not self.smtp_password and self.imap_password:
            self.smtp_password = self.imap_password
        if same_account and not self.imap_password and self.smtp_password:
            self.imap_password = self.smtp_password
        return self

    @property
    def seed_dir(self) -> Path:
        return self.data_dir / "seed"

    @property
    def private_dir(self) -> Path:
        path = self.data_dir / "private"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def db_path(self) -> Path:
        return self.private_dir / "overlap.db"

    @property
    def checkpoint_path(self) -> Path:
        return self.private_dir / "checkpoints.db"

    @property
    def llm_cache_path(self) -> Path:
        return self.private_dir / "llm_cache.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
