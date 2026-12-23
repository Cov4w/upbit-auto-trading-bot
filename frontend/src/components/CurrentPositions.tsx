import { useQuery } from '@tanstack/react-query';
import api from '../api/client';

export default function CurrentPositions() {
  const { data: positionsData } = useQuery({
    queryKey: ['positions'],
    queryFn: async () => (await api.data.getPositions()).data.data,
    refetchInterval: 5000,
  });

  const positions = positionsData?.positions || [];

  return (
    <section className="panel" aria-labelledby="positions-heading">
      <div className="panel-head">
        <h2 id="positions-heading" className="panel-title ts-title">보유 포지션</h2>
        <span className="panel-subtitle tabular">{positions.length} / 3 종목</span>
      </div>

      {positions.length === 0 ? (
        <div className="empty-block">
          <p className="empty-title">보유 중인 포지션이 없습니다</p>
          <p className="empty-desc">
            BTC 상승 레짐과 1시간봉 24시간 고가 돌파 조건이 충족되면 자동으로 진입합니다.
          </p>
        </div>
      ) : (
        <div className="table-scroll">
          <table className="data-table tabular">
            <thead>
              <tr>
                <th>종목</th>
                <th className="num">진입가</th>
                <th className="num">현재가</th>
                <th className="num">수량</th>
                <th className="num">평가손익</th>
                <th className="num">보유 시간</th>
              </tr>
            </thead>
            <tbody>
              {positions.map((pos: any) => {
                const entryTime = new Date(pos.entry_time);
                const duration = Math.max(
                  0,
                  Math.floor((Date.now() - entryTime.getTime()) / 1000 / 60)
                );
                const pnlCls =
                  pos.profit_rate > 0
                    ? 'val-positive'
                    : pos.profit_rate < 0
                    ? 'val-negative'
                    : '';

                return (
                  <tr key={pos.ticker}>
                    <td>
                      <strong>{pos.ticker}</strong>
                    </td>
                    <td className="num">{Number(pos.entry_price).toLocaleString('ko-KR')} 원</td>
                    <td className="num">
                      {pos.current_price != null
                        ? `${Number(pos.current_price).toLocaleString('ko-KR')} 원`
                        : '—'}
                    </td>
                    <td className="num">{Number(pos.amount).toFixed(6)}</td>
                    <td className={`num ${pnlCls}`}>
                      {pos.profit_pct != null
                        ? `${pos.profit_pct > 0 ? '+' : ''}${Number(pos.profit_pct).toFixed(2)}%`
                        : '—'}
                    </td>
                    <td className="num">
                      {duration < 60
                        ? `${duration}분`
                        : `${Math.floor(duration / 60)}시간 ${duration % 60}분`}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
