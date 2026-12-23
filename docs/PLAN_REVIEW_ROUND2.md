# 2라운드 정밀 심사 — v2 구현 전 결정안

**판정은 조건부 채택이다.** 안전장치의 방향에는 동의한다. 실거래 승인은 보류한다. 아래 수치는 3라운드에서 사전 등록할 후보값이다. 앱 변경, 실주문, 시세 표본 수집, 백테스트 실행은 하지 않았다. 줄 번호는 검토 시점 파일 기준이다.

## 1. 1라운드 반영 감사

| 항목 | v2 줄 | 판정과 구현 조건 |
|---|---:|---|
| 자기 join과 중복 실행 | 11–13,127 | 반영. 기존 core/trading_bot.py 210–218,281–334는 5초 join보다 sleep이 길다. 실행별 Event, start/stop 직렬화, 외부 감독자만 join, 타이머·추천까지 종료 확인 전 재시작 409. 프로세스 간 동일 계정 실행 잠금도 필요하다. |
| 수동 보유 | 14–15,49,125 | 부분 반영. 350–395의 자동 편입과 949–964의 전체 가용 수량 덮어쓰기를 함께 제거한다. 같은 종목에 수동분이 섞이면 태그만으로 소유권을 증명할 수 없다. 전용 포켓을 권장하고 불일치 시 해당 시장을 격리한다. |
| 장애 시 삭제 | 16–17,123 | 부분 반영. core/exchange_manager.py 163–165,253–278은 실패를 0·빈 목록·불완전 목록으로 반환하며 locked도 빠진다. 410–431,965–968에서 지우는 대상은 메모리다. DB open은 남는다. 정상 빈 응답도 체결 증거 없이 삭제하지 않는다. |
| 주문과 Halt | 50–53,125–127 | 부분 반영. 응답 유실, 취소와 체결 공존, 미확정 예약 및 해제 권한이 빠졌다. 3절 적용. |
| 인증과 통합 | 25–31,113,121 | 부분 반영. client.ts 단독 변경으로는 가입·로그아웃·WS 재접속·권한·관리자 초기화를 처리할 수 없다. 4절 적용. |
| Equity와 Sharpe | 37–40,107,133 | 계산 방향 반영. core/backtester.py 294–295,336–337,415–424의 현금·거래 수익률 대신 2절 기준을 쓴다. API와 CLI의 별도 200일 제한도 제거한다. |
| 승격 관문 | 63–75,126–131,146 | 수정 필요. 75행의 OR은 60일 무거래도 통과시킨다. 기간과 거래 수를 모두 요구하고 최초 실주문 전부터 적용한다. Stage B 구현은 별도 사이클로 분리한다. |

진단 정정도 필요하다. 22행의 일일 손실 중단은 현재 구현 확인 전까지 신규 요구사항으로 분류한다. 35행의 Kelly 상시 25%는 과장이다. 기본은 OFF이고 30건 미만은 고정액이다. 실제 문제는 0 Kelly나 설정 상한보다 6,002원 하한이 우선할 수 있다는 점이다(core/trading_bot.py 98,671–716). 위험 예산 미달은 주문 생략으로 처리한다.

## 2. Stage A 단일 전략과 승격 판정

### 시간축 선택

**minute60을 기본 가설로 고정한다.** 365일에 종목당 8,760회 판단하며 15분은 35,040회다. 200회 왕복은 하루 0.548회, 20종목 상시 적격을 가정하면 종목당 하루 0.0274회다. 실제 적격 시간·중복 신호·보유 제한 때문에 목표 달성은 미확정이다. 15분은 관측 기회가 많지만 같은 추세에서 반복 신호가 발생한다. 독립 증거가 네 배가 되지는 않는다. 편도 수수료 5bp와 체결 비용 5–10bp 가정에서 왕복 약 20–30bp다. 시간당 변동폭이 더 클 가능성을 우선 시험한다. 봉 길이만으로 순수익 우위를 확정할 수 없다.

개발 구간에서만 15분 대안을 같은 24시간 돌파·48시간 보유·14시간 ATR(56봉)으로 비교한다. 신호→적격→주문→완결 수, 회전율, 비용/매출총이익, 종목·월별 집중도를 함께 기록한다. 1시간 표본 부족 시 사전 지정한 추가 기간을 확보하고 미달은 판정 보류로 둔다. 최종 OOS를 보고 봉이나 임계값을 바꾸면 새 검증 기간을 요구한다.

