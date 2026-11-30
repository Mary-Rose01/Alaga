from django.urls import path

from .views import account_decision_view, pending_accounts_view

urlpatterns = [
    path('accounts/pending/', pending_accounts_view, name='pending_accounts'),
    path('accounts/<int:pk>/decision/', account_decision_view, name='account_decision'),
]
