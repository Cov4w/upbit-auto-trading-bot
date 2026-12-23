from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")
    trading_mode: Literal["paper", "live"] = "paper"
    strategy_version: Literal["stage-a-1"] = "stage-a-1"
    trade_db_path: Path = ROOT / "data/trade_memory.db"
    trade_amount: int = Field(100000, gt=0)
    initial_cash: int = Field(1000000, gt=0)
    upbit_access_key: SecretStr = SecretStr("")
    upbit_secret_key: SecretStr = SecretStr("")
    live_approval: str = ""
    gate_report: Path | None = None
    allow_public_registration: bool = False
    jwt_secret_key: SecretStr = SecretStr("")
    app_env: str = "development"
    origins: str = "http://localhost:7080,http://127.0.0.1:7080,http://localhost:5173,http://localhost:3000"


settings = Settings()
