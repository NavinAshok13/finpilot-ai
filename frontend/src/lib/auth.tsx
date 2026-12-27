import React, { createContext, useContext, useEffect, useState } from 'react';
import { apiFetch, clearTokens, getAccessToken, getRefreshToken, setTokens } from './api';
import { User } from './types';

interface AuthContextValue {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (fullName: string, email: string, password: string, currency?: string) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  darkMode: boolean;
  toggleDarkMode: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [darkMode, setDarkMode] = useState<boolean>(() => localStorage.getItem('finpilot_theme') === 'dark');

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
    localStorage.setItem('finpilot_theme', darkMode ? 'dark' : 'light');
  }, [darkMode]);

  const refreshUser = async () => {
    try {
      const me = await apiFetch<User>('/auth/me');
      setUser(me);
    } catch {
      clearTokens();
      setUser(null);
    }
  };

  useEffect(() => {
    (async () => {
      if (getAccessToken() || getRefreshToken()) {
        await refreshUser();
      }
      setLoading(false);
    })();
  }, []);

  const login = async (email: string, password: string) => {
    const res = await apiFetch<{ access_token: string; refresh_token: string; user: User }>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    setTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    return res.user;
  };

  const register = async (fullName: string, email: string, password: string, currency = 'INR') => {
    const res = await apiFetch<{ access_token: string; refresh_token: string; user: User }>('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ full_name: fullName, email, password, preferred_currency: currency }),
    });
    setTokens(res.access_token, res.refresh_token);
    setUser(res.user);
    return res.user;
  };

  const logout = async () => {
    try {
      await apiFetch('/auth/logout', {
        method: 'POST',
        body: JSON.stringify({ refresh_token: getRefreshToken() }),
      });
    } catch {
      // ignore network errors on logout
    }
    clearTokens();
    setUser(null);
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        login,
        register,
        logout,
        refreshUser,
        darkMode,
        toggleDarkMode: () => setDarkMode((d) => !d),
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
