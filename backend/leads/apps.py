from django.apps import AppConfig
from django.conf import settings


def _allow_chatbot_webhook_cors_in_debug(sender, request, **kwargs):
    if settings.DEBUG and request.path.startswith('/api/leads/chatbot-webhook/'):
        return True
    return False


class LeadsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'leads'

    def ready(self):
        from corsheaders.signals import check_request_enabled
        check_request_enabled.connect(_allow_chatbot_webhook_cors_in_debug)
