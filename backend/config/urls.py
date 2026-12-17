"""
URL configuration for rp_enterprises project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.1/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.views.static import serve
from django.http import JsonResponse
from .views import api_root

def custom_500(request):
    if request.path.startswith('/api/'):
        return JsonResponse(
            {"error": "Internal server error. Database or backend service is temporarily unavailable. Please try again in a few seconds."},
            status=500
        )
    from django.views.defaults import server_error
    return server_error(request)

def custom_404(request, exception=None):
    if request.path.startswith('/api/'):
        return JsonResponse(
            {"error": f"API endpoint not found: {request.path}"},
            status=404
        )
    from django.views.defaults import page_not_found
    return page_not_found(request, exception)

handler500 = 'config.urls.custom_500'
handler404 = 'config.urls.custom_404'

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/', api_root, name='api-root'),
    path('api/', include('accounts.urls')),
    path('api/', include('products.urls')),
    path('api/', include('categories.urls')),
    path('api/', include('orders.urls')),
    path('api/', include('inventory.urls')),
    path('api/', include('notifications.urls')),
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
]

if settings.DEBUG:
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT) if hasattr(settings, 'STATIC_ROOT') and settings.STATIC_ROOT else []


