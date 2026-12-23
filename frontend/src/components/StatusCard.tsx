interface StatusCardProps {
  status: any;
}

export default function StatusCard({ status }: StatusCardProps) {
  if (!status) {
    return (
      <section className="panel">
        <p className="empty-desc">봇 상태 불러오는 중…</p>
      </section>
    );
  }

  return (
    <section className="panel" aria-labelledby="status-heading">
      <div className="panel-head">
        <h2 id="status-heading" className="panel-title ts-title">운용 상태</h2>
        <span className="panel-subtitle tabular">{status.strategy_version}</span>
      </div>

      <div className="kv-grid">
        <div className="kv-item">
          <span className="kv-label">라이프사이클</span>
          <span className="kv-value">{status.halt_state?.reason || status.lifecycle}</span>
        </div>

        <div className="kv-item">
          <span className="kv-label">시장 레짐</span>
          <span className="kv-value">{status.regime}</span>
        </div>

        <div className="kv-item">
          <span className="kv-label">세션 거래</span>
          <span className="kv-value tabular">{status.session_trades ?? 0}건</span>
        </div>

        <div className="kv-item">
          <span className="kv-label">ML 필터</span>
          <span className="kv-value">{status.model_enabled ? '활성' : '비활성'}</span>
        </div>
      </div>

      <div className="watchlist-block">
        <p className="watchlist-label">감시 종목 ({status.tickers?.length ?? 0})</p>
        {status.tickers && status.tickers.length > 0 ? (
          <div className="ticker-chips">
            {status.tickers.map((ticker: string) => (
              <span key={ticker} className="ticker-chip">
                {ticker}
              </span>
            ))}
          </div>
        ) : (
          <p className="stage-note">지정된 감시 종목이 없습니다. 후보 스캔에서 추가할 수 있습니다.</p>
        )}
      </div>
    </section>
  );
}
