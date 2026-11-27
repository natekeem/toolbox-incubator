import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { apiClient } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [devAuthEnabled, setDevAuthEnabled] = useState(false);
  const [devAccounts, setDevAccounts] = useState([]);
  const [tools, setTools] = useState([]);
  const [theme, setThemeState] = useState(() => localStorage.getItem('tb.theme') || 'dark');

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('tb.theme', theme);
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => (prev === 'dark' ? 'light' : 'dark'));
  }, []);

  const refreshTools = useCallback(async (isAdmin = false) => {
    try {
      const res = await apiClient.get(`/api/tools${isAdmin ? '?include_disabled=true' : ''}`);
      setTools(res.tools || []);
    } catch {
      setTools([]);
    }
  }, []);

  const refreshAuth = useCallback(async () => {
    setLoading(true);
    try {
      const data = await apiClient.get('/api/auth/me');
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

  const loginDevAccount = useCallback(async (userId) => {
    const res = await apiClient.post('/api/auth/dev-login', { user_id: userId });
    setUser(res.user);
    await refreshTools(res.user?.role === 'admin');
    return res.user;
  }, [refreshTools]);

  const logout = useCallback(async () => {
    await apiClient.post('/api/auth/logout', {});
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
        theme,
        toggleTheme,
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
      <div className="tb-container" style={{ textAlign: 'center', paddingTop: 80 }}>
        사내 SSO 세션을 확인하고 있습니다…
      </div>
    );
  }

  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }

  return children;
}
