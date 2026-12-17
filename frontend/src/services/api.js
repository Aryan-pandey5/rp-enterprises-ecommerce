// Centralized API configuration and reusable API request helpers for R.P. Enterprises.

export const API_BASE_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api').replace(/\/$/, '');

/**
 * Normalizes image & media URLs across development and production environments.
 * Handles relative paths (/media/...), full URLs (http/https), blob preview URLs, data URLs, and nulls.
 * Automatically injects Cloudinary CDN transformations (WebP auto-format, quality auto, responsive width).
 * @param {string} url - Image URL string from API or file preview
 * @param {object} options - Optional resizing parameters (e.g. { width: 600 })
 * @returns {string|null} - Formatted absolute or blob image URL, or null if empty
 */
export const getMediaUrl = (url, options = {}) => {
  if (!url) return null;
  if (typeof url !== 'string') return null;
  let trimmed = url.trim();
  if (!trimmed) return null;

  if (trimmed.startsWith('blob:') || trimmed.startsWith('data:')) {
    return trimmed;
  }

  // Optimize Cloudinary URLs with dynamic CDN transformations (WebP auto format, auto quality compression, responsive width)
  if (trimmed.includes('res.cloudinary.com') && trimmed.includes('/upload/')) {
    const width = options.width || 800;
    if (!trimmed.includes('/upload/f_auto') && !trimmed.includes('/upload/q_auto')) {
      trimmed = trimmed.replace(
        '/upload/',
        `/upload/f_auto,q_auto,w_${width},c_limit/`
      );
    }
  }

  const backendOrigin = API_BASE_URL.replace(/\/api\/?$/, '');
  const isProdBackend = !backendOrigin.includes('localhost') && !backendOrigin.includes('127.0.0.1');

  // Fix legacy or local DB URLs containing localhost / 127.0.0.1 when running against production backend
  if ((trimmed.includes('127.0.0.1') || trimmed.includes('localhost')) && isProdBackend) {
    const pathIndex = trimmed.indexOf('/media/');
    if (pathIndex !== -1) {
      trimmed = trimmed.substring(pathIndex);
    }
  }

  // Prepend backend origin if relative path
  if (!trimmed.startsWith('http://') && !trimmed.startsWith('https://')) {
    const cleanPath = trimmed.startsWith('/') ? trimmed : `/${trimmed}`;
    trimmed = `${backendOrigin}${cleanPath}`;
  }

  // Enforce HTTPS if frontend page is served over HTTPS to avoid Mixed Content browser blocking
  if (typeof window !== 'undefined' && window.location && window.location.protocol === 'https:') {
    if (trimmed.startsWith('http://') && !trimmed.includes('localhost') && !trimmed.includes('127.0.0.1')) {
      trimmed = trimmed.replace(/^http:\/\//i, 'https://');
    }
  }

  return trimmed;
};

/**
 * Retrieves the stored access token from localStorage.
 */
export const getAuthToken = () => localStorage.getItem('rp_access_token');

/**
 * Helper to fetch data with automatic authorization headers.
 * @param {string} endpoint - The API endpoint starting with '/'
 * @param {object} options - Fetch configuration options
 */
export const apiFetch = async (endpoint, options = {}) => {
  let token = getAuthToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...options.headers,
  };

  let response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers,
  });

  // Silent automatic token refresh if 401 Unauthorized occurs on a protected endpoint
  if (response.status === 401 && !endpoint.includes('/auth/login') && !endpoint.includes('/auth/token/refresh')) {
    const refreshToken = localStorage.getItem('rp_refresh_token');
    if (refreshToken) {
      try {
        const refreshRes = await fetch(`${API_BASE_URL}/auth/token/refresh/`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh: refreshToken }),
        });
        if (refreshRes.ok) {
          const refreshData = await refreshRes.json();
          if (refreshData.access) {
            localStorage.setItem('rp_access_token', refreshData.access);
            if (refreshData.refresh) {
              localStorage.setItem('rp_refresh_token', refreshData.refresh);
            }
            headers.Authorization = `Bearer ${refreshData.access}`;
            response = await fetch(`${API_BASE_URL}${endpoint}`, {
              ...options,
              headers,
            });
          }
        }
      } catch {
        // Fall back to original 401 response
      }
    }
  }

  return response;
};

/**
 * Safely parses fetch Response objects without throwing syntax errors on HTML/non-JSON responses.
 * Returns { ok, status, data, error }.
 */
export const safeParseResponse = async (res) => {
  if (!res) {
    return { ok: false, status: 0, data: null, error: 'No response from server.' };
  }

  const contentType = res.headers?.get('content-type') || '';
  if (contentType.includes('application/json')) {
    try {
      const data = await res.json();
      const errorMsg = res.ok ? null : (data?.error || data?.detail || 'Request failed.');
      return { ok: res.ok, status: res.status, data, error: errorMsg };
    } catch {
      // JSON parsing failed despite content-type header
    }
  }

  // Handle non-JSON responses (HTML 500 error page from Django, 502/503 from Gateway, 404 HTML, etc.)
  let friendlyMessage = 'Authentication failed. Please check your credentials.';

  if (res.status === 500) {
    friendlyMessage = 'Server error (500): Database or service is temporarily unavailable. Please try again in a few seconds.';
  } else if (res.status === 502 || res.status === 503 || res.status === 504) {
    friendlyMessage = `Backend server is temporarily unavailable (${res.status}). The service may be waking up, please try again in a few seconds.`;
  } else if (res.status === 404) {
    friendlyMessage = 'API endpoint not found (404). Please verify that the backend URL is properly configured.';
  } else if (!res.ok) {
    friendlyMessage = `Server request failed with status ${res.status}.`;
  }

  return {
    ok: res.ok,
    status: res.status,
    data: { error: friendlyMessage },
    error: friendlyMessage,
  };
};

// Auth API endpoints
export const authService = {
  me: () => apiFetch('/auth/me/'),
  login: (mobileNumber, password) =>
    fetch(`${API_BASE_URL}/auth/login/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mobile_number: mobileNumber, password }),
    }),
  signup: (payload) =>
    fetch(`${API_BASE_URL}/auth/register/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }),
  adminLogin: (username, password) =>
    fetch(`${API_BASE_URL}/auth/admin/login/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: username.trim(), password }),
    }),
  requestPasswordReset: (email) =>
    fetch(`${API_BASE_URL}/auth/password-reset/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email }),
    }),
  confirmPasswordReset: (uidb64, token, password, confirmPassword) =>
    fetch(`${API_BASE_URL}/auth/password-reset/confirm/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ uidb64, token, password, confirm_password: confirmPassword }),
    }),
  changePassword: (oldPassword, newPassword, confirmPassword) =>
    apiFetch('/auth/change-password/', {
      method: 'POST',
      body: JSON.stringify({
        old_password: oldPassword,
        new_password: newPassword,
        confirm_password: confirmPassword,
      }),
    }),
};


// Product API endpoints
export const productService = {
  getAll: (params = '') => apiFetch(`/products/${params ? `?${params}` : ''}`),
  getById: (id) => apiFetch(`/products/${id}/`),
};

// Order API endpoints
export const orderService = {
  create: (orderData) =>
    apiFetch('/orders/', {
      method: 'POST',
      body: JSON.stringify(orderData),
    }),
  getMyOrders: () => apiFetch('/orders/'),
  getById: (id) => apiFetch(`/orders/${id}/`),
};

// Customer API endpoints
export const customerService = {
  getProfile: () => apiFetch('/auth/me/'),
};

export default apiFetch;
