from django.urls import include, path
from rest_framework.routers import DefaultRouter
from .views_files import LeadFileViewSet

router = DefaultRouter()
router.register(r'', LeadFileViewSet, basename='lead-file')

urlpatterns = [
    path('', include(router.urls)),
]
