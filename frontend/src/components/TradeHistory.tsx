import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import api from '../api/client';

export default function TradeHistory() {
  const [page, setPage] = useState(1);

  const { data: historyData, isLoading } = useQuery({
    queryKey: ['tradeHistory', page],
    queryFn: async () => (await api.data.getHistory(page, 10, 'closed')).data,
  });

  const trades = historyData?.trades || [];
  const total = historyData?.total || 0;
  const totalPages = Math.max(1, Math.ceil(total / 10));

  return (
    <section className="panel" aria-labelledby="history-heading">
      <div className="panel-head">
        <h2 id="history-heading" className="panel-title ts-title">종결 거래 내역</h2>
        <span className="panel-subtitle tabular">총 {total}건</span>
      </div>

      {isLoading ? (
        <div className="empty-block">
          <p className="empty-desc">거래 내역 불러오는 중…</p>
        </div>
      ) : trades.length === 0 ? (
        <div className="empty-block">
          <p className="empty-title">종결된 거래 내역이 없습니다</p>
          <p className="empty-desc">포지션이 청산되면 진입가·청산가·순수익률이 이곳에 기록됩니다.</p>
        </div>
      ) : (
        <>
          <div className="table-scroll">
            <table className="data-table tabular">
              <thead>
                <tr>
                  <th>종목</th>
                  <th className="num">진입가</th>
                  <th className="num">청산가</th>
                  <th className="num">수익률</th>
                  <th className="num">결과</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((trade: any) => {
                  const pnlCls =
                    trade.profit_rate != null && trade.profit_rate > 0
                      ? 'val-positive'
                      : trade.profit_rate != null && trade.profit_rate < 0
                      ? 'val-negative'
                      : '';
                  return (
                    <tr key={trade.id}>
                      <td>
                        <strong>{trade.ticker}</strong>
                      </td>
                      <td className="num">{Number(trade.entry_price).toLocaleString('ko-KR')} 원</td>
                      <td className="num">
                        {trade.exit_price != null
                          ? `${Number(trade.exit_price).toLocaleString('ko-KR')} 원`
                          : '—'}
                      </td>
                      <td className={`num ${pnlCls}`}>
                        {trade.profit_rate != null
                          ? `${trade.profit_rate > 0 ? '+' : ''}${(trade.profit_rate * 100).toFixed(2)}%`
                          : '—'}
                      </td>
                      <td className="num">
                        {trade.is_profitable === null ? (
                          '—'
                        ) : (
                          <span className={trade.is_profitable ? 'val-positive' : 'val-negative'}>
                            {trade.is_profitable ? '수익' : '손실'}
                          </span>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          <div className="pager">
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page === 1}
            >
              <ChevronLeft size={14} strokeWidth={1.75} aria-hidden="true" />
              이전
            </button>
            <span className="tabular">
              {page} / {totalPages} 페이지
            </span>
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => setPage((p) => p + 1)}
              disabled={page >= totalPages}
            >
              다음
              <ChevronRight size={14} strokeWidth={1.75} aria-hidden="true" />
            </button>
          </div>
        </>
      )}
    </section>
  );
}
