
from django.contrib import admin
from django.urls import path,include
from django.conf import settings
from django.conf.urls.static import static


urlpatterns = [
    path("admin/", admin.site.urls ),
    path("q-quix/", include(("q_quix.urls", "q_quix"), namespace="q_quix")),
    path("", include("base_app.urls")), 
    path('accounts/', include('allauth.urls')),
    path("legal/", include("legal.urls")),
    
    ]


urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)