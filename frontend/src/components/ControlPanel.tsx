import { Play, RefreshCw, Square } from 'lucide-react';

interface ControlPanelProps {
  locked: boolean;
  isRunning: boolean;
  isStarting?: boolean;
  isStopping?: boolean;
  isRefreshing?: boolean;
  onStart: () => void;
  onStop: () => void;
  onUpdateRecommendations: () => void;
}

export default function ControlPanel({
  locked,
  isRunning,
  isStarting = false,
  isStopping = false,
  isRefreshing = false,
  onStart,
  onStop,
  onUpdateRecommendations,
}: ControlPanelProps) {
  return (
    <section className="panel" aria-labelledby="control-heading">
      <div className="panel-head">
        <h2 id="control-heading" className="panel-title ts-title">운용 제어</h2>
        <span className="panel-subtitle">1시간봉 돌파 · 단일 전략</span>
      </div>

      <div className="control-actions">
        <button
          type="button"
          className="ts-button"
          onClick={onStart}
          disabled={isRunning || locked || isStarting}
        >
          <Play size={15} strokeWidth={1.8} aria-hidden="true" />
          {isStarting ? '시작 중…' : '봇 시작'}
        </button>

        <button
          type="button"
          className={`ts-button ${isRunning ? 'is-danger' : ''}`}
          onClick={onStop}
          disabled={!isRunning || isStopping}
        >
          <Square size={14} strokeWidth={1.8} aria-hidden="true" />
          {isStopping ? '중지 중…' : '봇 중지'}
        </button>
      </div>

      <div className="control-secondary-row">
        <button
          type="button"
          className="btn-secondary btn-sm"
          disabled={!isRunning || isRefreshing}
          onClick={onUpdateRecommendations}
        >
          <RefreshCw size={14} strokeWidth={1.75} aria-hidden="true" />
          {isRefreshing ? '스캔 요청 중…' : '후보 종목 새로고침'}
        </button>
        <p className="stage-note">ML 재학습·Kelly는 Stage A에서 비활성</p>
      </div>
    </section>
  );
}
