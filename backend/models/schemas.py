"""
Pydantic Models for API Request/Response
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr


class BotStatus(BaseModel):
    """봇 상태 응답 모델"""

    model_config = ConfigDict(protected_namespaces=())

    lifecycle: str
    trading_mode: str
    regime: str
    halt_state: dict | None
    strategy_version: str
    model_enabled: bool
    api_ok: bool
    is_running: bool
    tickers: list[str]
    use_ai_selection: bool
    recommended_coins: list[dict[str, Any]]
    positions: dict[str, dict[str, Any]]
    model_accuracy: float
    total_trades: int
    win_rate: float
    avg_profit_pct: float
    session_trades: int
    session_win_rate: float
    last_trained: str | None
    total_learning_samples: int
    today_profit: float | None = None
    is_updating_recommendations: bool

    # Configuration
    trade_amount: float | None = None
    target_profit: float | None = None
    stop_loss: float | None = None
    rebuy_threshold: float | None = None
    use_net_profit: bool | None = None
    use_dynamic_target: bool | None = None
    use_dynamic_sizing: bool | None = None


class AccountBalance(BaseModel):
    """계좌 잔액 응답 모델 (원금 대비 수익률 포함)"""

    krw_balance: float
    holdings: list[dict[str, Any]]
    total_value: float
    initial_balance: float | None = None
    profit_amount: float | None = None
    profit_rate: float | None = None
    api_ok: bool


class Trade(BaseModel):
    """거래 내역 모델"""

    model_config = ConfigDict(protected_namespaces=())

    id: int | None
    ticker: str
    timestamp: str
    entry_price: float
    exit_price: float | None
    profit_rate: float | None
    is_profitable: bool | None
    model_confidence: float
    status: str


class TradeHistoryResponse(BaseModel):
    """거래 내역 조회 응답"""

    trades: list[Trade]
    total: int
    page: int
    page_size: int


class CoinRecommendation(BaseModel):
    """코인 추천 모델"""

    ticker: str
    score: float
    confidence: float
    recommendation: bool
    current_price: float | None
    features: dict[str, float]


class RecommendationsResponse(BaseModel):
    """코인 추천 목록 응답"""

    recommendations: list[CoinRecommendation]
    updated_at: str


class StartBotRequest(BaseModel):
    """봇 시작 요청 (옵션)"""

    tickers: list[str] | None = None


class StopBotRequest(BaseModel):
    """봇 중지 요청 (옵션)"""


class UpdateConfigRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    """설정 업데이트 요청"""
    trade_amount: float | None = None
    target_profit: float | None = None
    stop_loss: float | None = None
    rebuy_threshold: float | None = None
    use_net_profit: bool | None = None
    use_dynamic_target: bool | None = None
    use_dynamic_sizing: bool | None = None


class TickerToggleRequest(BaseModel):
    """티커 토글 요청"""

    ticker: str


class WebSocketMessage(BaseModel):
    """WebSocket 메시지 모델"""

    type: str  # "log", "price", "status", "trade"
    data: dict[str, Any]
    timestamp: str


class OHLCVData(BaseModel):
    """OHLCV 차트 데이터"""

    ticker: str
    interval: str
    data: list[dict[str, Any]]


class SuccessResponse(BaseModel):
    """일반 성공 응답"""

    success: bool
    message: str
    data: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    """에러 응답"""

    success: bool = False
    error: str
    detail: str | None = None


# ============================================
# Authentication Schemas
# ============================================


class UserBase(BaseModel):
    """Base user model"""

    username: str
    email: EmailStr
    full_name: str | None = None


class UserCreate(UserBase):
    """User registration request"""

    password: str


class UserLogin(BaseModel):
    """User login request"""

    username: str
    password: str


class User(UserBase):
    """User response model"""

    id: int
    is_active: bool
    is_admin: bool
    created_at: str
    last_login: str | None = None

    model_config = ConfigDict(from_attributes=True)


class Token(BaseModel):
    """JWT token response"""

    access_token: str
    token_type: str


class TokenData(BaseModel):
    """Token payload data"""

    username: str | None = None


class UserWithToken(BaseModel):
    """User data with authentication token"""

    user: User
    token: Token
