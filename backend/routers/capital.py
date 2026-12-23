"""
Capital Routes
=============
입출금 내역 관리 API
"""

import logging
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.models.schemas import User
from backend.routers.auth import require_admin as get_current_user

logger = logging.getLogger(__name__)

router = APIRouter()


# Dependency: Get Trading Bot Instance
def get_bot(req: Request):
    return req.app.state.trading_bot


bot_service = Depends(get_bot)
admin_user = Depends(get_current_user)


class DepositRequest(BaseModel):
    """입금 요청"""

    amount: float = Field(gt=0, allow_inf_nan=False)
    note: str | None = ""


class WithdrawalRequest(BaseModel):
    """출금 요청"""

    amount: float = Field(gt=0, allow_inf_nan=False)
    note: str | None = ""


class TransactionResponse(BaseModel):
    """거래 응답"""

    success: bool
    message: str
    transaction_id: int | None = None


class CapitalSummary(BaseModel):
    """자본 요약"""

    total_deposits: float
    total_withdrawals: float
    net_capital: float


@router.post("/deposit", response_model=TransactionResponse)
def add_deposit(
    request: DepositRequest,
    bot=bot_service,
    current_user: User = admin_user,
):
    """입금 기록 추가"""
    try:
        transaction_id = bot.capital.add_deposit(request.amount, request.note)

        return TransactionResponse(
            success=True,
            message=f"{request.amount:,.0f} 원 입금 기록 완료",
            transaction_id=transaction_id,
        )
    except (OSError, sqlite3.Error, ValueError) as e:
        logger.error(f"Failed to add deposit: {e}")
        raise HTTPException(status_code=500, detail="Capital operation failed")


@router.post("/withdrawal", response_model=TransactionResponse)
def add_withdrawal(
    request: WithdrawalRequest,
    bot=bot_service,
    current_user: User = admin_user,
):
    """출금 기록 추가"""
    try:
        transaction_id = bot.capital.add_withdrawal(request.amount, request.note)

        return TransactionResponse(
            success=True,
            message=f"{request.amount:,.0f} 원 출금 기록 완료",
            transaction_id=transaction_id,
        )
    except (OSError, sqlite3.Error, ValueError) as e:
        logger.error(f"Failed to add withdrawal: {e}")
        raise HTTPException(status_code=500, detail="Capital operation failed")


@router.get("/summary", response_model=CapitalSummary)
def get_capital_summary(bot=bot_service, current_user: User = admin_user):
    """자본 요약 조회"""
    try:
        return CapitalSummary(
            total_deposits=bot.capital.get_total_deposits(),
            total_withdrawals=bot.capital.get_total_withdrawals(),
            net_capital=bot.capital.get_net_capital(),
        )
    except (OSError, sqlite3.Error, ValueError) as e:
        logger.error(f"Failed to get capital summary: {e}")
        raise HTTPException(status_code=500, detail="Capital operation failed")


@router.get("/transactions")
def get_transactions(
    limit: int = 100,
    bot=bot_service,
    current_user: User = admin_user,
):
    """로컬 입출금 기록 조회"""
    try:
        return {"success": True, "data": bot.capital.get_all_transactions(limit)}
    except (OSError, sqlite3.Error, ValueError) as e:
        logger.error(f"Failed to get transactions: {e}")
        raise HTTPException(status_code=500, detail="Capital operation failed")


@router.delete("/deposit/{deposit_id}", response_model=TransactionResponse)
def delete_deposit(
    deposit_id: int,
    bot=bot_service,
    current_user: User = admin_user,
):
    """입금 기록 삭제"""
    try:
        success = bot.capital.delete_deposit(deposit_id)

        if success:
            return TransactionResponse(success=True, message="입금 기록 삭제 완료")
        else:
            raise HTTPException(status_code=404, detail="입금 기록을 찾을 수 없습니다")
    except HTTPException:
        raise
    except (OSError, sqlite3.Error, ValueError) as e:
        logger.error(f"Failed to delete deposit: {e}")
        raise HTTPException(status_code=500, detail="Capital operation failed")


@router.delete("/withdrawal/{withdrawal_id}", response_model=TransactionResponse)
def delete_withdrawal(
    withdrawal_id: int,
    bot=bot_service,
    current_user: User = admin_user,
):
    """출금 기록 삭제"""
    try:
        success = bot.capital.delete_withdrawal(withdrawal_id)

        if success:
            return TransactionResponse(success=True, message="출금 기록 삭제 완료")
        else:
            raise HTTPException(status_code=404, detail="출금 기록을 찾을 수 없습니다")
    except HTTPException:
        raise
    except (OSError, sqlite3.Error, ValueError) as e:
        logger.error(f"Failed to delete withdrawal: {e}")
        raise HTTPException(status_code=500, detail="Capital operation failed")
