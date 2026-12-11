from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path('staff/', views.home, name='staff-board'),  # sends each person to their first screen
    path('staff/dashboard/', views.dashboard, name='staff-dashboard'),
    path('staff/orders/', views.orders_board, name='staff-orders-board'),
    path('staff/new-order/', views.new_order, name='staff-new-order'),
    path('staff/kitchen/', views.kitchen, name='staff-kitchen'),
    path('staff/deliveries/', views.deliveries, name='staff-deliveries'),
    path('staff/history/', views.history, name='staff-history'),
    path('staff/history/orders.csv', views.history_csv, name='staff-history-csv'),
    path('staff/login/', views.StaffLoginView.as_view(), name='staff-login'),
    path('staff/logout/', auth_views.LogoutView.as_view(), name='staff-logout'),
    path('staff/api/orders/', views.orders, name='staff-orders'),
    path('staff/api/orders/new/', views.place, name='staff-place'),
    path('staff/api/orders/<int:pk>/status/', views.move, name='staff-move'),
]
