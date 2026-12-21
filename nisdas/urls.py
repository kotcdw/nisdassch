"""URL configuration for NISDAS SMS v2.

The Vue SPA runs separately on http://127.0.0.1:5173/ (Vite dev) and talks to Django via /api/v1/.
Django here serves ONLY:
  - The REST API at /api/v1/
  - Django admin at /admin/
  - Uploaded media files during development
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path
from api.views.ops import HubtelCallbackView


def api_root(_request):
    """Friendly message for anyone hitting the Django origin by mistake."""
    return JsonResponse({
        'app': 'NISDAS SMS v2 — API backend',
        'spa': 'http://127.0.0.1:5173/',
        'api_root': '/api/v1/',
        'admin': '/admin/',
    })


urlpatterns = [
    path('', api_root, name='api_root'),
    path('billing/hubtel/callback/', HubtelCallbackView.as_view(), name='hubtel_callback'),
    path('api/v1/', include('api.urls')),
    path('admin/', admin.site.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
