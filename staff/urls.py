from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('staff/', views.board, name='staff-board'),
    path('staff/login/', views.StaffLoginView.as_view(), name='staff-login'),
    path('staff/logout/', auth_views.LogoutView.as_view(), name='staff-logout'),
    path('staff/api/orders/', views.orders, name='staff-orders'),
    path('staff/api/orders/<int:pk>/status/', views.move, name='staff-move'),
]
