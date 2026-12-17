import React, { lazy, Suspense } from 'react';
import { createBrowserRouter, Navigate } from 'react-router-dom';

// Layouts
import RootLayout from './layouts/RootLayout';
import DashboardLayout from './layouts/DashboardLayout';

// Route Protection Guards
import ProtectedRoute from './ProtectedRoute';
import AdminRoute from './AdminRoute';

// Shared Components
import NotFoundPage from './components/NotFoundPage';

// Auth Pages (Lazy-loaded)
const Login = lazy(() => import('./pages/auth/Login'));
const Signup = lazy(() => import('./pages/auth/Signup'));
const ForgotPassword = lazy(() => import('./pages/auth/ForgotPassword'));
const ResetPassword = lazy(() => import('./pages/auth/ResetPassword'));
const AdminLogin = lazy(() => import('./pages/auth/AdminLogin'));

// Public Storefront & Product Pages (Lazy-loaded)
const Home = lazy(() => import('./pages/Home'));
const Shop = lazy(() => import('./pages/Shop'));
const ProductDetail = lazy(() => import('./pages/ProductDetail'));
const Cart = lazy(() => import('./pages/Cart'));
const Checkout = lazy(() => import('./pages/Checkout'));
const OrderSuccess = lazy(() => import('./pages/OrderSuccess'));
const Contact = lazy(() => import('./pages/Contact'));
const About = lazy(() => import('./pages/About'));
const Placeholder = lazy(() => import('./pages/Placeholder'));

// Customer Dashboard Pages (Lazy-loaded)
const Profile = lazy(() => import('./pages/dashboard/Profile'));
const CustomerOrders = lazy(() => import('./pages/dashboard/Orders'));
const CustomerOrderDetail = lazy(() => import('./pages/dashboard/OrderDetail'));
const Notifications = lazy(() => import('./pages/dashboard/Notifications'));

// Admin Portal Pages (Lazy-loaded)
const AdminDashboard = lazy(() => import('./pages/admin/Dashboard'));
const AdminProducts = lazy(() => import('./pages/admin/Products'));
const AdminCategories = lazy(() => import('./pages/admin/Categories'));
const AdminCustomers = lazy(() => import('./pages/admin/Customers'));
const AdminCustomerDetail = lazy(() => import('./pages/admin/CustomerDetail'));
const StockInventory = lazy(() => import('./pages/admin/StockInventory'));
const AdminOrders = lazy(() => import('./pages/admin/Orders'));
const AdminOrderDetail = lazy(() => import('./pages/admin/OrderDetail'));
const GSMPrices = lazy(() => import('./pages/admin/GSMPrices'));

const AdminLoginLoader = () => (
  <div className="min-h-screen bg-slate-900 flex items-center justify-center">
    <div className="w-8 h-8 border-3 border-emerald-500 border-t-transparent rounded-full animate-spin"></div>
  </div>
);

// Central application route configuration using createBrowserRouter.
const router = createBrowserRouter([
  // Public & Customer Storefront Routes (wrapped in RootLayout)
  {
    path: '/',
    element: <RootLayout />,
    children: [
      {
        index: true,
        element: <Home />,
      },
      {
        path: 'login',
        element: <Login />,
      },
      {
        path: 'signup',
        element: <Signup />,
      },
      {
        path: 'forgot-password',
        element: <ForgotPassword />,
      },
      {
        path: 'reset-password/:uidb64/:token',
        element: <ResetPassword />,
      },
      {
        path: 'products',
        element: <Shop section="ALL" />,
      },

      {
        path: 'shop',
        element: <Shop section="ALL" />,
      },
      {
        path: 'disposable-products',
        element: <Shop section="DISPOSABLE" />,
      },
      {
        path: 'raw-materials',
        element: <Shop section="RAW_MATERIAL" />,
      },
      {
        path: 'products/:id',
        element: <ProductDetail />,
      },
      {
        path: 'about',
        element: <About />,
      },
      {
        path: 'contact',
        element: <Contact />,
      },

      // Protected Customer Routes (requires customer authentication)
      {
        element: <ProtectedRoute />,
        children: [
          {
            path: 'profile',
            element: <Profile />,
          },
          {
            path: 'cart',
            element: <Cart />,
          },
          {
            path: 'checkout',
            element: <Checkout />,
          },
          {
            path: 'order-success/:orderId',
            element: <OrderSuccess />,
          },
          {
            path: 'orders',
            element: <CustomerOrders />,
          },
          {
            path: 'orders/:id',
            element: <CustomerOrderDetail />,
          },
          {
            path: 'notifications',
            element: <Notifications />,
          },
        ],
      },

      // Wildcard Storefront 404 Catch-All Route
      {
        path: '*',
        element: <NotFoundPage />,
      },
    ],
  },

  // Unprotected Admin Login Route
  {
    path: '/admin/login',
    element: (
      <Suspense fallback={<AdminLoginLoader />}>
        <AdminLogin />
      </Suspense>
    ),
  },

  // Protected Admin Portal Routes (requires staff/admin privileges)
  {
    path: '/admin',
    element: <AdminRoute />,
    children: [
      {
        element: <DashboardLayout />,
        children: [
          {
            index: true,
            element: <Navigate to="/admin/dashboard" replace />,
          },
          {
            path: 'dashboard',
            element: <AdminDashboard />,
          },
          {
            path: 'notifications',
            element: <Notifications />,
          },
          {
            path: 'orders',
            element: <AdminOrders />,
          },
          {
            path: 'orders/:id',
            element: <AdminOrderDetail />,
          },
          {
            path: 'stock',
            element: <StockInventory />,
          },
          {
            path: 'customers',
            element: <AdminCustomers />,
          },
          {
            path: 'customers/:id',
            element: <AdminCustomerDetail />,
          },
          {
            path: 'products',
            element: <AdminProducts />,
          },
          {
            path: 'categories',
            element: <AdminCategories />,
          },
          {
            path: 'gsm-prices',
            element: <GSMPrices />,
          },
          {
            path: '*',
            element: <NotFoundPage />,
          },
        ],
      },
    ],
  },
]);

export default router;
