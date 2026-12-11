from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import (
    DealRegistrationViewSet,
    PartnerCertificationViewSet,
    PartnerCommissionViewSet,
    PartnerPortalSummaryView,
    PartnerProductViewSet,
    PartnerUserViewSet,
    PartnerViewSet,
)

sub_router = DefaultRouter()
sub_router.register(r'users', PartnerUserViewSet, basename='partner-user')
sub_router.register(r'products', PartnerProductViewSet, basename='partner-product')
sub_router.register(r'deal-registrations', DealRegistrationViewSet, basename='deal-registration')
sub_router.register(r'commissions', PartnerCommissionViewSet, basename='partner-commission')
sub_router.register(r'certifications', PartnerCertificationViewSet, basename='partner-certification')

partner_router = DefaultRouter()
partner_router.register(r'', PartnerViewSet, basename='partner')

urlpatterns = [
    path('portal-summary/', PartnerPortalSummaryView.as_view(), name='partner-portal-summary'),
    path('', include(sub_router.urls)),
    path('', include(partner_router.urls)),
]

