// DEV HARNESS — 이식 시 복사 대상이 아님 (이식 대상 ToolBox의 AuthContext 사용)
import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import client, { setAuthToken } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [devAuthEnabled, setDevAuthEnabled] = useState(false);
  const [devAccounts, setDevAccounts] = useState([]);
  const [tools, setTools] = useState([]);

  const refreshTools = useCallback(async (isAdmin = false) => {
    try {
      const res = await client.get(`/api/tools${isAdmin ? '?include_disabled=true' : ''}`, {
        skipAuthRedirect: true,
      });
      const data = res && 'data' in res ? res.data : res;
      setTools(data?.tools || []);
    } catch {
      setTools([]);
    }
  }, []);

  const refreshAuth = useCallback(async () => {
    setLoading(true);
    try {
      const data = await client.get('/api/auth/me', { skipAuthRedirect: true });
      setUser(data.user || null);
      setDevAuthEnabled(Boolean(data.dev_auth_enabled));
      setDevAccounts(data.dev_accounts || []);
      if (data.user) {
        await refreshTools(data.user.role === 'admin');
      } else {
        setTools([]);
      }
    } catch {
      setUser(null);
      setTools([]);
    } finally {
      setLoading(false);
    }
  }, [refreshTools]);

  useEffect(() => {
    refreshAuth();
  }, [refreshAuth]);

  const loginDevAccount = useCallback(
    async (userId) => {
      const res = await client.post('/api/auth/dev-login', { user_id: userId });
      if (res.token) setAuthToken(res.token);
      setUser(res.user);
      await refreshTools(res.user?.role === 'admin');
      return res.user;
    },
    [refreshTools]
  );

  const logout = useCallback(async () => {
    await client.post('/api/auth/logout', {});
    setAuthToken(null);
    setUser(null);
    setTools([]);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        devAuthEnabled,
        devAccounts,
        tools,
        refreshTools,
        refreshAuth,
        loginDevAccount,
        logout,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}

export function ProtectedRoute({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="tb-container">
        SSO 세션을 확인하고 있습니다…
      </div>
    );
  }

  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  return children;
}
