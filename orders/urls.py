from django.urls import path

from . import views

urlpatterns = [
    path('track/', views.track, name='track'),
    path('api/orders/', views.place, name='order-place'),
    path('api/orders/find/', views.find, name='order-find'),
    path('api/orders/<uuid:token>/', views.detail, name='order-detail'),
]
