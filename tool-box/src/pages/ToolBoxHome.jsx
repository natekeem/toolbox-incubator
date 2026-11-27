import React, { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { apiClient } from '../api/client';
import { useAuth } from '../auth/AuthContext';

export function LoginPage() {
  const { user, devAuthEnabled, devAccounts, loginDevAccount } = useAuth();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');
  const nextUrl = searchParams.get('next') || '/';

  if (user) {
    return (
      <div className="tb-container" style={{ maxWidth: 520 }}>
        <div className="tb-card">
          <h2>이미 로그인되어 있습니다</h2>
          <p style={{ color: 'var(--text-secondary)' }}>
            {user.name} ({user.dept}) 계정으로 인증되었습니다.
          </p>
          <button type="button" className="tb-btn tb-btn-primary" onClick={() => navigate(nextUrl)}>
            계속 이동
          </button>
        </div>
      </div>
    );
  }

  const handleLogin = async (empId) => {
    setBusy(true);
    setErr('');
    try {
      await loginDevAccount(empId);
      navigate(nextUrl, { replace: true });
    } catch (e) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="tb-container" style={{ maxWidth: 560, paddingTop: 48 }}>
      <div className="tb-card">
        <span className="tb-badge">Tool Box SSO 인증 게이트웨이</span>
        <h1 style={{ margin: '12px 0 8px', fontSize: 22 }}>사내 통합 인증 로그인</h1>
        <p style={{ color: 'var(--text-secondary)', marginBottom: 18 }}>
          보호된 사내 도구(PDF Write, CyberChef Studio/Publish, Floating Drop) 및 정적 자산·WebSocket 경로는 모두 서버 측 SSO 인증 후에만 접근 가능합니다.
        </p>

        {err && <div className="tb-alert error">{err}</div>}

        {devAuthEnabled ? (
          <div style={{ display: 'grid', gap: 10 }}>
            <div className="tb-alert warn" style={{ marginBottom: 4 }}>
              <strong>LOCAL VERIFICATION MODE</strong> — 사내 반입 시 실제 AD/OIDC SSO 쿠키 검증으로 대체됩니다. 권한·공유 검증을 위해 사원 계정을 선택하세요.
            </div>
            {devAccounts.map((acc) => (
              <button
                key={acc.id}
                type="button"
                className="tb-btn"
                disabled={busy}
                style={{ justifyContent: 'space-between', padding: '12px 15px' }}
                onClick={() => handleLogin(acc.id)}
              >
                <span>
                  <strong>{acc.name}</strong> · {acc.dept} ({acc.id})
                </span>
                <span className={`tb-badge ${acc.role === 'admin' ? 'warn' : 'ok'}`}>
                  {acc.role === 'admin' ? '관리자' : '임직원'} 로그인 →
                </span>
              </button>
            ))}
          </div>
        ) : (
          <p>사내 SSO 포털을 통해 로그인해 주세요.</p>
        )}
      </div>
    </div>
  );
}

export default function ToolBoxHome() {
  const { user, tools, refreshTools } = useAuth();
  const [toggling, setToggling] = useState('');

  const handleToggle = async (slug, currentEnabled) => {
    setToggling(slug);
    try {
      await apiClient.patch(`/api/tools/${slug}/toggle`, { enabled: !currentEnabled });
      await refreshTools(user?.role === 'admin');
    } finally {
      setToggling('');
    }
  };

  return (
    <div className="tb-container">
      <div style={{ marginBottom: 24 }}>
        <span className="tb-badge ok">2026.11 신규 통합 3종</span>
        <h1 style={{ margin: '10px 0 6px', fontSize: 26, letterSpacing: '-0.5px' }}>
          사내 Tool Box 워크스페이스
        </h1>
        <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
          검증된 공식 오픈소스 엔진을 원본 그대로 보존하면서 사내 SSO 인증, 데이터 경계 보호, 한글 폰트 및 협업 워크플로우를 결합했습니다.
        </p>
      </div>

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(330px, 1fr))',
          gap: 16,
        }}
      >
        {tools.map((tool) => (
          <article key={tool.slug} className="tb-card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8 }}>
              <span style={{ fontSize: 28 }} aria-hidden="true">{tool.icon}</span>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                <span className="tb-badge">{tool.category}</span>
                <span className={`tb-badge ${tool.enabled ? 'ok' : 'danger'}`}>
                  {tool.enabled ? '운영 활성' : '롤백 비활성'}
                </span>
              </div>
            </div>

            <div>
              <h2 style={{ margin: '0 0 6px', fontSize: 18 }}>{tool.name}</h2>
              <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: 13 }}>
                {tool.description}
              </p>
            </div>

            <div
              style={{
                fontSize: 12,
                padding: '10px 12px',
                borderRadius: 10,
                background: 'var(--card-elevated)',
                border: '1px solid var(--border-color)',
                color: 'var(--text-secondary)',
                marginTop: 'auto',
              }}
            >
              <div><strong>데이터 경계:</strong> {tool.data_boundary}</div>
              <div><strong>원본 라이선스:</strong> {tool.license_spdx} · <code>{tool.upstream_sha.slice(0, 10)}</code></div>
            </div>

            <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
              {tool.enabled ? (
                <Link to={tool.route_path} className="tb-btn tb-btn-primary" style={{ flex: 1 }}>
                  도구 열기 →
                </Link>
              ) : (
                <button type="button" className="tb-btn" disabled style={{ flex: 1 }}>
                  비활성화됨 (Feature Flag OFF)
                </button>
              )}

              {user?.role === 'admin' && (
                <button
                  type="button"
                  className={`tb-btn ${tool.enabled ? 'tb-btn-danger' : ''}`}
                  disabled={toggling === tool.slug}
                  onClick={() => handleToggle(tool.slug, tool.enabled)}
                  title="도구별 독립 Feature Flag 롤백/활성화"
                >
                  {tool.enabled ? '비활성화' : '재활성화'}
                </button>
              )}
            </div>
          </article>
        ))}
      </div>
    </div>
  );
}
