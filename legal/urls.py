from django.urls import path
from . import views

app_name = "legal"

urlpatterns = [
    path("", views.policy_index, name="index"),
    path("<slug:slug>/", views.policy_page, name="policy"),
]