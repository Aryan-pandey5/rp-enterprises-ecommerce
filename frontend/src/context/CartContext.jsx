import React, { createContext, useState, useEffect, useContext } from 'react';
import { useAuth } from './AuthContext';
import { apiFetch, getAuthToken, safeParseResponse } from '../services/api';

const CartContext = createContext(null);

export const CartProvider = ({ children }) => {
  const { accessToken, isAuthenticated, logout } = useAuth();
  const [cart, setCart] = useState({ items: [], total_items: 0, subtotal: 0.0 });
  const [loading, setLoading] = useState(false);

  // Fetch cart whenever user becomes authenticated
  const fetchCart = async () => {
    if (!getAuthToken()) return;
    setLoading(true);
    try {
      const res = await apiFetch('/cart/');
      if (res.status === 401) {
        logout();
        setLoading(false);
        return;
      }
      const { ok, data } = await safeParseResponse(res);
      if (ok && data) {
        setCart(data);
      }
    } catch (err) {
      console.warn('Error fetching cart:', err);
    }
    setLoading(false);
  };

  useEffect(() => {
    if (isAuthenticated && accessToken) {
      fetchCart();
    } else {
      setCart({ items: [], total_items: 0, subtotal: 0.0 });
    }
  }, [isAuthenticated, accessToken]);

  // Add Item to Cart (supports productId, variantId, quantity, gsm)
  const addToCart = async (productId, variantId = null, quantity = 1, gsm = null) => {
    if (!isAuthenticated || !getAuthToken()) {
      return { success: false, unauthenticated: true, error: 'Please login to add items to cart.' };
    }

    try {
      const res = await apiFetch('/cart/items/', {
        method: 'POST',
        body: JSON.stringify({
          product_id: productId,
          variant_id: variantId,
          gsm: gsm,
          quantity,
        }),
      });

      if (res.status === 401) {
        logout();
        return { success: false, unauthenticated: true, error: 'Session expired. Please login again.' };
      }

      const { ok, data, error } = await safeParseResponse(res);
      if (!ok) {
        throw new Error(data?.error || error || 'Failed to add item to cart.');
      }

      setCart(data.cart);
      return { success: true, message: data.message };
    } catch (err) {
      return { success: false, error: err.message };
    }
  };

  // Update Cart Item Quantity
  const updateQuantity = async (itemId, quantity) => {
    if (!getAuthToken() || quantity < 1) return { success: false };

    try {
      const res = await apiFetch(`/cart/items/${itemId}/`, {
        method: 'PATCH',
        body: JSON.stringify({ quantity }),
      });

      if (res.status === 401) {
        logout();
        return { success: false, unauthenticated: true, error: 'Session expired. Please login again.' };
      }

      const { ok, data, error } = await safeParseResponse(res);
      if (!ok) throw new Error(data?.error || error || 'Failed to update quantity.');

      setCart(data.cart);
      return { success: true };
    } catch (err) {
      return { success: false, error: err.message };
    }
  };

  // Remove Item from Cart
  const removeFromCart = async (itemId) => {
    if (!getAuthToken()) return { success: false };

    try {
      const res = await apiFetch(`/cart/items/${itemId}/delete/`, {
        method: 'DELETE',
      });

      if (res.status === 401) {
        logout();
        return { success: false, unauthenticated: true, error: 'Session expired. Please login again.' };
      }

      const { ok, data, error } = await safeParseResponse(res);
      if (!ok) throw new Error(data?.error || error || 'Failed to remove item.');

      setCart(data.cart);
      return { success: true };
    } catch (err) {
      return { success: false, error: err.message };
    }
  };

  // Clear Entire Cart
  const clearCart = async () => {
    if (!getAuthToken()) return;
    try {
      const res = await apiFetch('/cart/clear/', {
        method: 'DELETE',
      });
      if (res.status === 401) {
        logout();
        return;
      }
      const { ok, data } = await safeParseResponse(res);
      if (ok && data?.cart) {
        setCart(data.cart);
      }
    } catch (err) {
      console.warn('Error clearing cart:', err);
    }
  };


  return (
    <CartContext.Provider
      value={{
        cart,
        itemCount: cart.total_items || 0,
        subtotal: cart.subtotal || 0.0,
        loading,
        fetchCart,
        addToCart,
        updateQuantity,
        removeFromCart,
        clearCart,
      }}
    >
      {children}
    </CartContext.Provider>
  );
};

export const useCart = () => useContext(CartContext);
