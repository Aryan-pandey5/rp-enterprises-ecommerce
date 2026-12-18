/**
 * Stale-While-Revalidate (SWR) sessionStorage cache & central invalidation helper.
 * Renders cached data instantly on page navigation while fresh data refreshes silently in background.
 */

const PREFIX = 'rp_swr_v1:';
const DEFAULT_TTL_MS = 5 * 60 * 1000; // 5 minutes

export const CACHE_KEYS = {
  ADMIN_DASHBOARD: 'admin_dashboard',
  ADMIN_PRODUCTS: 'admin_products',
  ADMIN_CATEGORIES: 'admin_categories',
  ADMIN_ORDERS: 'admin_orders',
  ADMIN_STOCK: 'admin_stock',
  ADMIN_CUSTOMERS: 'admin_customers',
  ADMIN_GSM_PRICES: 'admin_gsm_prices',
  SHOP_CATEGORIES: 'shop_categories',
  SHOP_PRODUCTS: 'shop_products',
  PUBLIC_GSM_PRICES: 'public_gsm_prices',
  PRODUCT_DETAIL: 'product_detail',
  MY_ORDERS: 'my_orders',
};

export const getCachedData = (key, ttlMs = DEFAULT_TTL_MS) => {
  try {
    const raw = sessionStorage.getItem(`${PREFIX}${key}`);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return null;
    if (Date.now() - parsed.ts > ttlMs) {
      sessionStorage.removeItem(`${PREFIX}${key}`);
      return null;
    }
    return parsed.data ?? null;
  } catch {
    return null;
  }
};

export const setCachedData = (key, data) => {
  try {
    sessionStorage.setItem(
      `${PREFIX}${key}`,
      JSON.stringify({ ts: Date.now(), data })
    );
  } catch {
    // Ignore sessionStorage quota or private-mode restriction errors
  }
};

export const invalidateCacheKeys = (prefixes = []) => {
  if (!Array.isArray(prefixes) || prefixes.length === 0) return;
  try {
    const fullPrefixes = prefixes.map((p) => `${PREFIX}${p}`);
    const keysToRemove = [];
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const k = sessionStorage.key(i);
      if (k && fullPrefixes.some((fp) => k.startsWith(fp))) {
        keysToRemove.push(k);
      }
    }
    keysToRemove.forEach((k) => sessionStorage.removeItem(k));
  } catch {
    // Ignore storage access errors
  }
};

export const invalidateAllStoreCache = () => {
  try {
    const keysToRemove = [];
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const k = sessionStorage.key(i);
      if (k && k.startsWith(PREFIX)) {
        keysToRemove.push(k);
      }
    }
    keysToRemove.forEach((k) => sessionStorage.removeItem(k));
  } catch {
    // Ignore storage access errors
  }
};

export const invalidateProductCaches = () => {
  invalidateCacheKeys([
    CACHE_KEYS.ADMIN_PRODUCTS,
    CACHE_KEYS.SHOP_PRODUCTS,
    CACHE_KEYS.PRODUCT_DETAIL,
    CACHE_KEYS.ADMIN_STOCK,
    CACHE_KEYS.ADMIN_DASHBOARD,
    CACHE_KEYS.ADMIN_CATEGORIES,
    CACHE_KEYS.SHOP_CATEGORIES,
  ]);
};

export const invalidateCategoryCaches = () => {
  invalidateCacheKeys([
    CACHE_KEYS.ADMIN_CATEGORIES,
    CACHE_KEYS.SHOP_CATEGORIES,
    CACHE_KEYS.ADMIN_PRODUCTS,
    CACHE_KEYS.SHOP_PRODUCTS,
    CACHE_KEYS.ADMIN_STOCK,
  ]);
};

export const invalidateOrderCaches = () => {
  invalidateCacheKeys([
    CACHE_KEYS.ADMIN_ORDERS,
    CACHE_KEYS.MY_ORDERS,
    CACHE_KEYS.ADMIN_DASHBOARD,
    CACHE_KEYS.ADMIN_CUSTOMERS,
    CACHE_KEYS.ADMIN_STOCK,
    CACHE_KEYS.ADMIN_PRODUCTS,
    CACHE_KEYS.SHOP_PRODUCTS,
    CACHE_KEYS.PRODUCT_DETAIL,
  ]);
};

export const invalidateStockCaches = () => {
  invalidateCacheKeys([
    CACHE_KEYS.ADMIN_STOCK,
    CACHE_KEYS.ADMIN_PRODUCTS,
    CACHE_KEYS.SHOP_PRODUCTS,
    CACHE_KEYS.PRODUCT_DETAIL,
    CACHE_KEYS.ADMIN_DASHBOARD,
  ]);
};

export const invalidateCustomerCaches = () => {
  invalidateCacheKeys([
    CACHE_KEYS.ADMIN_CUSTOMERS,
    CACHE_KEYS.ADMIN_DASHBOARD,
  ]);
};

export const invalidateGsmCaches = () => {
  invalidateCacheKeys([
    CACHE_KEYS.ADMIN_GSM_PRICES,
    CACHE_KEYS.PUBLIC_GSM_PRICES,
    CACHE_KEYS.ADMIN_PRODUCTS,
    CACHE_KEYS.SHOP_PRODUCTS,
    CACHE_KEYS.PRODUCT_DETAIL,
  ]);
};
