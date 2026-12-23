# Upbit Auto Trading Bot 리팩토링 및 수익화 고도화 계획 (v4 — Round 3 블로커 반영 최종안)

> **목표**: 암호화폐 자동매매를 통한 **지속 가능하고 검증된 수익 창출(Sustainable Live Profitability)**
> **검증 이력**:
> - **Round 1**: Gemini v1 작성 → GPT/Codex 코드 실사 및 비판적 리뷰 → Gemini 검증 후 v2 개정
> - **Round 2**: GPT/Codex 정밀 심사(`docs/PLAN_REVIEW_ROUND2.md`) → Gemini 5대 핵심 결정사항 채택 → v3 개정
> - **Round 3**: GPT/Codex 정밀 재검증 → 주문 전송 표식 순서 및 `TRADING_MODE=paper` 실거래 잠금 누락 지적 → **v4 반영**
> - **Round 4**: GPT/Codex 최종 Sign-off (`APPROVED_FOR_IMPLEMENTATION`) 예정

---

## 0. 기본 실행 모드 및 실거래 잠금 정책 (v4 복원·강화)

- **기본값**: `TRADING_MODE=paper` (기본 모의투자 모드).
  - `paper` 모드에서는 업비트 **개인(Private) API 호출 0건**을 보장하며, API 키 없이도 봇 기동·테스트·백테스트가 가능해야 한다.
- **실거래(`TRADING_MODE=live`) 전환 필수 조건 (3가지 동시 충족)**:
  1. 환경변수 `TRADING_MODE=live` 및 유효한 업비트 API 키 명시 설정.
  2. 동일 `strategy_version`에 대한 **OOS 백테스트 관문 + Paper 관문(60일 AND 100건)** 통과 증빙 존재.
  3. 관리자의 명시적 실거래 승인 플래그/승인 기록 확인 (미충족 시 기동 차단).
- **로컬 테스트/빌드 환경**:
  - 백엔드: Python 3.11/3.12 호환 로컬 가상환경(`.venv`, `pytest`·`fastapi`·`pydantic-settings` 설치)에서 전체 `pytest` 실행.
  - 프론트엔드: `frontend/`에서 `npm ci && npm run build` 검증.

---

## 1. Round 2 → v3 핵심 최종 결정 (5대 합의안)

GPT(Codex)의 2라운드 5대 결정 요청에 대해 Gemini 검토 결과 **전 항목 채택**으로 확정합니다:

1. **기본 타임프레임 사전 고정 (`minute60`)**: 업비트 왕복 비용(~20~30bp) 대비 변동성 확보 및 중복 진입 억제를 위해 Stage A는 **1시간봉(`minute60`)**을 사전 고정한다.
2. **Paper 승격 관문 AND 조건 강제**: **60일 이상 AND 100왕복 이상** 동시 충족을 필수로 한다(무거래 통과 원천 차단).
3. **정상 중단(`stop`) 시 관리 전용 상태(`MANAGE_ONLY`)**: 보유 포지션 또는 미결 주문이 있을 때 `stop` 호출 시 신규 진입만 즉시 차단하고 보호 청산·주문 대사를 유지한다(완전 청산·무포지션 시 `STOPPED`).
4. **과거 호가 부족 시 승격 보류 + 호가 기록 수집 선행**: 백테스트에 과거 호가·급락 데이터가 없으면 비용 대체 시나리오임을 명시하고 완전 승격은 보류한다. 실시간 호가 스냅샷 수집 기능을 이번 사이클에 포함한다.
5. **Stage B (ML/Kelly) 구현 연기**: 이번 구현 사이클은 **Stage A (안전·실행·리스크·단일 규칙 전략·포트폴리오 백테스터·인증/프론트 통합)** 완성에 집중하고, Stage B용 **후보 시그널·피처·탈락 사유 로깅**만 저장한다. 기존 UI의 Kelly/ML 재학습/구형 TP 변경은 Stage A에서 비활성(API 변경 시 `409 Conflict`).

---

## 2. Stage A 단일 규칙 전략 (동결 수식 — OOS 최적화 0회)

