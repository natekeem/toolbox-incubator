// DEV HARNESS — 이식 시 복사 대상이 아님 (이식 대상 ToolBox의 공통 헤더 사용)
import React from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { maskingMenu } from '../features/masking-policy/SecurityMasking';

export default function ToolBoxHeader() {
  const { user, tools, devAuthEnabled, devAccounts, loginDevAccount, logout } = useAuth();
  const location = useLocation();

  return (
    <header className="tb-header" role="banner">
      <Link to="/" className="tb-brand">
        <span className="tb-brand-logo" aria-hidden="true">TB</span>
        <span>Tool Box</span>
      </Link>

      {user && (
        <nav className="tb-nav" aria-label="도구 탐색">
          <Link to="/" className={`tb-nav-link ${location.pathname === '/' ? 'active' : ''}`}>
            홈
          </Link>
          {maskingMenu(tools)
            .filter((t) => t.status === 'active' || t.enabled)
            .map((t) => {
              const id = t.tool_id || t.slug;
              const active =
                location.pathname.startsWith(t.route_path) ||
                (id === 'cyberchef' && location.pathname.startsWith('/tools/recipe/')) ||
                t.masking?.some(tool => location.pathname === tool.route_path);
              return (
                <Link key={id} to={t.route_path} className={`tb-nav-link ${active ? 'active' : ''}`}>
                  <span aria-hidden="true">{t.icon}</span>
                  <span>{t.name}</span>
                </Link>
              );
            })}
        </nav>
      )}

      <div className="tb-header-right">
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
