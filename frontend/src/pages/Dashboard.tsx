import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useState, useEffect, lazy, Suspense } from 'react';
import { AlertTriangle, LogOut, Moon, Sun, User as UserIcon, X } from 'lucide-react';
import api from '../api/client';
import { useAuth } from '../contexts/AuthContext';
import { useTheme } from '../contexts/ThemeContext';
import StatusCard from '../components/StatusCard';
import ControlPanel from '../components/ControlPanel';
import TradeHistory from '../components/TradeHistory';
import RecommendationsList from '../components/RecommendationsList';
import CurrentPositions from '../components/CurrentPositions';
import TradingSettings from '../components/TradingSettings';
import '../styles/dashboard.css';

const ModelPerformance = lazy(() => import('../components/ModelPerformance'));

function formatLifecycle(statusData: any): { label: string; cls: string } {
  if (!statusData) return { label: '상태 확인 중', cls: '' };
  if (statusData.halt_state) {
    return { label: `중단 (${statusData.halt_state.reason || 'Halt'})`, cls: 'is-halted' };
  }
  if (statusData.lifecycle === 'MANAGE_ONLY') {
    return { label: '관리 전용', cls: 'is-manage' };
  }
  if (statusData.is_running || statusData.lifecycle === 'RUNNING') {
    return { label: '운용 중', cls: 'is-running' };
  }
  return { label: '중지됨', cls: '' };
}

