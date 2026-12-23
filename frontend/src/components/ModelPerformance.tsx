import { useQuery } from '@tanstack/react-query';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import api from '../api/client';

function formatKrwAxis(value: number): string {
  if (!Number.isFinite(value)) return '';
  return Math.round(value).toLocaleString('ko-KR');
}

function CustomTooltip({ active, payload, label }: any) {
  if (!active || !payload || !payload.length) return null;
  const val = Number(payload[0].value ?? 0);
  return (
    <div className="chart-tooltip tabular">
      <div className="chart-tooltip-time">
        {label ? new Date(label).toLocaleString('ko-KR') : ''}
      </div>
      <div>
        순자산 <strong>{Math.round(val).toLocaleString('ko-KR')} 원</strong>
      </div>
    </div>
  );
}

export default function ModelPerformance() {
  const { data = [], isError } = useQuery({
    queryKey: ['equity'],
    queryFn: async () => (await api.data.equity()).data,
    refetchInterval: 15000,
  });

  const latest = data.length ? Number(data[data.length - 1].equity ?? 0) : null;

  return (
    <section className="panel" aria-labelledby="equity-heading">
      <div className="panel-head">
        <h2 id="equity-heading" className="panel-title ts-title">봇 순자산 추이</h2>
        <span className="panel-subtitle tabular">
          {latest !== null ? `최근 ${Math.round(latest).toLocaleString('ko-KR')} 원 · ${data.length}개 스냅샷` : 'KRW 기준'}
        </span>
      </div>

      {data.length ? (
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={data} margin={{ top: 8, right: 12, left: 6, bottom: 4 }}>
              <CartesianGrid stroke="var(--chart-grid)" vertical={false} />
              <XAxis
                dataKey="timestamp"
                tick={{ fill: 'var(--ink-muted)', fontSize: 12 }}
                axisLine={{ stroke: 'var(--border)' }}
                tickLine={false}
                minTickGap={36}
                tickFormatter={(value) =>
                  new Date(value).toLocaleTimeString('ko-KR', {
                    hour: '2-digit',
                    minute: '2-digit',
                  })
                }
              />
              <YAxis
                domain={['auto', 'auto']}
                width={86}
                tick={{ fill: 'var(--ink-muted)', fontSize: 12 }}
                axisLine={false}
                tickLine={false}
                tickFormatter={formatKrwAxis}
              />
              <Tooltip content={<CustomTooltip />} />
              <Line
                name="순자산"
                dataKey="equity"
                stroke="var(--chart-line)"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="empty-block">
          <p className="empty-title">
            {isError ? '순자산 데이터를 불러오지 못했습니다.' : '첫 자산 평가를 기다리고 있습니다.'}
          </p>
          <p className="empty-desc">
            봇이 실행되면 시가평가 순자산 스냅샷이 시계열로 기록됩니다.
          </p>
        </div>
      )}
    </section>
  );
}
