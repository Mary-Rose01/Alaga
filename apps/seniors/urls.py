from django.urls import path

from .views import (
    bhw_workload_view,
    senior_archive_view,
    senior_detail_view,
    senior_edit_view,
    senior_list_view,
    senior_map_data_view,
    senior_map_view,
    senior_mark_deceased_view,
    senior_permanent_delete_view,
    senior_register_view,
)

urlpatterns = [
    path('seniors/', senior_list_view, name='senior_list'),
    path('seniors/map/', senior_map_view, name='senior_map'),
    path('seniors/map/data/', senior_map_data_view, name='senior_map_data'),
    path('seniors/register/', senior_register_view, name='senior_register'),
    path('seniors/<int:pk>/', senior_detail_view, name='senior_detail'),
    path('seniors/<int:pk>/edit/', senior_edit_view, name='senior_edit'),
    path('seniors/<int:pk>/archive/', senior_archive_view, name='senior_archive'),
    path('seniors/<int:pk>/deceased/', senior_mark_deceased_view, name='senior_mark_deceased'),
    path('seniors/<int:pk>/delete/', senior_permanent_delete_view, name='senior_permanent_delete'),
    path('bhw-workload/', bhw_workload_view, name='bhw_workload'),
]