export default function Dashboard() {
  const queryClient = useQueryClient();
  const { user, logout } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [wsConnected, setWsConnected] = useState(false);
  const [currentTime, setCurrentTime] = useState(new Date());
  const [apiError, setApiError] = useState('');

  const { data: statusData } = useQuery({
    queryKey: ['botStatus'],
    queryFn: async () => (await api.bot.getStatus()).data,
    refetchInterval: 10000,
    refetchOnWindowFocus: false,
    staleTime: 5000,
  });

  const { data: balanceData } = useQuery({
    queryKey: ['balance'],
    queryFn: async () => (await api.data.getBalance()).data,
    refetchInterval: 15000,
    refetchOnWindowFocus: false,
    staleTime: 10000,
  });

  const { data: positionsData } = useQuery({
    queryKey: ['positions'],
    queryFn: async () => (await api.data.getPositions()).data.data,
    refetchInterval: 10000,
    refetchOnWindowFocus: false,
    staleTime: 5000,
  });

  const { data: recommendationsData } = useQuery({
    queryKey: ['recommendations'],
    queryFn: async () => (await api.data.getRecommendations()).data,
    refetchInterval: 30000,
    refetchOnWindowFocus: false,
    staleTime: 20000,
  });

  const startBotMutation = useMutation({
    mutationFn: () => api.bot.start(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['botStatus'] });
    },
  });

  const stopBotMutation = useMutation({
    mutationFn: () => api.bot.stop(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['botStatus'] });
    },
  });

  const updateRecommendationsMutation = useMutation({
    mutationFn: () => api.bot.updateRecommendations(),
    onSuccess: () => {
      setTimeout(() => {
        queryClient.invalidateQueries({ queryKey: ['recommendations'] });
      }, 3000);
    },
  });

  useEffect(() => {
    const timer = setInterval(() => setCurrentTime(new Date()), 1000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const handle = (e: Event) => setApiError((e as CustomEvent).detail);
    window.addEventListener('api-error', handle);
    return () => window.removeEventListener('api-error', handle);
  }, []);

  useEffect(() => {
    let ws: WebSocket | null = null;
    let pingInterval: ReturnType<typeof setInterval> | null = null;
    let reconnectTimeout: ReturnType<typeof setTimeout> | null = null;
    let isUnmounting = false;
    let isTabHidden = false;
    let reconnectAttempts = 0;
    const maxReconnectDelay = 30000;

    const cleanup = () => {
      if (pingInterval) {
        clearInterval(pingInterval);
        pingInterval = null;
      }
      if (reconnectTimeout) {
        clearTimeout(reconnectTimeout);
        reconnectTimeout = null;
      }
    };

    const getReconnectDelay = () =>
      Math.min(1000 * Math.pow(2, reconnectAttempts), maxReconnectDelay);

    const connect = () => {
      if (isUnmounting) return;
      if (ws && ws.readyState !== WebSocket.CLOSED) {
        ws.close();
      }
      cleanup();

      try {
        ws = api.ws.connectLive();

        ws.onopen = () => {
          reconnectAttempts = 0;
          pingInterval = setInterval(() => {
            if (ws && ws.readyState === WebSocket.OPEN) {
              ws.send('ping');
            }
          }, 30000);
        };

        ws.onmessage = (event) => {
          try {
            const message = JSON.parse(event.data);
            if (message.type === 'heartbeat' || message.type === 'pong') {
              return;
            }
            if (message.type === 'update' || message.type === 'status') {
              setWsConnected(true);
              queryClient.setQueryData(['botStatus'], message.data.status ?? message.data);
              queryClient.invalidateQueries({ queryKey: ['botStatus'], refetchType: 'none' });
              queryClient.invalidateQueries({ queryKey: ['positions'], refetchType: 'none' });
            }
          } catch {
            // ignore non-JSON frames
          }
        };

        ws.onclose = (event) => {
          if ([4401, 4403].includes(event.code)) {
            isUnmounting = true;
            if (event.code === 4401) window.dispatchEvent(new Event('session-expired'));
          }
          setWsConnected(false);
          cleanup();
          if (!isUnmounting && !isTabHidden) {
            reconnectAttempts++;
            reconnectTimeout = setTimeout(connect, getReconnectDelay());
          }
        };

        ws.onerror = () => {};
      } catch {
        setWsConnected(false);
        if (!isUnmounting && !isTabHidden) {
          reconnectAttempts++;
          reconnectTimeout = setTimeout(connect, getReconnectDelay());
        }
      }
    };

    const handleVisibilityChange = () => {
      if (document.hidden) {
        isTabHidden = true;
        if (reconnectTimeout) {
          clearTimeout(reconnectTimeout);
          reconnectTimeout = null;
        }
      } else {
        isTabHidden = false;
        reconnectAttempts = 0;
        if (!ws || ws.readyState !== WebSocket.OPEN) {
          connect();
        }
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);
    connect();

    return () => {
      isUnmounting = true;
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      cleanup();
      if (ws) {
        ws.close(1000, 'Component unmounting');
        ws = null;
      }
    };
  }, [queryClient]);

  const lifecycle = formatLifecycle(statusData);
  const totalValue = Number(balanceData?.total_value ?? 0);
  const krwBalance = Number(balanceData?.krw_balance ?? 0);
  const initialBalance = Number(balanceData?.initial_balance ?? 0);
  const profitAmount = Number(balanceData?.profit_amount ?? 0);
  const profitRate = Number(balanceData?.profit_rate ?? 0);
  const profitCls = profitAmount > 0 ? 'val-positive' : profitAmount < 0 ? 'val-negative' : '';

  return (
    <div className="desk-shell">
      <header className="desk-header">
        <div className="desk-header-inner">
          <div className="desk-identity">
            <h1 className="desk-title ts-title">
              Stage A · {statusData?.trading_mode?.toUpperCase() ?? '연결 중'}
            </h1>
            <div className="desk-meta-group">
              <span className={`desk-state-pill ${lifecycle.cls}`}>{lifecycle.label}</span>
              {statusData?.regime && (
                <span className="desk-state-pill">레짐 {statusData.regime}</span>
              )}
            </div>
          </div>

          <div className="desk-toolbar">
            <span className={`ws-indicator ${wsConnected ? 'is-connected' : ''}`}>
              <span className="ws-dot" aria-hidden="true" />
              {wsConnected ? '실시간 연결' : '연결 끊김'}
            </span>
            <span className="desk-clock tabular">{currentTime.toLocaleTimeString('ko-KR')}</span>
            <span className="desk-user">
              <UserIcon size={14} strokeWidth={1.75} aria-hidden="true" />
              {user?.username || user?.email}
            </span>
            <button
              type="button"
              onClick={toggleTheme}
              className="icon-btn"
              aria-label={theme === 'dark' ? '라이트 모드로 전환' : '다크 모드로 전환'}
              title={theme === 'dark' ? '라이트 모드' : '다크 모드'}
            >
              {theme === 'dark' ? <Sun size={15} strokeWidth={1.75} /> : <Moon size={15} strokeWidth={1.75} />}
            </button>
            <button type="button" onClick={logout} className="icon-btn">
              <LogOut size={14} strokeWidth={1.75} aria-hidden="true" />
              로그아웃
            </button>
          </div>
        </div>
      </header>

      <main className="desk-main">
        {apiError && (
          <div className="desk-alert" role="alert">
            <span className="desk-alert-body">
              <AlertTriangle size={16} strokeWidth={1.75} aria-hidden="true" />
              {apiError}
            </span>
            <button
              type="button"
              className="desk-alert-close"
              onClick={() => setApiError('')}
              aria-label="오류 알림 닫기"
            >
              <X size={15} strokeWidth={1.75} />
            </button>
          </div>
        )}

        <section className="ledger-strip" aria-label="계좌 요약">
          <div className="ledger-cell">
            <span className="ledger-label">총 자산</span>
            <span className="ledger-value tabular">
              {totalValue.toLocaleString('ko-KR')}
              <span className="ledger-unit">원</span>
            </span>
            <span className="ledger-sub tabular">원금 {initialBalance.toLocaleString('ko-KR')}원</span>
          </div>

          <div className="ledger-cell">
            <span className="ledger-label">사용 가능 현금</span>
            <span className="ledger-value tabular">
              {krwBalance.toLocaleString('ko-KR')}
              <span className="ledger-unit">원</span>
            </span>
            <span className="ledger-sub tabular">
              보유 포지션 {positionsData?.positions?.length ?? 0} / 3
            </span>
          </div>

          <div className="ledger-cell">
            <span className="ledger-label">누적 손익</span>
            <span className={`ledger-value tabular ${profitCls}`}>
              {profitAmount > 0 ? '+' : ''}
              {profitAmount.toLocaleString('ko-KR')}
              <span className="ledger-unit">원</span>
            </span>
            <span className={`ledger-sub tabular ${profitCls}`}>
              {profitRate > 0 ? '+' : ''}
              {profitRate.toFixed(2)}%
            </span>
          </div>

          <div className="ledger-cell">
            <span className="ledger-label">거래 성과</span>
            <span className="ledger-value tabular">
              {statusData ? `${statusData.win_rate.toFixed(1)}%` : '—'}
              <span className="ledger-unit">승률</span>
            </span>
            <span className="ledger-sub tabular">
              누적 {statusData?.total_trades ?? 0}건 · 평균{' '}
              {statusData ? `${statusData.avg_profit_pct.toFixed(2)}%` : '—'}
            </span>
          </div>
        </section>

        <div className="desk-grid">
          <div className="desk-col">
            <Suspense
              fallback={
                <section className="panel">
                  <p className="empty-desc">순자산 시계열 불러오는 중…</p>
                </section>
              }
            >
              <ModelPerformance />
            </Suspense>

            <CurrentPositions />

            <TradeHistory />
          </div>

          <div className="desk-col">
            <ControlPanel
              locked={!statusData || !!statusData.halt_state || statusData.lifecycle !== 'STOPPED'}
              isRunning={statusData?.is_running || false}
              isStarting={startBotMutation.isPending}
              isStopping={stopBotMutation.isPending}
              isRefreshing={updateRecommendationsMutation.isPending}
              onStart={() => startBotMutation.mutate()}
              onStop={() => stopBotMutation.mutate()}
              onUpdateRecommendations={() => updateRecommendationsMutation.mutate()}
            />

            <TradingSettings />

            <StatusCard status={statusData} />

            <RecommendationsList
              recommendations={recommendationsData?.recommendations || []}
              activeTickers={statusData?.tickers || []}
              isUpdating={statusData?.is_updating_recommendations || false}
            />
          </div>
        </div>
      </main>
    </div>
  );
}
