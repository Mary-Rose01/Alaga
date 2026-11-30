from django.urls import path

from .views import settings_view, sign_out_everywhere_view

urlpatterns = [
    path('settings/', settings_view, name='settings'),
    path('settings/sign-out-everywhere/', sign_out_everywhere_view, name='sign_out_everywhere'),
]
