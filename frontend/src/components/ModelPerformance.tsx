import { useQuery } from '@tanstack/react-query';
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip } from 'recharts';
import api from '../api/client';

export default function ModelPerformance() {
  const {data = [],isError} = useQuery({queryKey:['equity'],queryFn:async () => (await api.data.equity()).data});
  return <section className="card model-performance">
    <h2>봇 순자산 (KRW)</h2>
    {data.length ? <ResponsiveContainer width="100%" height={230}>
      <LineChart data={data}>
        <XAxis dataKey="timestamp" tickFormatter={value => new Date(value).toLocaleTimeString()} />
        <YAxis domain={['auto','auto']} width={90} />
        <Tooltip />
        <Line name="순자산" dataKey="equity" stroke="#3498db" dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer> : <p>{isError ? '자산 조회 실패' : '첫 자산 평가를 기다리고 있습니다.'}</p>}
  </section>;
}
