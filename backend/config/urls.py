"""
URL configuration for CRM Lite project.
"""
from django.contrib import admin
from django.http import JsonResponse
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
    SpectacularRedocView,
)

from accounts.views import (
    CustomTokenObtainPairView,
    CurrentUserView,
    LogoutView,
    UserViewSet,
    ChangePasswordView,
    ForgotPasswordView,
    ResetPasswordView,
)
from accounts.views_targets import StaffTargetViewSet

from leads.views import PipelineViewSet, LeadStageViewSet, StageTaskRuleViewSet
from leads.views_email import EmailTestView
from followups.views_calendar import CalendarEventsView
from leads.views_comments import InternalCommentDetailView, MentionSuggestionsView

# Top-level API router for Users
user_router = DefaultRouter()
user_router.register(r'', UserViewSet, basename='system-users')

# Top-level API router for Staff Targets
target_router = DefaultRouter()
target_router.register(r'', StaffTargetViewSet, basename='staff-targets')

# Top-level API router for Pipelines
pipeline_router = DefaultRouter()
pipeline_router.register(r'', PipelineViewSet, basename='pipelines')

# Top-level API router for Lead Stages
stage_router = DefaultRouter()
stage_router.register(r'', LeadStageViewSet, basename='lead-stages')

# Top-level API router for Stage Task Automation Rules
task_rule_router = DefaultRouter()
task_rule_router.register(r'', StageTaskRuleViewSet, basename='stage-task-rules')

urlpatterns = [
    path('api/health/', lambda request: JsonResponse({'status': 'ok'}), name='api-health'),
    path('health/', lambda request: JsonResponse({'status': 'ok'}), name='health'),
    path('admin/', admin.site.urls),

    # Authentication Endpoints
    path('api/auth/login/', CustomTokenObtainPairView.as_view(), name='auth-login'),
    path('api/auth/refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
    path('api/auth/me/', CurrentUserView.as_view(), name='auth-me'),
    path('api/auth/logout/', LogoutView.as_view(), name='auth-logout'),
    path('api/auth/change-password/', ChangePasswordView.as_view(), name='auth-change-password'),
    path('api/auth/forgot-password/', ForgotPasswordView.as_view(), name='auth-forgot-password'),
    path('api/auth/reset-password/', ResetPasswordView.as_view(), name='auth-reset-password'),

    # Mention Suggestions & Comments
    path('api/users/mention-suggestions/', MentionSuggestionsView.as_view(), name='mention-suggestions'),
    path('api/comments/<int:pk>/', InternalCommentDetailView.as_view(), name='root-comment-detail'),

    # System Users Management
    path('api/users/', include(user_router.urls)),

    # Staff Targets Management (Daily & Monthly Targets)
    path('api/targets/', include(target_router.urls)),

    # Dynamic Pipelines & Lead Stages
    path('api/pipelines/', include(pipeline_router.urls)),
    path('api/lead-stages/', include(stage_router.urls)),
    path('api/stage-task-rules/', include(task_rule_router.urls)),

    # Core CRM Modules
    path('api/leads/', include('leads.urls')),
    path('api/leads/', include('icp.lead_urls')),
    path('api/leads/', include('pld.lead_urls')),
    path('api/files/', include('leads.urls_files')),
    path('api/contacts/', include('contacts.urls')),
    path('api/customers/', include('customers.urls')),
    path('api/products/', include('products.urls')),
    path('api/follow-ups/', include('followups.urls')),
    path('api/calendar/events/', CalendarEventsView.as_view(), name='crm-calendar-events'),
    path('api/activity/', include('activity.urls')),
    path('api/reports/', include('reports.urls')),
    path('api/notifications/', include('notifications.urls')),
    path('api/icp/', include('icp.urls')),
    path('api/pld/', include('pld.urls')),
    path('api/', include('ai.urls')),
    path('api/telegram/', include('telegram_bot.urls')),
    path('api/chat/', include('chat.urls')),
    path('api/partners/', include('partners.urls')),
]

if settings.DEBUG:
    urlpatterns += [
        path('api/email/test/', EmailTestView.as_view(), name='email-test'),
        path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
        path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
        path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    ]
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
