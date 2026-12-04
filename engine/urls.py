
from django.contrib import admin
from django.urls import path,include
from django.conf import settings
from django.conf.urls.static import static
from base_app import views


urlpatterns = [
    path('research_lesson_dashboard/', views.dashboard, name='dashboard'),
    path("admin/", admin.site.urls ),
    path("", include("base_app.urls")), 
    path('accounts/', include('allauth.urls')),
    path("legal/", include("legal.urls")),
    
    ]


urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)