### 2.1 시간·데이터 정합성 규칙
- 모든 캔들은 **UTC**로 저장하며 **봉 종료시각 ≤ 판단시각 AND 수신시각 ≤ 판단시각**인 확정 봉만 사용한다.
- 업비트 일봉 경계는 **KST 09:00**이다.
- 무체결 구간의 누락된 시간은 행 개수로 압축하지 않고 결측으로 표시하며, 필요 이력이 불완전하면 진입을 건너뛴다.
- 과거 캔들은 200봉씩 과거 방향 페이지네이션으로 조회하되 경계 중복 제거·정렬·공백/수집실패 구분·로컬 캐시를 적용한다.

### 2.2 시장 레짐 필터 (`RegimeDetector`)
- BTC 마지막 확정 일봉 종가 `D` vs 최근 20개 확정 일봉 종가 평균 `SMA20`:
  - `D > SMA20` → `BULL`, `D == SMA20` → `NEUTRAL`, `D < SMA20` → `BEAR`
- **급락 오버라이드**: BTC 최근 5분 수익률 ≤ `-3%`이면 즉시 `BEAR` 우선.
- **규칙**: `BULL` 레짐에서만 신규 진입 허용. `NEUTRAL`/`BEAR`에서는 기존 포지션의 보호 청산만 수행.

### 2.3 유니버스 선정 및 호가 필터 (`CoinSelector`)
- 거래 가능 KRW 현물 중 `BTC`, 거래정지, 유의종목 제외.
- 직전 24시간 실제 거래대금 합계 **100억 원 이상 상위 20개** 추출.
- 호가 품질 필터: `(ask - bid) / mid <= 0.0015` (15bp), 양방향 `mid ± 0.2%` 내 각 호가 잔량 금액 ≥ 예정 주문액의 10배, 호가 신선도 ≤ 2초(초과 시 재조회, 미충족 시 생략).
- 후보 정렬: 상대강도 `RS = 코인 24h 수익률 - BTC 24h 수익률` 내림차순(동점 시 종목코드 오름차순).

### 2.4 진입 규칙 (`signals.py`)
- 조건: 미보유·미예약, `RS > 0`, 방금 확정된 1시간봉 `t`의 종가 `C[t] > max(H[t-24:t])` (직전 24봉 고가 돌파, `t` 제외).
- 추가 지표(RSI, EMA, 눌림목 등) 배제. 시장·봉당 최대 1회 진입, 청산한 봉에서 재진입 금지.
- 실행: 실거래/페이퍼는 신호 후 첫 실행 가능 호가, OHLCV 백테스트는 다음 봉 시가 + 비용 근사(명시 표기).

### 2.5 ATR 리스크·트레일링·청산 규칙
- `TR = max(H - L, |H - prev_C|, |L - prev_C|)`, `A = 마지막 14개 TR의 산술평균` (`A <= 0` 제외).
- 실체결 평단 `P` 기준: 초기 스탑 `S = P - 2A`, `R = 2A`.
- 진입 이후 확정 봉 최고가 `M`(초기 `P`, 진입 전 고가 배제)으로 매 확정 봉마다 `S = max(prev_S, M - 3A)` 갱신.
- `M >= P + R` 도달 시 `S`를 최소 비용 반영 본전가 `P * (1 + buy_fee) / ((1 - sell_fee) * (1 - est_sell_impact))` 이상으로 상향.
- **전량 청산 조건** (선착순 1개 발동, 동시 사유는 단일 매도 의도로 병합, **Stage A 부분 익절 OFF**):
  1. 최우선 매수호가 ≤ 활성 `S`
  2. 첫 체결 후 **48시간** 경과 (시간 손절)
  3. 해당 종목 5분 수익률 ≤ **`-5%`** (종목 급락 방어; BTC 급락만으로 전 종목 일괄 매도 금지)
- 보호 감시는 1분/실시간 호가 경로로 별도 감시. 백테스트에서 봉 내 고저 순서 불명 시 불리한 경로 + 갭 이후 실행가 적용.

