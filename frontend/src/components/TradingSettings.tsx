import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import api from '../api/client';

export default function TradingSettings() {
  const query = useQueryClient();
  const {data} = useQuery({queryKey:['botStatus'],queryFn:async () => (await api.bot.getStatus()).data});
  const save = useMutation({
    mutationFn:(trade_amount:number) => api.bot.updateConfig({trade_amount}),
    onSuccess:() => query.invalidateQueries({queryKey:['botStatus']})
  });
  return <section className="card trading-settings">
    <h2>주문 한도</h2>
    <form onSubmit={event => {
      event.preventDefault();
      save.mutate(Number(new FormData(event.currentTarget).get('amount')));
    }}>
      <label>종목당 최대 원화 금액
        <input key={data?.trade_amount} type="number" name="amount" required min={6000} defaultValue={data?.trade_amount}/>
      </label>
      <button className="btn btn-primary" disabled={!data || save.isPending}>저장</button>
    </form>
    <p>Stage A에서는 ATR 손절과 고정 위험 한도를 사용합니다. Kelly와 ML은 꺼져 있습니다.</p>
  </section>;
}
