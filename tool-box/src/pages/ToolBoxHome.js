import { maskingMenu } from '../features/masking-policy/SecurityMasking';
// DEV HARNESS — 이식 시 복사 대상이 아님 (이식 대상 ToolBox의 홈/로그인 페이지 사용)
import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import client from '../api/client';
import { useAuth } from '../auth/AuthContext';
import { TOOL_CATEGORY_MAP } from '../data/tools';

export function LoginPage() {
  const { user, devAuthEnabled, devAccounts, loginDevAccount } = useAuth();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const nextUrl = searchParams.get('next') || '/';

  if (user) {
    return (
      <div className="tb-container">
        <div className="tb-card">
          <h2>이미 로그인되어 있습니다</h2>
          <p>{user.name} ({user.dept}) 계정으로 인증되었습니다.</p>
          <button type="button" className="tb-btn tb-btn-primary" onClick={() => navigate(nextUrl)}>
            계속 이동
          </button>
        </div>
      </div>
    );
  }

  const handleLogin = async (userId) => {
    setBusy(true);
    setErr('');
    try {
      await loginDevAccount(userId);
      navigate(nextUrl, { replace: true });
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="tb-container">
      <div className="tb-card">
        <span className="tb-badge">Tool Box SSO 인증 게이트웨이 (DEV HARNESS)</span>
        <h1>통합 인증 로그인</h1>
        <p>
          보호된 도구(PDF Write, CyberChef Studio/Publish, Floating Drop) 및 정적 자산·WebSocket 경로는 모두 서버 측 SSO 인증 후에만 접근 가능합니다.
        </p>

        {err && <div className="tb-alert error">{err}</div>}

        {devAuthEnabled ? (
          <div className="tb-field">
            <div className="tb-alert warn">
              <strong>LOCAL DEV HARNESS MODE</strong> — 이식 시 이식 대상 ToolBox의 SSO 인증으로 대체됩니다.
            </div>
            {devAccounts.map((acc) => (
              <button
                key={acc.id}
                type="button"
                className="tb-btn"
                disabled={busy}
                onClick={() => handleLogin(acc.id)}
              >
                <span>
                  <strong>{acc.name}</strong> · {acc.dept} ({acc.id})
                </span>
                <span className={`tb-badge ${acc.role === 'admin' ? 'warn' : 'ok'}`}>
                  {acc.role === 'admin' ? '관리자' : '사용자'} 로그인 →
                </span>
              </button>
            ))}
          </div>
        ) : (
          <p>SSO 포털을 통해 로그인해 주세요.</p>
        )}
      </div>
    </div>
  );
}

export default function ToolBoxHome() {
  const { user, tools, refreshTools } = useAuth();
  const menu = maskingMenu(tools);
  const [toggling, setToggling] = useState('');

  const handleToggle = async (toolId, currentStatus) => {
    setToggling(toolId);
    try {
      const nextStatus = currentStatus === 'active' ? 'inactive' : 'active';
      await client.put(`/api/tools/${encodeURIComponent(toolId)}/toggle`, { status: nextStatus });
      await refreshTools(user?.role === 'admin');
    } finally {
      setToggling('');
    }
  };

  return (
    <div className="tb-container">
      <div className="tool-layout-header">
        <span className="tb-badge ok">ToolBox Incubator · {menu.length}종 도구</span>
        <h1 className="tool-layout-title">Tool Box 워크스페이스</h1>
        <p className="tool-layout-desc">
          카탈로그는 DB(`tool_registry`)에서 조회되며, 각 도구는 이식 대상 표준 계약(ToolLayout + useToolEvent + 라이트 테마)을 따릅니다.
        </p>
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(330px, 1fr))',
          gap: 16,
        }}
      >
        {menu.map((tool) => {
          const id = tool.tool_id || tool.slug;
          const isActive = tool.status === 'active' || tool.enabled;
          return (
            <article key={id} className="tb-card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
                <span style={{ fontSize: 28 }} aria-hidden="true">{tool.icon}</span>
                <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                  <span className="tb-badge">{TOOL_CATEGORY_MAP[tool.category] || tool.category}</span>
                  <span className={`tb-badge ${isActive ? 'ok' : 'danger'}`}>
                    {isActive ? '운영 활성' : '비활성'}
                  </span>
                </div>
              </div>

              <div>
                <h2 style={{ margin: '0 0 6px', fontSize: 18 }}>{tool.name}</h2>
                <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: 13 }}>
                  {tool.description}
                </p>
              </div>

              <div style={{ display: 'flex', gap: 8, alignItems: 'center', marginTop: 'auto' }}>
                {isActive ? (
                  <Link to={tool.route_path} className="tb-btn tb-btn-primary" style={{ flex: 1 }}>
                    도구 열기 →
                  </Link>
                ) : (
                  <button type="button" className="tb-btn" disabled style={{ flex: 1 }}>
                    비활성화됨
                  </button>
                )}

                 {user?.role === 'admin' && (tool.masking || [tool]).map(entry => {
                  const active = entry.status === 'active' || entry.enabled;
                  return <button key={entry.tool_id} type="button" className="tb-btn"
                    disabled={toggling === entry.tool_id}
                    onClick={() => handleToggle(entry.tool_id, active ? 'active' : 'inactive')}>
                    {tool.masking && (entry.tool_id === 'text-masking' ? '텍스트 ' : '이미지 ')}
                    {active ? '비활성화' : '재활성화'}
                  </button>;
                })}
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
