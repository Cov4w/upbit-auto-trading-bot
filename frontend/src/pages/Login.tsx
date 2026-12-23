import React, { useState } from 'react';
import { useAuth } from '../contexts/AuthContext';
import '../styles/login.css';

const allowRegistration = import.meta.env.VITE_ALLOW_PUBLIC_REGISTRATION === 'true';

const Login: React.FC = () => {
  const [isLogin, setIsLogin] = useState(true);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const { login, register } = useAuth();

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      if (isLogin) {
        await login(username, password);
      } else {
        await register(username, email, password, fullName || undefined);
      }
    } catch (err: any) {
      setError(err.message || '인증에 실패했습니다.');
    } finally {
      setLoading(false);
    }
  };

  const toggleMode = () => {
    setIsLogin(!isLogin);
    setError('');
  };

  return (
    <main className="login-container">
      <section className="login-card" aria-labelledby="login-heading">
        <div className="login-header">
          <h1 id="login-heading" className="ts-title">Upbit Auto Trading</h1>
          <p>Stage A 자동매매 운용 콘솔</p>
        </div>

        {allowRegistration && (
          <div className="login-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              aria-selected={isLogin}
              className={`tab ${isLogin ? 'active' : ''}`}
              onClick={() => setIsLogin(true)}
            >
              로그인
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={!isLogin}
              className={`tab ${!isLogin ? 'active' : ''}`}
              onClick={() => setIsLogin(false)}
            >
              회원가입
            </button>
          </div>
        )}

        <form onSubmit={handleSubmit} className="login-form">
          {error && (
            <div className="error-message" role="alert">
              {error}
            </div>
          )}

          <div className="form-group">
            <label htmlFor="username">아이디</label>
            <input
              type="text"
              id="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              required
              autoComplete="username"
              placeholder="관리자 아이디 입력"
            />
          </div>

          {!isLogin && (
            <>
              <div className="form-group">
                <label htmlFor="email">이메일</label>
                <input
                  type="email"
                  id="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                  autoComplete="email"
                  placeholder="name@example.com"
                />
              </div>

              <div className="form-group">
                <label htmlFor="fullName">이름 (선택)</label>
                <input
                  type="text"
                  id="fullName"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  autoComplete="name"
                  placeholder="이름 입력"
                />
              </div>
            </>
          )}

          <div className="form-group">
            <label htmlFor="password">비밀번호</label>
            <input
              type="password"
              id="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete={isLogin ? 'current-password' : 'new-password'}
              placeholder="비밀번호 입력"
              minLength={6}
            />
          </div>

          <button type="submit" className="submit-button" disabled={loading}>
            {loading ? '확인 중…' : isLogin ? '로그인' : '계정 생성'}
          </button>
        </form>

        {allowRegistration && (
          <div className="login-footer">
            {isLogin ? (
              <p>
                계정이 없으신가요?{' '}
                <button type="button" onClick={toggleMode} className="link-button">
                  회원가입
                </button>
              </p>
            ) : (
              <p>
                이미 계정이 있으신가요?{' '}
                <button type="button" onClick={toggleMode} className="link-button">
                  로그인
                </button>
              </p>
            )}
          </div>
        )}
      </section>
    </main>
  );
};

export default Login;
