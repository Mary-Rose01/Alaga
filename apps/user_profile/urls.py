from django.urls import path

from .views import profile_edit_view, profile_view

urlpatterns = [
    path('profile/', profile_view, name='profile'),
    path('profile/edit/', profile_edit_view, name='profile_edit'),
]
