from django.urls import path

from .views import (
    health_alerts_view,
    overdue_visits_view,
    visit_archive_view,
    visit_create_view,
    visit_edit_view,
    visit_log_view,
    visit_permanent_delete_view,
)

urlpatterns = [
    path('health-alerts/', health_alerts_view, name='health_alerts'),
    path('visits/log/', visit_log_view, name='visit_log'),
    path('visits/overdue/', overdue_visits_view, name='overdue_visits'),
    path('seniors/<int:senior_pk>/visits/new/', visit_create_view, name='visit_create'),
    path('visits/<int:pk>/edit/', visit_edit_view, name='visit_edit'),
    path('visits/<int:pk>/archive/', visit_archive_view, name='visit_archive'),
    path('visits/<int:pk>/delete/', visit_permanent_delete_view, name='visit_permanent_delete'),
]
