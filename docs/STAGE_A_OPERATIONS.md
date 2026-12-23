# Stage A 실행과 검증

기본값은 paper다. 거래소 키 없이 공개 시세만 조회한다. 실제 주문·계정 인증은 로컬 테스트 대상에서 제외했다. Python 3.12와 POSIX 파일 잠금을 지원하는 macOS 또는 Linux에서 한 계정에 한 프로세스만 사용한다.

## 로컬 실행

프로젝트 루트에서 다음 명령을 실행한다. 최초 기동 전 기존 DB가 있으면 아래 이관 절차를 먼저 확인한다.

```sh
uv venv --python 3.12 .venv
uv pip install -r backend/requirements.txt
.venv/bin/python -m backend.create_admin
.venv/bin/python -m uvicorn backend.main:app
```

다른 터미널에서 `cd frontend && npm ci && npm run dev`로 대시보드를 연다. 개발 서버는 `VITE_API_URL` 미설정 시 localhost:8000을 사용한다. 배포 빌드는 동일 출처의 /api와 /ws를 사용한다. 실제 프론트 Origin을 `ORIGINS`에 쉼표로 구분해 넣는다. 배포 시 `APP_ENV=production`과 32자 이상의 무작위 `JWT_SECRET_KEY`를 설정한다. 개발용 임시 키는 재시작하면 변경된다. 공용 계정 데이터는 관리자만 열람한다.

초기 귀속 자금 `INITIAL_CASH` 기본값은 100만원이고 주문 한도 `TRADE_AMOUNT`는 10만원이다. 기존 원장의 초기 자금은 재시작 시 덮어쓰지 않는다. /api/capital은 별도 수기 기록이다. 실제 자산 이동이나 봇 귀속 원금 변경을 실행하지 않는다. 전용 계정의 수동 입출금과 수량 불일치는 먼저 대사해야 한다. 정상 중단 후 MANAGE_ONLY에서는 기존 포지션을 계속 보호하므로 앱을 종료하면 감시가 중단된다. 호가 스냅샷은 보유 종목 루프와 감시 종목 주기 조회 때 저장되므로 디스크 사용량을 확인한다.

## 기존 장부 이관

봇과 API를 완전히 중지하고 WAL과 저널이 정리된 상태에서 `.venv/bin/python -m backend.core.data.migrate`를 실행한다. 대상은 `TRADE_DB_PATH` 또는 data/trade_memory.db이며 backend/data/trade_memory.db와 루트 원장도 검사한다. 원본별 .db.backup-* 파일을 보관한다. legacy_unverified 행은 자동 매도 대상에서 제외된다. 사용자 DB와 자본 기록은 거래 DB와 같은 디렉터리의 users.db, capital.db다. 신규 체결 이후 백업만 덮어쓰면 주문 원장이 유실되므로 복구 시 반드시 거래소와 대사한다.

## 테스트와 재생

```sh
.venv/bin/python -m pytest -q
.venv/bin/ruff check backend run_backtest.py
cd frontend && npm run build
```

pytest.ini는 backend/tests의 오프라인 테스트를 대상으로 한다. 루트와 legacy의 과거 연동 스크립트는 실행하지 않는다. 테스트 DB와 자격 증명은 임시 경로 및 가짜 값으로 격리한다.

`run_backtest.py --input data/replay.json --days 365`는 파일을 시간 순으로 두 번 재생한다. API는 거래 DB 옆 replay.json을 읽는다. `--collect KRW-ETH KRW-XRP`를 추가하면 지정한 종목과 BTC의 공개 1시간봉을 수집한다. 새 파일에만 쓰고 기존 파일에는 덮어쓰지 않는다. 이 경로는 당시 상장 종목과 호가를 재구성할 수 없으므로 승격이 보류된다.

재생 파일은 UTC 정시마다 한 항목을 갖는 JSON 배열이다. 365일 검증에는 앞에 최소 20개 확정 일봉 분량의 워밍업을 둔다. 각 항목은 아래 규칙을 따른다.

- ts는 시간봉 시작 Unix 초다. bars는 KRW-마켓별 open, high, low, close, value(원화 거래대금)를 포함한다. 그 시점 진입 신호는 이전 확정 봉들만 사용한다.
- eligible은 시점별 거래 가능 종목 목록이다. books는 시장별 timestamp(밀리초)와 orderbook_units가 있는 업비트 형식이다. 미래·2초 초과 호가는 거부한다.
- change5는 시점별 시장별 5분 수익률 소수다. minutes는 시장별 60개 분봉으로 ts, low, close, bid, change5를 포함한다. 누락된 자료는 보수적 근사치로만 평가한다.
- 고정 전략의 분기별 구간은 91일씩 앞 세 구간을 분리하고 잔여 기간을 마지막 구간에 넣는다. 진입 시점의 보유와 자금을 이월한다. 재학습은 하지 않는다.
- /api/data/paper-report의 replay_expectancy_bp에는 동일 기간과 설정으로 재생한 거래당 평균 수익률 expectancy_bp를 제공한다. 수기 입력 비교값과 승인 증빙은 신뢰된 운영자가 검증해야 한다. 편도 비용은 당시 최우선 호가 대비 체결가 차이로 계산하며 수수료는 순손익에 별도로 포함한다.

## 안전 경계

전송 표식이 있는 미확정 주문은 재전송하지 않는다. 60초 미해결 시 Halt를 저장하고 재조회를 계속한다. 관리자용 POST /api/bot/halt/reset은 워커 종료, 미결 주문 해소와 대사를 요구한다. DUST와 QUARANTINED는 원장에 남는다. 거래소 잔고 조회 실패를 수량 0으로 처리하지 않는다.

실거래 잠금은 명시적 live 설정과 키, 동일 전략 버전의 oos·paper 객체를 담은 관리자 관리 GATE_REPORT 파일, 버전과 일치하는 LIVE_APPROVAL을 검사한다. 증빙 파일과 환경변수는 관리자만 쓸 수 있도록 관리한다. 로컬 테스트 통과는 승격 증빙이 아니다. 실계정 키나 승인 파일은 이 작업에서 생성하지 않았다.
