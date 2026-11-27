import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';

export default function ToolBoxHeader() {
  const { user, tools, devAuthEnabled, devAccounts, loginDevAccount, logout, theme, toggleTheme } = useAuth();
  const location = useLocation();

  return (
    <header className="tb-header" role="banner">
      <Link to="/" className="tb-brand">
        <span className="tb-brand-logo" aria-hidden="true">TB</span>
        <span>Tool Box</span>
      </Link>

      {user && (
        <nav className="tb-nav" aria-label="사내 도구 탐색">
          <Link to="/" className={`tb-nav-link ${location.pathname === '/' ? 'active' : ''}`}>
            홈
          </Link>
          {tools
            .filter((t) => t.enabled)
            .map((t) => {
              const active =
                location.pathname.startsWith(t.route_path) ||
                (t.slug === 'cyberchef' && location.pathname.startsWith('/tools/recipe/'));
              return (
                <Link key={t.slug} to={t.route_path} className={`tb-nav-link ${active ? 'active' : ''}`}>
                  <span aria-hidden="true">{t.icon}</span>
                  <span>{t.name}</span>
                </Link>
              );
            })}
        </nav>
      )}

      <div className="tb-header-right">
        <button
          type="button"
          className="tb-btn"
          onClick={toggleTheme}
          title="라이트 / 다크 테마 전환"
          aria-label="테마 전환"
        >
          {theme === 'dark' ? '☀️ 라이트' : '🌙 다크'}
        </button>

        {user ? (
          <>
            {devAuthEnabled && devAccounts.length > 0 ? (
              <select
                aria-label="SSO 테스트 계정 전환"
                className="tb-btn"
                value={user.id}
                onChange={(e) => loginDevAccount(e.target.value)}
                title="로컬 개발용 SSO 계정 전환"
              >
                {devAccounts.map((acc) => (
                  <option key={acc.id} value={acc.id}>
                    {acc.name} ({acc.dept}{acc.role === 'admin' ? ' · 관리자' : ''})
                  </option>
                ))}
              </select>
            ) : (
              <span className="tb-badge">
                {user.name} · {user.dept}
              </span>
            )}
            <button type="button" className="tb-btn" onClick={logout}>
              로그아웃
            </button>
          </>
        ) : (
          <Link to="/login" className="tb-btn tb-btn-primary">
            SSO 로그인
          </Link>
        )}
      </div>
    </header>
  );
}
