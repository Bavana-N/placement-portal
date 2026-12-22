from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('about/', views.about, name='about'),
    path('companies/', views.companies, name='companies'),
    path('companies/<slug:slug>/', views.company_detail, name='company_detail'),
    path('opportunities/', views.opportunities, name='opportunities'),
    path('apply/<slug:slug>/', views.apply_job, name='apply_job'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('admin-dashboard/',views.admin_dashboard,name='admin_dashboard'),
    path('profile/', views.profile_view, name='profile'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('register/', views.register_view, name='register'),
    path('contact/', views.contact, name='contact'),
    path('announcements/', views.announcements, name='announcements'),
    path('aptitude-tests/', views.aptitude_tests, name='aptitude_tests'),
    path('my-applications/',views.my_applications,name='my_applications'),
    
path(
    'aptitude-tests/<int:test_id>/',
    views.aptitude_test_detail,
    name='aptitude_test_detail'
),
path(
    'aptitude-result/<int:attempt_id>/',
    views.aptitude_result,
    name='aptitude_result'
),
    path('resume-analyzer/', views.resume_analyzer, name='resume_analyzer'),
    path('resume-analyzer/<int:analysis_id>/', views.resume_analysis_detail, name='resume_analysis_detail'),
    path('resume-analyzer/<int:analysis_id>/delete/', views.resume_analysis_delete, name='resume_analysis_delete'),

]
