import React, { createContext, useContext, useState, useEffect, useCallback } from 'react';

const AuthContext = createContext();

const TOKEN_KEY = 'bpmn_auth_token';

const parseJsonResponse = async (response) => {
  try {
    const text = await response.text();
    if (!text) {
      return {};
    }
    try {
      return JSON.parse(text);
    } catch {
      return { detail: text || response.statusText || 'Unexpected server response format.' };
    }
  } catch (err) {
    return { detail: response.statusText || 'Failed to read server response.' };
  }
};

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(() => localStorage.getItem(TOKEN_KEY) || null);
  const [isLoading, setIsLoading] = useState(true);
  const [authView, setAuthView] = useState('login'); // 'login' or 'signup'
  const [authSuccessMessage, setAuthSuccessMessage] = useState('');

  // Validate existing token on mount
  useEffect(() => {
    let isMounted = true;

    const validateToken = async () => {
      const storedToken = localStorage.getItem(TOKEN_KEY);
      if (!storedToken) {
        if (isMounted) {
          setUser(null);
          setIsLoading(false);
        }
        return;
      }

      try {
        const response = await fetch('/api/auth/me', {
          headers: {
            'Authorization': `Bearer ${storedToken}`
          }
        });

        if (response.ok) {
          const userData = await parseJsonResponse(response);
          if (isMounted) {
            setUser(userData);
            setToken(storedToken);
          }
        } else {
          // Token invalid or expired
          localStorage.removeItem(TOKEN_KEY);
          if (isMounted) {
            setUser(null);
            setToken(null);
          }
        }
      } catch (err) {
        console.error('Failed to validate auth token:', err);
      } finally {
        if (isMounted) {
          setIsLoading(false);
        }
      }
    };

    validateToken();

    return () => {
      isMounted = false;
    };
  }, []);

  const login = async (email, password) => {
    let response;
    try {
      response = await fetch('/api/auth/login', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ email, password })
      });
    } catch (networkErr) {
      throw new Error('Unable to connect to the authentication server. Please check your network connection.');
    }

    const data = await parseJsonResponse(response);

    if (!response.ok) {
      throw new Error(data.detail || 'Login failed. Please check your credentials.');
    }

    if (!data.access_token || !data.user) {
      throw new Error('Invalid authentication response received from server.');
    }

    localStorage.setItem(TOKEN_KEY, data.access_token);
    setToken(data.access_token);
    setUser(data.user);
    setAuthSuccessMessage('');
    return data;
  };

  const signup = async (name, email, password) => {
    let response;
    try {
      response = await fetch('/api/auth/signup', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json'
        },
        body: JSON.stringify({ name, email, password })
      });
    } catch (networkErr) {
      throw new Error('Unable to connect to the authentication server. Please check your network connection.');
    }

    const data = await parseJsonResponse(response);

    if (!response.ok) {
      throw new Error(data.detail || 'Account registration failed.');
    }

    // Account created successfully. Do NOT store token or authenticate user automatically.
    return data;
  };

  const logout = useCallback(() => {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
    setUser(null);
    setAuthSuccessMessage('');
    setAuthView('login');
  }, []);

  // Authenticated fetch wrapper that attaches Authorization Bearer header
  const authFetch = useCallback(async (url, options = {}) => {
    const headers = { ...(options.headers || {}) };
    
    const currentToken = token || localStorage.getItem(TOKEN_KEY);
    if (currentToken) {
      headers['Authorization'] = `Bearer ${currentToken}`;
    }

    const response = await fetch(url, {
      ...options,
      headers
    });

    if (response.status === 401) {
      // Token is invalid/expired
      logout();
      throw new Error('Your session has expired. Please log in again.');
    }

    return response;
  }, [token, logout]);

  const value = {
    user,
    token,
    isAuthenticated: !!user && !!token,
    isLoading,
    authView,
    setAuthView,
    authSuccessMessage,
    setAuthSuccessMessage,
    login,
    signup,
    logout,
    authFetch
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
