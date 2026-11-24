from django.urls import path
from .views import health_alerts_view, overdue_visits_view, visit_log_view

urlpatterns = [
    path('health-alerts/', health_alerts_view, name='health_alerts'),
    path('visits/log/', visit_log_view, name='visit_log'),
    path('visits/overdue/', overdue_visits_view, name='overdue_visits'),
]
