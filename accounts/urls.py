from django.urls import path

from . import views

urlpatterns = [
    path('', views.landing, name='landing'),
    path('login/', views.login_choice, name='login'),
    path('register/', views.register_demo, name='register'),
    path('register/student/', views.account_registration, {'role': 'student'}, name='register_student'),
    path('register/admin/', views.account_registration, {'role': 'admin'}, name='register_admin'),
    path('accounts/create/', views.create_library_account, name='create_library_account'),
    path('accounts/change-password/', views.change_library_password, name='change_library_password'),
    path(
        'accounts/<int:account_id>/deactivate/',
        views.deactivate_library_account,
        name='deactivate_library_account',
    ),
    path('login/authenticate/', views.login_authenticate, name='login_authenticate'),
    path('login/student/', views.student_login, name='student_login'),
    path('login/admin/', views.admin_login, name='admin_login'),
    path('home/', views.student_home, name='home'),
    path('profile/', views.student_profile, name='student_profile'),
    path('staff/', views.admin_home, name='admin_home'),
    path('staff/transactions/', views.admin_transactions, name='admin_transactions'),
    path('staff/profile/', views.admin_profile, name='admin_profile'),
    path('coming-soon/<slug:section>/', views.coming_soon, name='coming_soon'),
    path('logout/', views.logout_view, name='logout'),
]
