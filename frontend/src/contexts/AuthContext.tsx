import React, { createContext, useContext, useState, useEffect } from 'react';
import { apiClient } from '../api/client';
import { useQueryClient } from '@tanstack/react-query';

const API_URL = '/api/auth';

interface User {
  id: number;
  username: string;
  email: string;
  full_name?: string;
  is_active: boolean;
  is_admin: boolean;
  created_at: string;
  last_login?: string;
}

interface AuthContextType {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (username: string, password: string) => Promise<void>;
  register: (username: string, email: string, password: string, fullName?: string) => Promise<void>;
  logout: () => void;
  isAuthenticated: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const query = useQueryClient();
  const logout = React.useCallback(() => {
    localStorage.removeItem('token');
    localStorage.removeItem('user');
    setToken(null);
    setUser(null);
    query.clear();
  }, [query]);

  useEffect(() => {
    let active = true;
    window.addEventListener('session-expired', logout);
    const stored = localStorage.getItem('token');
    if (!stored) setLoading(false);
    else apiClient.get('/api/auth/me').then(({data}) => {
      if (active && stored === localStorage.getItem('token')) {
        setToken(stored);
        setUser(data);
      }
    }).catch(() => { if(active) logout(); }).finally(() => { if(active) setLoading(false); });
    return () => { active = false; window.removeEventListener('session-expired', logout); };
  }, [logout]);

  const login = async (username: string, password: string) => {
    const formData = new FormData();
    formData.append('username', username);
    formData.append('password', password);

    const response = await apiClient.post(`${API_URL}/login`, formData);
    const { user: userData, token: tokenData } = response.data;

    setUser(userData);
    setToken(tokenData.access_token);

    // Persist to localStorage
    localStorage.setItem('token', tokenData.access_token);
    localStorage.setItem('user', JSON.stringify(userData));

  };

  const register = async (
    username: string,
    email: string,
    password: string,
    fullName?: string
  ) => {
    const response = await apiClient.post(`${API_URL}/register`, {
      username,
      email,
      password,
      full_name: fullName,
    });

    const { user: userData, token: tokenData } = response.data;

    setUser(userData);
    setToken(tokenData.access_token);

    // Persist to localStorage
    localStorage.setItem('token', tokenData.access_token);
    localStorage.setItem('user', JSON.stringify(userData));

  };

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        loading,
        login,
        register,
        logout,
        isAuthenticated: !!user && !!token,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};
