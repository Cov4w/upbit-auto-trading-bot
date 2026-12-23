import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Minus, Plus } from 'lucide-react';
import api from '../api/client';

interface RecommendationsListProps {
  recommendations: any[];
  activeTickers: string[];
  isUpdating?: boolean;
}

export default function RecommendationsList({
  recommendations,
  activeTickers,
  isUpdating = false,
}: RecommendationsListProps) {
  const queryClient = useQueryClient();

  const toggleTickerMutation = useMutation({
    mutationFn: (ticker: string) => api.bot.toggleTicker(ticker),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['botStatus'] });
    },
  });

  return (
    <section className="panel" aria-labelledby="recs-heading">
      <div className="panel-head">
        <h2 id="recs-heading" className="panel-title ts-title">후보 종목 스캔</h2>
        <span className="panel-subtitle">
          {isUpdating ? '시장 스캔 중…' : `${recommendations.length}개 종목`}
        </span>
      </div>

      {isUpdating ? (
        <div className="empty-block">
          <p className="empty-title">거래대금·스프레드·상대강도 스캔 중</p>
          <p className="empty-desc">잠시 후 상위 후보 종목이 갱신됩니다.</p>
        </div>
      ) : recommendations.length === 0 ? (
        <div className="empty-block">
          <p className="empty-title">표시할 후보 종목이 없습니다</p>
          <p className="empty-desc">운용 제어에서 후보 종목 새로고침을 실행하세요.</p>
        </div>
      ) : (
        <div className="rec-list">
          {recommendations.map((rec: any, idx: number) => {
            const isActive = activeTickers.includes(rec.ticker);
            const price = rec.current_price != null ? Number(rec.current_price) : null;
            const score = rec.score != null ? Number(rec.score) : null;
            const rsi = rec.features?.rsi != null ? Number(rec.features.rsi) : null;

            return (
              <div key={rec.ticker} className={`rec-row ${isActive ? 'is-active' : ''}`}>
                <div className="rec-row-top">
                  <div className="rec-ticker-wrap">
                    <span className="rec-rank tabular">#{idx + 1}</span>
                    <span className="rec-ticker">{rec.ticker}</span>
                    <span className={`rec-signal ${rec.recommendation ? 'is-buy' : 'is-hold'}`}>
                      {rec.recommendation ? '진입 조건' : '관망'}
                    </span>
                  </div>

                  <button
                    type="button"
                    className="btn-secondary btn-sm"
                    disabled={toggleTickerMutation.isPending}
                    onClick={() => toggleTickerMutation.mutate(rec.ticker)}
                  >
                    {isActive ? (
                      <>
                        <Minus size={13} strokeWidth={1.8} aria-hidden="true" />
                        감시 해제
                      </>
                    ) : (
                      <>
                        <Plus size={13} strokeWidth={1.8} aria-hidden="true" />
                        감시 추가
                      </>
                    )}
                  </button>
                </div>

                <div className="rec-metrics-inline tabular">
                  <span>
                    현재가<strong>{price !== null ? `${price.toLocaleString('ko-KR')} 원` : '—'}</strong>
                  </span>
                  <span>
                    점수<strong>{score !== null ? `${score.toFixed(1)}` : '—'}</strong>
                  </span>
                  <span>
                    RSI<strong>{rsi !== null ? rsi.toFixed(1) : '—'}</strong>
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
