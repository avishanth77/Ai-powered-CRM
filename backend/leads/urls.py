from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    LeadViewSet,
    LeadSourceViewSet,
    StageTaskRuleViewSet,
    LeadStageTaskViewSet,
    CustomPropertyDefinitionViewSet,
    LeadAssignmentConfigView,
    LeadAssignmentRuleViewSet,
)
from .views_comments import LeadCommentsView, InternalCommentDetailView
from .views_public import PublicContactLeadView
from .views_website_sync import (
    WebsiteSyncView,
    WebsiteSyncSettingsView,
    WebsiteSyncRegenerateSecretView,
    WebsiteInquiryHandledView,
)

router = DefaultRouter()
router.register(r'sources', LeadSourceViewSet, basename='lead-source')
router.register(r'stage-task-rules', StageTaskRuleViewSet, basename='lead-stage-task-rules')
router.register(r'stage-tasks', LeadStageTaskViewSet, basename='lead-stage-tasks')
router.register(r'custom-properties', CustomPropertyDefinitionViewSet, basename='custom-property')
router.register(r'assignment-rules', LeadAssignmentRuleViewSet, basename='assignment-rules')
router.register(r'', LeadViewSet, basename='lead')

urlpatterns = [
    # Global Lead Assignment Configuration (Admin/Manager)
    path('assignment-config/', LeadAssignmentConfigView.as_view(), name='lead-assignment-config'),

    # Public Web-to-Lead endpoint for external website contact forms
    path('web-to-lead/', PublicContactLeadView.as_view(), name='web-to-lead'),
    path('public/contact/', PublicContactLeadView.as_view(), name='public-contact-lead'),
    path('public-contact/', PublicContactLeadView.as_view(), name='public-contact-alias'),
    path('website-sync/', WebsiteSyncView.as_view(), name='website-sync'),
    path('website-sync/settings/', WebsiteSyncSettingsView.as_view(), name='website-sync-settings'),
    path('website-sync/regenerate-secret/', WebsiteSyncRegenerateSecretView.as_view(), name='website-sync-regenerate-secret'),
    path('website-inquiries/<int:pk>/handled/', WebsiteInquiryHandledView.as_view(), name='website-inquiry-handled'),

    path('<int:lead_id>/comments/', LeadCommentsView.as_view(), name='lead-comments'),
    path('comments/<int:pk>/', InternalCommentDetailView.as_view(), name='comment-detail'),
    path('', include(router.urls)),
]