### 2.6 포지션 사이징 및 포트폴리오 한도 (`RiskManager`)
- 위험자본 `E` = 봇 귀속 순자산(귀속 현금 + 귀속 보유 코인 시가평가, 예약 이중차감 금지).
- 주문 원금:
  ```text
  notional = floor(min(
      0.005 * E / (2 * A / est_entry + rt_cost_rate),
      0.20 * E,
      0.60 * E - held_and_reserved_exposure,
      available_cash / (1 + buy_fee_rate),
      user_trade_amount_cap
  ))
  ```
- **최대 동시 보유 3종목**, 산출액이 **6,000원 미만이면 주문 생략**(하한선으로 위험 예산을 덮어쓰지 않음).

---

## 3. 주문 멱등성·복구·비상 중단 프로토콜

### 3.1 업비트 주문 계약 및 원장 (`ExecutionEngine` + `UpbitExchange`)
- `POST /v1/orders` 직접 계약 검증 (`pyupbit` helper의 `identifier` 미지원 가정하지 않고 직접 서명/요청 구현 또는 계약 테스트):
  - 매수: `market=KRW-<TICKER>`, `side=bid`, `ord_type=price`, `price=<KRW 문자열>`, `volume` 생략, `identifier=<UUID<=64자>`.
  - 매도: `market=KRW-<TICKER>`, `side=ask`, `ord_type=market`, `volume=<수량 문자열>`, `price` 생략, `identifier=<UUID<=64자>`.
- DB 제약: `UNIQUE(identifier)`, `UNIQUE(account, mode, strategy_version, market, signal_bar, side, intent)`, 열린 포지션당 활성 청산 주문 1개.
- **주문 전송 2단계 커밋 순서 (v4 엄격 고정 — 장애 시 미전송 오판 원천 차단)**:
  1. 단일 writer `BEGIN IMMEDIATE` 트랜잭션에서 Halt·실행 세대·가격 신선도·예약·소유량을 검증하고 `PENDING` + 자금/수량 예약을 커밋한다.
  2. 전송 직전 트랜잭션에서 Halt·실행 세대를 **재검사**하고 **`dispatch_attempted_at`(전송 표식)을 먼저 커밋**한다.
  3. **DB 락을 완전히 해제한 뒤** 네트워크로 `POST /v1/orders`를 전송한다.
  4. 타임아웃·응답 손상·상태 모순 시 **일반 POST 재시도 및 신규 ID 재발주 금지** → `UNKNOWN`으로 기록하고 예약을 유지한다.
- **재시작 시 미확정 주문 전수 대사**:
  - 모든 비종결 주문(`PENDING`, `SUBMITTED`, `PARTIAL`, `UNKNOWN`)을 `uuid` 또는 `identifier`로 조회·대사한다.
  - 전송 표식이 없는 로컬 미전송 `PENDING`만 취소·예약 해제할 수 있으며, 전송 표식이 있는 주문은 **`404` 응답 한 번으로 미접수 판정 금지** — 예약을 유지한 채 지수 백오프+지터로 재조회하고 **60초 내 미해결 시 영속 Halt + 경보** 후 저속 조회·운영자 대사를 지속한다(신규 ID 재발주 금지).
- 상태 전이: `PENDING → SUBMITTED / PARTIAL / FILLED / CANCELED / REJECTED / UNKNOWN`.
  - `cancel`이어도 `executed_volume > 0`이면 체결분을 원장에 반영하고 미체결 예약만 해제.
  - `Decimal` 정밀도로 `(order_uuid, trade_uuid)` 중복 제거 후 `Q = Σvolume`, `F = Σfunds` (없으면 `Σprice*volume`), `VWAP = F/Q`, 누적 `paid_fee` 차액 반영을 단일 트랜잭션으로 처리(멱등성 보장).
- **최소 금액 & Dust 방어**: 거래소 최소 5,000원(내부 버퍼 6,000원). 보호 청산은 5,000~5,999원도 거래소 허용 시 매도. 5,000원 미만 잔량은 `DUST` 상태로 격리(강제 물타기·무한 재시도 금지).

