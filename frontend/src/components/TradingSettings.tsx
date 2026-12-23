import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import api from '../api/client';

export default function TradingSettings() {
  const query = useQueryClient();
  const [savedAt, setSavedAt] = useState<string | null>(null);
  const { data } = useQuery({
    queryKey: ['botStatus'],
    queryFn: async () => (await api.bot.getStatus()).data,
  });

  const save = useMutation({
    mutationFn: (trade_amount: number) => api.bot.updateConfig({ trade_amount }),
    onSuccess: () => {
      query.invalidateQueries({ queryKey: ['botStatus'] });
      setSavedAt(new Date().toLocaleTimeString('ko-KR'));
    },
  });

  return (
    <section className="panel" aria-labelledby="limit-heading">
      <div className="panel-head">
        <h2 id="limit-heading" className="panel-title ts-title">주문 한도</h2>
        {savedAt && <span className="limit-feedback tabular">저장됨 {savedAt}</span>}
      </div>

      <form
        className="limit-form"
        onSubmit={(event) => {
          event.preventDefault();
          save.mutate(Number(new FormData(event.currentTarget).get('amount')));
        }}
      >
        <label className="limit-field">
          <span>종목당 최대 주문 금액</span>
          <div className="limit-input-row">
            <div className="limit-input-wrap">
              <input
                key={data?.trade_amount}
                className="limit-input tabular"
                type="number"
                name="amount"
                required
                min={6000}
                step={1000}
                defaultValue={data?.trade_amount}
              />
              <span className="limit-unit">KRW</span>
            </div>
            <button
              type="submit"
              className="btn-secondary"
              disabled={!data || save.isPending}
            >
              {save.isPending ? '저장 중…' : '저장'}
            </button>
          </div>
        </label>
        <p className="stage-note">
          최소 6,000원 이상. Stage A는 ATR(14) 기반 손절과 고정 위험 예산(거래당 0.5%)을 따릅니다.
        </p>
      </form>
    </section>
  );
}
