import React, { createContext, useState, useEffect, useContext } from 'react';
import { API_BASE_URL, safeParseResponse } from '../services/api';
import { invalidateAllStoreCache } from '../utils/swrCache';

const AuthContext = createContext(null);

const safeStorageGet = (key) => {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
};

const safeStorageSet = (key, value) => {
  try {
    localStorage.setItem(key, value);
  } catch {
    // Ignore storage quota/private mode failures
  }
};

const safeStorageRemove = (key) => {
  try {
    localStorage.removeItem(key);
  } catch {
    // Ignore storage errors
  }
};

export const AuthProvider = ({ children }) => {
  const [accessToken, setAccessToken] = useState(() => safeStorageGet('rp_access_token'));
  const [refreshToken, setRefreshToken] = useState(() => safeStorageGet('rp_refresh_token'));
  const [user, setUser] = useState(() => {
    try {
      const token = safeStorageGet('rp_access_token');
      const savedUser = safeStorageGet('rp_user');
      return token && savedUser ? JSON.parse(savedUser) : null;
    } catch {
      return null;
    }
  });
  const [loading, setLoading] = useState(true);

  // Logout handler
  const performLogout = () => {
    safeStorageRemove('rp_access_token');
    safeStorageRemove('rp_refresh_token');
    safeStorageRemove('rp_user');
    invalidateAllStoreCache();
    setAccessToken(null);
    setRefreshToken(null);
    setUser(null);
  };

  // Initialize & verify auth state on app load
  useEffect(() => {
    const initAuth = async () => {
      const storedToken = safeStorageGet('rp_access_token');
      if (!storedToken) {
        if (safeStorageGet('rp_user') || safeStorageGet('rp_refresh_token')) {
          performLogout();
        }
        setLoading(false);
        return;
      }

      try {
        const res = await fetch(`${API_BASE_URL}/auth/me/`, {
          headers: {
            'Authorization': `Bearer ${storedToken}`,
            'Content-Type': 'application/json',
          },
        });
        const { ok, data } = await safeParseResponse(res);
        if (ok && data?.user) {
          setUser(data.user);
          safeStorageSet('rp_user', JSON.stringify(data.user));
        } else if (res.status === 401) {
          // Attempt silent token refresh before logging out
          const storedRefresh = safeStorageGet('rp_refresh_token');
          if (storedRefresh) {
            try {
              const refreshRes = await fetch(`${API_BASE_URL}/auth/token/refresh/`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ refresh: storedRefresh }),
              });
              const refreshParsed = await safeParseResponse(refreshRes);
              if (refreshParsed.ok && refreshParsed.data?.access) {
                const newAccess = refreshParsed.data.access;
                safeStorageSet('rp_access_token', newAccess);
                setAccessToken(newAccess);
                if (refreshParsed.data.refresh) {
                  safeStorageSet('rp_refresh_token', refreshParsed.data.refresh);
                  setRefreshToken(refreshParsed.data.refresh);
                }
                const retryRes = await fetch(`${API_BASE_URL}/auth/me/`, {
                  headers: {
                    'Authorization': `Bearer ${newAccess}`,
                    'Content-Type': 'application/json',
                  },
                });
                const retryParsed = await safeParseResponse(retryRes);
                if (retryParsed.ok && retryParsed.data?.user) {
                  setUser(retryParsed.data.user);
                  safeStorageSet('rp_user', JSON.stringify(retryParsed.data.user));
                  setLoading(false);
                  return;
                }
              }
            } catch (refreshErr) {
              console.warn('Silent token refresh failed:', refreshErr);
            }
          }
          performLogout();
        }
      } catch (err) {
        console.warn('Auth verification network error:', err);
      }
      setLoading(false);
    };

    initAuth();
  }, []);

  // Save tokens and user data synchronously to localStorage and React state
  const saveAuthData = (tokenData, userData) => {
    invalidateAllStoreCache();
    safeStorageSet('rp_access_token', tokenData.access);
    safeStorageSet('rp_refresh_token', tokenData.refresh);
    safeStorageSet('rp_user', JSON.stringify(userData));
    setAccessToken(tokenData.access);
    setRefreshToken(tokenData.refresh);
    setUser(userData);
  };

  // Standard Login handler (Customer / General Login)
  const login = async (mobileOrUsername, password) => {
    try {
      // 1. First attempt login via customer endpoint
      const res = await fetch(`${API_BASE_URL}/auth/login/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ mobile_number: mobileOrUsername.trim(), password }),
      });

      const parsed = await safeParseResponse(res);

      if (parsed.ok && parsed.data?.tokens) {
        saveAuthData(parsed.data.tokens, parsed.data.user);
        return { success: true, user: parsed.data.user };
      }

      // 2. If customer login fails (e.g. 400/401), attempt admin endpoint as fallback
      if (res.status === 400 || res.status === 401) {
        const adminRes = await fetch(`${API_BASE_URL}/auth/admin/login/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ username: mobileOrUsername.trim(), password }),
        });

        const adminParsed = await safeParseResponse(adminRes);

        if (adminParsed.ok && adminParsed.data?.tokens) {
          saveAuthData(adminParsed.data.tokens, adminParsed.data.user);
          return { success: true, user: adminParsed.data.user };
        }

        if (adminParsed.error && adminRes.status !== 401 && adminRes.status !== 400) {
          throw new Error(adminParsed.error);
        }
      }

      throw new Error(parsed.data?.error || parsed.error || 'Login failed. Please check your credentials.');
    } catch (err) {
      return { success: false, error: err.message };
    }
  };

  // Dedicated Admin Login handler
  const adminLogin = async (username, password) => {
    try {
      const res = await fetch(`${API_BASE_URL}/auth/admin/login/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username: username.trim(), password }),
      });

      const parsed = await safeParseResponse(res);

      if (!parsed.ok || !parsed.data?.tokens) {
        throw new Error(parsed.data?.error || parsed.error || 'Admin authentication failed.');
      }

      saveAuthData(parsed.data.tokens, parsed.data.user);
      return { success: true, user: parsed.data.user };
    } catch (err) {
      return { success: false, error: err.message };
    }
  };

  // Signup handler
  const signup = async (formData) => {
    try {
      const res = await fetch(`${API_BASE_URL}/auth/register/`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(formData),
      });

      const parsed = await safeParseResponse(res);

      if (!parsed.ok || !parsed.data?.tokens) {
        let errorMsg = parsed.error || 'Registration failed.';
        const data = parsed.data;
        if (data) {
          if (data.error) errorMsg = data.error;
          else if (data.mobile_number) errorMsg = Array.isArray(data.mobile_number) ? data.mobile_number[0] : data.mobile_number;
          else if (data.confirm_password) errorMsg = Array.isArray(data.confirm_password) ? data.confirm_password[0] : data.confirm_password;
          else if (data.password) errorMsg = Array.isArray(data.password) ? data.password[0] : data.password;
          else if (data.name) errorMsg = Array.isArray(data.name) ? data.name[0] : data.name;
          else if (data.address) errorMsg = Array.isArray(data.address) ? data.address[0] : data.address;
          else if (typeof data === 'object') errorMsg = Object.values(data).flat().join(' ');
        }
        throw new Error(errorMsg);
      }

      saveAuthData(parsed.data.tokens, parsed.data.user);
      return { success: true, user: parsed.data.user };
    } catch (err) {
      return { success: false, error: err.message };
    }
  };

  // Update Profile handler
  const updateProfile = async (updatedData) => {
    try {
      const res = await fetch(`${API_BASE_URL}/auth/profile/`, {
        method: 'PUT',
        headers: {
          'Authorization': `Bearer ${accessToken}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(updatedData),
      });

      const parsed = await safeParseResponse(res);
      if (!parsed.ok) throw new Error(parsed.data?.detail || parsed.data?.error || parsed.error || 'Failed to update profile.');

      const updatedUser = {
        ...user,
        name: parsed.data.profile.name,
        email: parsed.data.profile.email ?? user?.email,
        mobile_number: parsed.data.profile.mobile_number,
        address: parsed.data.profile.address,
      };

      setUser(updatedUser);
      localStorage.setItem('rp_user', JSON.stringify(updatedUser));
      return { success: true, message: parsed.data.message };
    } catch (err) {
      return { success: false, error: err.message };
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        accessToken,
        refreshToken,
        loading,
        saveAuthData,
        login,
        adminLogin,
        signup,
        updateProfile,
        logout: performLogout,
        isAuthenticated: Boolean(user && accessToken),
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);