### 3.2 재시작 대사·수동 물량 격리·서킷 브레이커
- 프로세스 간 단일 실행 잠금(파일 락/DB lease) 획득, `threading.Event` 기반 종료(자기 스레드 `join()` 완전 제거, `start`/`stop` 직렬화, 종료 미확인 재시작 시 `409`).
- **수동 보유 코인 절대 불간섭**: 봇 원장(`bot_positions`)에 기록된 봇 귀속 수량만 관리. 거래소 잔고 조회 실패(`None`/예외)와 정상 빈 목록(`[]`)을 엄격히 분리하며, 체결 증거 없이 포지션 자동 삭제 금지. 수량 불일치 시 해당 마켓만 `QUARANTINED` 격리.
- **영속 서킷 브레이커 (`bot_state`)**:
  - 일간 손실 ≥ `3%` / 고점 대비 TWR MDD ≥ `10%` / `5연패` 시 사유·시각을 DB에 먼저 영속화 → 신규 진입 차단 + 활성 매수 취소.
  - MDD는 소유·호가가 확인된 봇 수량만 비상 청산(API 0원 평가 시 청산 금지). 일손실·연패는 `MANAGE_ONLY`로 보호 청산 유지.
  - 재시작 시 Halt 유지, 해제에는 **관리자 명시 해제 + 거래소 대사 성공** 모두 필요.
- **업비트 레이트리밋 예산**: `candle`/`ticker`/`orderbook` 각 10/s, `order` 12/s, `default` 30/s 공유 버킷 + `Remaining-Req` 헤더 적응, `429`/`418` 백오프, 대사·청산 최우선.

---

## 4. 백엔드·프론트엔드·DB 호환성 및 이관

### 4.1 패키지·인증·프론트엔드 통합
- **패키지 통일**: `backend/` 내부 import를 통일(`backend.main:app` 및 `cd backend && uvicorn main:app` 모두 단일 `app.state.trading_bot` 사용)하여 로컬·Docker(`Dockerfile.backend`, `docker-compose.yml`) 싱글톤 분리 방지.
- **인증 및 권한**:
  - `routers/bot.py`, `routers/data.py`, `routers/capital.py`의 `Depends(get_current_user)` 버그 수정.
  - `/api/bot/status` 포함 전 보호 엔드포인트 인증 적용, 공용 봇 제어/설정/입출금은 `admin` 전용(`401` 미인증 / `403` 무권한).
  - `/api/auth/register` 기본 차단(`ALLOW_PUBLIC_REGISTRATION=false` → `403`), 관리자 생성은 `create_admin.py` CLI(비밀번호 입력 숨김) 유지.
  - `JWT_SECRET_KEY` 환경변수화(미설정 시 안전한 개발 기본값 경고 또는 프로덕션 실패).
- **프론트엔드(`frontend/src/`) 통합**:
  - `api/client.ts`에 요청별 `Authorization: Bearer` 인터셉터 주입(전역 `axios.defaults` 의존 제거), `401` 만료 시 WS/타이머 종료 + 토큰/React Query 캐시 삭제, `403`/`409`/`422` 오류 정규화.
  - `AuthContext.tsx`, `Login.tsx`, `ProtectedRoute.tsx`: 가입 탭/링크 기본 숨김, `/me` 세션 검증 유지.
  - `WebSocket(/ws/live, /ws/logs)`: 연결 후 첫 프레임으로 `{type: "auth", token}` 제출(5초 타임아웃, URL·로그 토큰 노출 금지), `4401`/`4403` 시 무한 재접속 중단, 연결별 동기 REST 가격 조회 제거.
  - `Dashboard.tsx`, `TradingSettings.tsx`, `ControlPanel.tsx`, `StatusCard.tsx`, `CurrentPositions.tsx`, `TradeHistory.tsx`, `RecommendationsList.tsx`, `ModelPerformance.tsx`:
    - 기존 성공 응답 스키마 하위 호환 유지 + `trading_mode`, `regime`, `halt_state`, `strategy_version`, `model_enabled`, `api_ok` 확장.
    - Stage A 비활성 설정(Kelly, 재학습 등) UI 비활성화 및 비활성 필드 일괄 전송 방지.
    - `ModelPerformance.tsx` 차트를 신규 `/api/data/equity` 시계열 API로 교체.

