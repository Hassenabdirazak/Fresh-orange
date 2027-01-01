from django.contrib.auth import views as auth_views
from django.urls import path
from . import api, views

urlpatterns = [
    path('healthz/', views.healthz, name='healthz'),
    path('api/sync/pull/', api.sync_pull, name='sync_pull'),
    path('api/sync/push/', api.sync_push, name='sync_push'),
    path('login/', auth_views.LoginView.as_view(template_name='registration/login.html'), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('', views.dashboard, name='dashboard'),
    path('farmers/<int:pk>/', views.farmer_detail, name='farmer_detail'),
    path('loans/<int:pk>/detail/', views.loan_detail, name='loan_detail'),
    path('employees/', views.employee_list, name='employee_list'),
    path('employees/add/', views.employee_form, name='employee_add'),
    path('employees/<int:pk>/edit/', views.employee_form, name='employee_edit'),
    path('activity-logs/', views.activity_logs, name='activity_logs'),
    path('settings/', views.settings_view, name='settings'),
    path('reports/', views.reports_index, name='reports'),
    path('reports/<slug:slug>/', views.report_detail, name='report_detail'),
    path('<str:module>/', views.module_list, name='module_list'),
    path('<str:module>/add/', views.module_form, name='module_add'),
    path('<str:module>/<int:pk>/edit/', views.module_form, name='module_edit'),
    path('<str:module>/<int:pk>/delete/', views.module_delete, name='module_delete'),
]