### 동결할 수식

1. UTC로 저장하고 봉 종료시각과 실제 수신시각이 모두 판단시각 이하인 데이터만 쓴다. 일봉 경계는 KST 09시다. t는 방금 닫힌 1시간봉이다. [분봉 명세](https://docs.upbit.com/kr/reference/list-candles-minutes)에 따라 무체결 구간을 확인하고 누락된 시간은 행 개수로 압축하지 않는다. 필요한 이력이 불완전하면 진입을 건너뛴다. 200개씩 과거 방향으로 조회하고 경계 중복 제거, 정렬, 공백과 수집 실패 구분, 원본 버전 보존을 수행한다.
2. BTC 마지막 확정 일봉 종가 D가 최근 20개 확정 일봉 평균보다 크면 Bull, 같으면 Neutral, 작으면 Bear다. BTC 최근 5분 수익률 ≤ −3%이면 Bear가 우선한다. Bull만 신규 진입하며 나머지는 기존 보호 주문만 관리한다.
3. 당시 거래 가능 KRW 현물 중 BTC·거래정지·유의 종목을 제외한다. 직전 24시간 실제 체결대금 합계 100억원 이상 상위 20개에서 (ask−bid)/mid ≤ 0.0015, 양방향 mid ±0.2% 내 각 호가 잔량 금액 ≥ 예정 주문액의 10배를 요구한다. 호가 2초 초과 시 재조회 후 미충족은 생략한다. 같은 시각 후보는 24시간 수익률에서 BTC 수익률을 뺀 RS 내림차순, 동점은 종목코드순이다.
4. 미보유·미예약이고 RS > 0, C[t] > max(H[t−24:t])이면 매수 후보로 한다. 우변은 직전 24개이며 t를 제외한다. 눌림목·RSI·추가 EMA 조건은 없다. 시장·봉당 최대 1회, 청산한 봉에는 재진입하지 않는다. 신호 후 첫 실행 가능 호가에서 매수한다. 과거 OHLCV만 있으면 다음 봉 시가에 비용을 반영한 근사로 표시한다.
5. TR=max(H−L, |H−이전종가|, |L−이전종가|), A=신호까지 마지막 14개 TR의 산술평균이다. A≤0은 제외한다. 실체결 평단 P에 대해 최초 스탑 S=P−2A, R=2A다. 진입 이후 확정 봉 최고가 M(초기 P)로 S=max(이전 S,M−3A)로 갱신하고 M≥P+R이면 S를 최소 P×(1+매수수수료율)/[(1−매도수수료율)(1−예상 매도충격률)]까지 올린다. 진입 전 고가는 배제한다. 본전 체결 보장은 없다.
6. 최우선 매수호가 ≤ 활성 S, 첫 체결 후 48시간 경과, 종목 5분 수익률 ≤ −5% 중 먼저 발생한 조건에 전량 매도한다. BTC 급락만으로 모든 종목을 일괄 매도하지 않는다. 보호는 실시간 호가·1분 자료로 별도 감시한다. 같은 봉의 새 고가로 과거 저가에 청산할 수 없다. 순서 불명 시 불리한 경로와 갭 이후 실행가를 적용한다. 동시 사유는 하나의 매도 의도로 합친다.
7. 위험자본 E는 봇 귀속 순자산이다. 주문 원금은 min(0.005E/(2A/예상진입가+왕복비용률), 0.20E, 0.60E−보유·예약노출, 가용 현금/(1+매수수수료율), 사용자 설정 상한)으로 내림한다. 최대 3종목, 6천원 미만 생략, 매도 가능성도 보수적으로 점검한다. 갭 손실은 예산을 넘을 수 있다.

주요 신호·청산 상수는 7개다(20일, 24시간 공통, 14봉, 2ATR, 3ATR, 1R, 48시간). 별도 급락 3개(5분, −3%, −5%), 유동성 6개(100억원, 20개, 15bp, 20bp, 10배, 2초)와 위험 한도도 결과에 영향을 준다. 사전 고정하며 OOS 최적화 횟수는 0회다.

### 객관적 통과 조건

- 당시 상장·폐지 이력과 당시 유니버스를 재구성한다. 현재 추천·거래 이력에서 역선택하지 않는다. 과거 호가·급락 자료가 없으면 비용 대체 시나리오임을 표시하고 해당 필터가 검증됐다고 보고하지 않는다. 시점별 호가 기록을 지금부터 수집하는 기능을 우선한다. 동일 경로를 재현할 자료가 부족하면 완전 승격은 보류한다.
- 워밍업 제외 연속 12개월 이상, 분기별 순차 OOS 최소 4개, 중복 없는 완결 왕복 ≥200건이다. 경계의 보유·자본은 이월하고 부분체결은 한 거래로 합친다. 순 PF=양의 순손익 합/손실 절댓값 합 ≥1.20, 거래당 순기대값 >0, 연율 Sharpe >1, MDD <15%, 순수익 >0을 모두 요구한다. 분모 0은 판정 보류다. 7일 블록으로 포트폴리오 일수익을 재표집한 95% 구간 하단도 0 초과를 권고한다. 현금·BTC 보유·동일 노출 BTC와 월별 성과를 병기한다.
- 매 시점 E=귀속 현금(잠금 포함)+Σ 귀속 수량(잠금 포함)×평가 매수호가다. 예약을 이중 차감하지 않는다. 외부 현금흐름 전후로 기간을 나누어 수익률을 연결한 지수 I에서 MDD=max(1−I/running_peak(I))를 계산한다. KST 자정 일수익(무거래일 포함), 무위험 0, 표본표준편차로 Sharpe=√365×평균/표준편차다. 편도 5+10bp 기본과 2배 비용으로 각각 재실행해 스트레스 순이익도 양수여야 한다. 실호가 VWAP에 이미 반영한 스프레드·충격은 중복 차감하지 않는다.
- 같은 버전으로 Paper ≥60일 **그리고** ≥100왕복, 순 PF ≥1.2, 순기대값 >0, MDD <15%, 동기간 재생 대비 거래당 순수익률 평균 열화 ≤10bp, 편도 평균 체결비용 ≤10bp, 중복·미해결 주문 0건을 요구한다. 연 200건 속도라면 100건까지 약 183일이 걸린다. 페이퍼는 실체결 검증에 한계가 있어 통과 후에도 관리자 승인 소액 단계에서만 실제 비용을 확인한다.
- Stage B는 별도 데이터로 A 대비 비용 후 개선을 입증한다. ML과 Kelly를 한 번에 켜지 않는다. 50건은 Kelly 신뢰성의 근거로 부족하다. ML 후보 전체와 탈락 사유만 지금 저장한다.

## 3. 주문·복구 프로토콜

### 전송과 원장

- [주문 생성](https://docs.upbit.com/kr/reference/new-order) 기준 JSON 공통 필드는 market=KRW-종목, identifier=신규 UUID 문자열이다. 매수는 side=bid, ord_type=price, price=원화 주문총액 문자열, volume 생략이다. 매도는 side=ask, ord_type=market, volume=코인 수량 문자열, price 생략이다. 매수 price를 평단으로 읽지 않는다. [주문 가능 정보](https://docs.upbit.com/kr/reference/available-order-information)에서 수수료·주문 가능 상태·최소 금액·가용액을 검사한다. 고정 pyupbit 0.2.35의 helper가 identifier를 지원한다고 전제하지 말고 직렬화된 요청과 조회를 계약 테스트한다.
- 서버 identifier는 계정 내 고유하며 최대 64자이고 재사용할 수 없다. 로컬에서도 UNIQUE(identifier), UNIQUE(계정,모드,전략버전,시장,신호봉,방향,의도), 열린 포지션당 활성 청산 1개를 강제한다. 청산 의도는 사유별로 나누지 않는다. 잔량 재주문은 이전 주문 종결 확인 후 별도 순번으로 연결한다.
- 단일 writer의 BEGIN IMMEDIATE에서 Halt·실행 세대·가격 신선도·예약·소유량을 확인하고 PENDING과 예약을 커밋한다. 네트워크 동안 DB 락을 잡지 않는다. 전송 직전 중단 검사를 직렬화하고 전송 시도 표식을 커밋한다. 응답 전송 여부가 불명확한 구간은 반드시 조회로 복구한다. 일반 POST 자동 재시도는 금지한다.

| 관측 | 다음 상태와 회계 |
|---|---|
| 생성 성공 또는 조회에서 wait/watch | UUID 연결 후 SUBMITTED. 체결이 있으면 PARTIAL. 예약 유지 |
| 명백한 미접수 거절 | REJECTED와 원인 저장, 예약 해제. identifier 충돌은 조회 대상 |
| 타임아웃·응답 손상·상태 모순 | UNKNOWN, 예약 유지, 중복 주문 차단 |
| done | 체결 수량과 거래별 합계 일치 후 FILLED. 0체결·불일치는 재조회 |
| cancel | CANCELED로 종결하되 executed_volume>0이면 이미 체결한 양을 원장에 남긴다. 미체결 예약만 해제 |

[개별 주문 조회](https://docs.upbit.com/kr/reference/get-order) 결과의 trades 각 건을 (주문 UUID, 체결 UUID)로 중복 제거한다. Decimal로 Q=Σvolume, F=Σfunds(없을 때 Σprice×volume), VWAP=F/Q(Q>0)와 누적 paid_fee를 저장한다. 매수 원가 F+fee, 매도 회수 F−fee, 실현손익은 매도분의 이동평균 원가를 차감한다. 누적 수수료 차액만 반영하고 종결 후 지연 보정도 감사 기록으로 남긴다. 수량·수수료 역행이나 체결 누락은 격리한다. 체결·수수료·포지션·예약·상태를 한 트랜잭션에서 반영한다. 예컨대 1개×10,000원과 2개×11,000원, 수수료 16원이면 평단 10,666.666…원, 원가 32,016원이다. 같은 응답을 두 번 처리해도 동일해야 한다.

### 재시작과 비상 동작

1. 단일 실행 잠금을 획득하고 신규 진입을 닫은 채 모드·계정·영속 Halt·고점·일초 기준·연패·트레일 고점·미결 예약을 복원한다. 실거래 승인과 전략 버전이 일치하지 않으면 자동 재개하지 않는다.
2. PENDING/SUBMITTED/PARTIAL/UNKNOWN 전부를 UUID 또는 identifier로 조회한다. 전송 표식 없는 로컬 미전송 건은 중단 처리해 예약을 해제한다. 그 밖의 404 한 번으로 미접수를 판정하지 않는다. 지수 백오프와 지터로 재조회하고 60초 미해결 시 영속 Halt·경보 후 저속 조회와 운영자 대사를 계속한다. 신규 ID 재발주는 금지한다.
3. 미체결·최근 종결 주문, 가용+잠금 잔고, 체결 원장을 대사한다. 정상 빈 목록·수동 거래·수량 부족·가격 누락도 임의로 매도 처리하지 않는다. 확인된 봇 잔량에서 미체결 매도 예약을 빼고 가용 수량과 비교한다. 소유권 불명 시 격리한다. 동일 계정 수동 물량이 섞이면 관측 불가능한 상쇄 거래도 있어 전용 포켓 분리가 가장 안전하다.
4. 일간 손실 ≥3%, 고점 대비 하락 ≥10%, 5연패 중 하나면 사유·시각을 먼저 영속화하고 진입을 중단한다. 활성 매수 취소와 늦게 도착한 체결 대사를 수행한다. MDD는 소유·호가가 확인된 수량만 비상 청산하고 일손실·연패는 보호 청산을 유지한다. 정상 stop도 보유·미결이 있으면 진입 중단 후 관리 전용 상태를 표시한다. 종료 시 미결 상태와 경보를 남긴다. API 장애로 추정한 0원 평가에 청산하지 않는다. DB 기록 실패 시 진입을 즉시 닫고 재기동 대사를 강제한다. 관리자 명시 해제와 대사 성공이 모두 필요하며 기준 재설정은 별도 감사 이벤트로 기록한다.

[요청 제한](https://docs.upbit.com/kr/reference/rate-limits)은 시세 candle/ticker/orderbook 각각 IP당 초당 10회, [주문 생성](https://docs.upbit.com/kr/reference/new-order)은 포켓당 order 12회, 조회는 default 30회 기준이다. 그룹별 공유 예산을 두고 Remaining-Req에 맞춰 조절한다. 429는 해당 그룹 대기, 418은 차단 기간 준수, 주문 대사·청산을 과거 조회보다 우선한다. UI마다 호가를 새로 호출하지 않는다.

[KRW 최소 금액과 호가](https://docs.upbit.com/kr/docs/krw-market-info)상 5천원은 거래소 기준이며 6천원은 내부 여유분이다. 지정가에 가격 구간별 호가 단위를 적용한다. 시장가 매수 총액에 지정가 단위를 강제하지 않는다. **Stage A 부분 익절 OFF**다. 후속 분할은 수량 내림 후 매도분과 잔여분을 보수적 매수호가 깊이로 각각 평가해 둘 다 ≥6천원일 때 허용한다. 6,000+6,000은 허용, 6,000+5,999는 분할 거절이다. 선택적 익절은 생략하고 보호 청산은 전량으로 재평가한다. 5,000~5,999원도 거래소 허용 시 보호 매도한다. 5천원 미만은 DUST에 남겨 평가·경보·재검사하며 강제 물타기와 무한 재시도를 금지한다. 부분체결 후에도 다시 검사한다.

## 4. 호환성 및 이관

아래 경로에서 서버 파일은 backend/, 클라이언트는 frontend/src/ 기준이다. 기존 성공 응답 모양을 고정하고 권한·금지된 기능은 명시적으로 실패시킨다.

| 계약과 근거 | v3 조치 |
|---|---|
| main.py 44–68,97–104,122–163, routers/{bot:29,data:32,capital:21,websocket:69}, Dockerfile.backend 33 | backend.main:app과 최상위 main·routers import 혼용은 시작 실패 또는 별도 singleton 위험이다. 패키지 경로 통일, lifespan app.state에 봇 주입, 로컬·Docker 실행 명령 동시 검증. health가 learner.model을 직접 참조하지 않게 하고 공개 응답은 최소화한다. CORS와 WS Origin은 배포 주소 허용목록으로 맞춘다. |
| routers/auth.py 30–66,120–236, core/database.py 31–67, create_admin.py 47–72, contexts/AuthContext.tsx 4,34–111, pages/Login.tsx 14–58,122–131 | 기존 관리자 CLI를 유지하고 비밀번호 입력을 숨긴다. 첫 가입 자동 승격 금지. 가입 기본 403과 탭·링크 숨김. /login은 FormData로 boundary 자동 생성, /login/json은 JSON, 응답은 user와 token.access_token 유지. /me로 저장 세션 확인 후 ProtectedRoute 표시. /verify 유지. 기존 키 교체 시 재로그인한다. |
| api/client.ts 8–37, AuthContext 43,65,91,99, App.tsx, components/ProtectedRoute.tsx | VITE_API_URL 또는 동일 출처 프록시를 공통 사용한다. 전역 axios.defaults 의존 제거. 요청마다 현재 토큰을 API 인스턴스에만 주입한다. 로그인 실패와 만료 401 구분, 만료·로그아웃 시 WS/타이머 종료, 저장 토큰·사용자와 React Query 캐시 삭제, 재시도 차단. 403은 권한 안내. main.py의 error와 Login의 detail 불일치 및 422 배열 처리, 내부 예외 문자열 노출 제거. |
| routers/bot.py 35–119,144–203,231–329, routers/data.py 24–39, routers/capital.py 53–201 | status에도 인증 적용. 기존 공개 가입자가 있으므로 공용 계정 정보와 조작은 기본 admin 전용, 승인된 조회 역할은 별도 도입. 미인증 401, 무권한 403. start의 빈 본문·선택 tickers, stop, update-recommendations, config, ticker/toggle의 success/message/data 및 active_tickers 유지. start로 Halt 해제 금지. capital 입출금·삭제는 관리자 및 감사 기록, summary/transactions 보호. HTTPException을 500으로 덮지 않는다. |
| models/schemas.py 9–47,89–108, core/trading_bot.py 1350–1378, pages/Dashboard.tsx 31–97, components/{TradingSettings:39–69,ControlPanel:51,StatusCard:30–63} | status와 balance는 직접 객체다. positions 맵, tickers, recommended_coins, session·학습·설정 필드를 유지하고 mode 표시용 trading_mode, regime, halt_state, strategy_version, model_enabled, api_ok를 명시한다. win_rate·avg_profit_pct·잔액 profit_rate는 % 단위, accuracy는 비율이다. 상태 미확인 시 시작 금지. 설정 %↔소수 변환 유지, 범위·유한값 검증 및 원자적 교체. Stage A에서 Kelly·재학습·구형 TP 등은 UI 비활성, 금지 변경은 409. UI가 비활성 필드를 일괄 전송하지 않게 한다. |
| routers/data.py 55–121,136–168,176–226,248–285, models/schemas.py 50–86, components/{CurrentPositions:13–57,TradeHistory:16–64,RecommendationsList:23–79} | positions만 data.positions 배열과 total_positions로 감싼다. profit_pct는 %, 거래 profit_rate는 소수다. 시각은 오프셋 포함 ISO. history의 page/page_size/status와 trades,total 유지. 직접 SQL을 모드별 저장소로 대체한다. recommendations와 updated_at, score(0–100), confidence(0–1), current_price, features.rsi 보존. ML 비활성은 명시 플래그와 표시 생략으로 처리한다. 누락 가격·RSI·confidence는 숫자 변환과 toFixed 전 검사한다. 빈 추천 GET에서 동기 재계산하지 않는다. statistics와 ohlcv의 기본 day 및 ticker,interval,data 유지. |
| components/ModelPerformance.tsx 14–70, run_backtest.py 13–30, routers/bot.py 144–200 | 차트는 역순 표시 후 원래 배열의 앞부분을 복리 계산한다. 동시 포지션 수익률 단순 복리도 계좌 수익률과 다르다. equity 시계열 API를 추가해 교체한다. CLI의 TradingBot 생성·200일 고정과 API min(days,200)·거래이력 종목 선택 제거. run/status 쿼리 및 응답은 유지하고 비동기 작업 ID를 추가한다. |
| routers/websocket.py 73–155,194–232, api/client.ts 52–61, pages/Dashboard.tsx 112–239, nginx.conf 18–39 | /ws/live와 /ws/logs 모두 인증 전 데이터 금지. 기존 동기 WebSocket 생성 후 첫 프레임으로 토큰 제출, 5초 내 검증 후 구독 등록, URL·로그에 토큰 금지. 만료·권한 회수 시 종료하며 4401/4403 무한 재접속을 막는다. status.data와 update.data.status/prices, ping/pong, heartbeat 유지. refetchType:none은 즉시 갱신하지 않으므로 캐시 반영 또는 제한된 재조회 적용. 연결별 동기 REST 조회 제거. |

### SQLite 이관 순서

1. 로컬 읽기 전용 확인 결과 backend/data/trade_memory.db는 16,384바이트, integrity_check=ok, trades와 model_performance 각 0행이다. 루트 data/는 존재하지 않았다. core/data_manager.py 42–76은 이미 루트 data/trade_memory.db를 기본으로 한다. 경로가 다른 두 운영 DB가 모두 사용 중이라는 증거는 없다. docker-compose.yml 16의 /app/data를 포함해 실행 환경별 실제 경로를 먼저 출력한다.
2. 봇·writer 중지 후 두 후보를 존재할 때만 읽기 전용으로 열고 SQLite backup으로 WAL 포함 일관된 스냅샷을 남긴다. 무결성·테이블·열·행 수·해시·버전을 기록한다. 동일 실경로와 동일 파일 복제본은 한 번만 가져온다. users.db와 capital.db는 별도 보존한다. clean_db.py 5의 상대 경로 초기화 도구가 새 원장에 실행되지 않도록 막는다.
3. 루트 data/trade_memory.db 옆 임시 DB에 버전별 명시적 이관을 수행한다. 원본 식별자·테이블·기존 PK를 매핑해 양쪽 id 충돌을 해결한다. 내용이 유사한 행은 자동 삭제하지 않고 검토 대상으로 표시한다. 기존 trades에는 수량·수수료·체결 ID가 없다(core/data_manager.py 76–117,350–365). legacy로 보존하고 기존 open은 미확인으로 분리해 자동 매도·학습·승격 통계에서 제외한다. 시간대 불명 원문도 보존한다.
4. orders, fills, bot_positions, trades, bot_state, equity_snapshots, schema_migrations, import_map에 계정·모드 분리, FK, 고유키, 예약 및 수수료 정밀도 보장을 적용한다. 버전과 원본 매핑으로 재실행을 무해하게 만든다. 행 수·합계·FK·무결성·history 조회 검증 후 모든 연결 종료, WAL 정리와 동일 파일시스템 원자적 교체를 수행한다. 실패 시 원본 유지, 신규 주문 전까지 백업 복구 가능하다. 신규 체결 이후에는 구 백업 단순 복원을 금지하고 거래소 대사 후 원장을 재구축한다.

## 5. 구현 범위와 각 단계 필수 테스트

테스트는 각 단계에서 함께 작성한다. 경로는 제안이며 새 패키지의 __init__.py도 포함한다.

| 단계 | 핵심 파일 | backend/tests/ 필수 pytest와 통과 조건 |
|---|---|---|
| 1 안전 기반 | backend/config.py, requirements.txt(pydantic-settings·pytest 호환 버전), main.py, create_admin.py, core/{auth,database,capital_manager}.py, core/data/{repository,migrate}.py, core/exchange/{base,upbit,paper}.py, routers/{auth,bot,data,capital,websocket}.py, models/schemas.py, 위 표의 frontend 파일, Dockerfile.backend, docker-compose.yml, nginx.conf | test_auth_contract.py(보호 경로 전수 401/403/관리자, 가입 차단, 상태 응답), test_ws_auth.py(두 경로·Origin·만료·인증 전 무전송), test_migration.py(없음·한쪽·양쪽·중복 PK·구 열·중단·재실행·복원), test_exchange.py(매수/매도 JSON, 제한·실패·locked·빈 응답, paper 개인 API 호출 0) |
| 2 실행 안전 | core/execution/engine.py, core/risk/risk_manager.py, core/trading_bot.py, core/data/repository.py, routers/bot.py | test_execution.py(전송 전후 중단, 응답 유실, 404 후 발견, cancel+체결, 누적 fee·중복·역순, DUST 경계), test_lifecycle.py(동시 start, stop 중 주문, 자기 join 없음, 중복 프로세스 차단, 재시작 Halt), test_risk.py(수동 혼합, 잔고 장애, 입출금, 예약, 상한 미달, 3종목 동시 신호, 자정·급락) |
| 3 전략 | core/data/{market_data,features}.py, core/strategy/{regime,signals,selector}.py, 기존 core/{coin_selector,data_manager,exchange_manager}.py 호출부 정리 | test_market_data.py(페이지 경계·무체결·시간대·일봉 미확정·가격 스케일), test_signals.py(돌파 직전 24봉, 동점, 신호 중복, 스프레드·깊이, 갭·시간·급락·트레일 순서, 미래 데이터 변경 불변), test_stage_a.py(모델 파일·학습·Kelly 없이 기동) |
| 4 평가와 배포 판정 | core/backtest/{engine,metrics}.py, 기존 core/backtester.py 호환 처리, 루트 run_backtest.py, routers/{bot,data}.py, components/ModelPerformance.tsx | test_portfolio.py(동시 현금 경쟁, 매수만으로 원금만큼 MDD 발생 금지, 무거래일·표준편차 0, 미청산 평가), test_replay.py(동일 입력 Paper/백테스트 신호 일치·다음 실행가·2배 비용), test_gates.py(199/200건, 59/60일, 99/100건, 결측 보류), test_cli_api.py(365일 이상, 동일 데이터 해시·결과, 실계정 접근 0) |

추가로 프론트 빌드와 브라우저 통합 테스트를 요구한다. 로그인→새로고침→역할 제한→paper 시작·중단→WS 만료→로그아웃→다른 사용자 캐시 격리, 추천·잔액·이력 null 및 409 표시를 검증한다. CI는 임시 DB와 가짜 거래소만 사용한다. 실거래 전환은 별도 승인 대상이다.

**3라운드 결정 요청** — 1시간봉 사전 고정, Paper 두 조건 동시 충족, 정상 중단 시 관리 전용 상태, 과거 호가 부족 시 승격 보류, Stage B 구현 연기를 채택할지 확정한다. 현재 계획으로 수익이 입증되었다고 볼 수 없다.