### 4.2 SQLite 단일 저장소 및 무손실 이관
- 표준 경로: `PROJECT_ROOT/data/trade_memory.db` (환경변수 `TRADE_DB_PATH`로 오버라이드 가능, Docker `/app/data` 일치).
- `core/data/migrate.py`: 봇 중지 상태에서 기존 DB(`backend/data/trade_memory.db`, `data/trade_memory.db`) 읽기 전용 스냅샷 백업 후 임시 DB에 버전별 마이그레이션(`orders`, `fills`, `bot_positions`, `trades`, `bot_state`, `equity_snapshots`, `candidate_signals`, `orderbook_snapshots`, `schema_migrations`, `import_map`) → 무결성 검증 후 원자적 교체.
- 기존 `trades` 행은 `legacy`로 보존하고 기존 `open` 행은 `legacy_unverified`로 분리해 자동 매도·승격 통계에서 제외. `clean_db.py`가 새 원장을 실수로 초기화하지 않도록 보호.

---

## 5. 포트폴리오 백테스터 및 객관적 승격 관문

- **동기화 타임스탬프 포트폴리오 시뮬레이션 (`core/backtest/engine.py`)**:
  - 현금 경쟁, 최대 3종목, 다음 봉 시가 + 편도 5bp 수수료 + 편도 10bp 슬리피지 기본 & 2배 비용 스트레스 테스트.
  - 매 시점 `E = 귀속현금(잠금포함) + Σ귀속수량 × 평가매수호가`, 외부 현금흐름 보정 TWR 지수 기반 **MDD**, KST 자정 일간 수익률(무거래일 포함) 기반 **연율화 Sharpe (`√365 × mean / std`)**.
  - `run_backtest.py` 및 `/api/bot/backtest/run`의 200일 제한·거래이력 역선택 제거(실계정 API 호출 0).
- **승격 관문 (`core/backtest/gates.py`)**:
  - OOS Walk-Forward: ≥ 12개월, ≥ 4개 분기 OOS, ≥ 200 완결 왕복, 순 PF ≥ 1.20, 순기대값 > 0, 연율 Sharpe > 1.0, MDD < 15%, 순수익 > 0, 2x 비용 스트레스 순수익 > 0 (과거 호가 결측 시 `HOLD_MISSING_ORDERBOOK` 판정).
  - Paper Trading: **≥ 60일 AND ≥ 100 완결 왕복**, 순 PF ≥ 1.20, 순기대값 > 0, MDD < 15%, 재생 대비 열화 ≤ 10bp, 평균 편도 체결비용 ≤ 10bp, 중복·미해결 주문 0건.

---

## 6. 구현 범위 (Phase 1~4) 및 필수 검증 테스트

- **Phase 1 (안전 기반 & 인증/프론트 통합)**: `backend/config.py`, `requirements.txt`, `main.py`, `create_admin.py`, `core/{auth,database,capital_manager}.py`, `core/data/{repository,migrate}.py`, `core/exchange/{base,upbit,paper}.py`, `routers/{auth,bot,data,capital,websocket}.py`, `models/schemas.py`, `frontend/src/{api/client.ts,contexts/AuthContext.tsx,pages/Login.tsx,pages/Dashboard.tsx,components/*}`, `Dockerfile.backend`, `docker-compose.yml`, `nginx.conf`
  - 테스트: `test_auth_contract.py`, `test_ws_auth.py`, `test_migration.py`, `test_exchange.py`
- **Phase 2 (실행·리스크·라이프사이클 안전)**: `core/execution/engine.py`, `core/risk/risk_manager.py`, `core/trading_bot.py`
  - 테스트: `test_execution.py`, `test_lifecycle.py`, `test_risk.py`
- **Phase 3 (Stage A 전략·데이터·유니버스)**: `core/data/{market_data,features}.py`, `core/strategy/{regime,signals,selector}.py`, 레거시 모듈 호환 어댑터
  - 테스트: `test_market_data.py`, `test_signals.py`, `test_stage_a.py`
- **Phase 4 (포트폴리오 백테스터·승격 판정·UI 차트)**: `core/backtest/{engine,metrics,gates}.py`, `core/backtester.py`(호환), `run_backtest.py`, `components/ModelPerformance.tsx`
  - 테스트: `test_portfolio.py`, `test_replay.py`, `test_gates.py`, `test_cli_api.py` + `frontend` `npm run build` 통과
