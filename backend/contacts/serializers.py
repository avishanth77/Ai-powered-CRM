from rest_framework import serializers
from leads.permissions import can_manage_leads
from .models import Contact


class ContactSerializer(serializers.ModelSerializer):
    source_name = serializers.CharField(source='source.name', read_only=True, default=None)
    lead_name = serializers.CharField(source='lead.name', read_only=True, default=None)
    lead_stage_name = serializers.CharField(source='lead.stage.name', read_only=True, default=None)
    lead_stage_color = serializers.CharField(source='lead.stage.color', read_only=True, default=None)
    lead_status = serializers.CharField(source='lead.status', read_only=True, default=None)
    assigned_to_name = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()
    is_converted = serializers.SerializerMethodField()
    website_chat_count = serializers.SerializerMethodField()

    class Meta:
        model = Contact
        fields = [
            'id',
            'name',
            'phone',
            'email',
            'company_name',
            'lead_info',
            'source',
            'source_name',
            'lead',
            'lead_name',
            'lead_stage_name',
            'lead_stage_color',
            'lead_status',
            'is_converted',
            'website_chat_count',
            'converted_at',
            'assigned_to',
            'assigned_to_name',
            'created_by',
            'created_by_name',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'lead', 'converted_at', 'created_by', 'created_at', 'updated_at']

    def get_is_converted(self, obj):
        return bool(obj.lead_id)

    def get_website_chat_count(self, obj):
        return obj.website_chat_sessions.count()

    def get_assigned_to_name(self, obj):
        if not obj.assigned_to:
            return None
        return obj.assigned_to.get_full_name() or obj.assigned_to.email

    def get_created_by_name(self, obj):
        if not obj.created_by:
            return None
        return obj.created_by.get_full_name() or obj.created_by.email

    def validate_email(self, value):
        if value == '':
            return None
        return value

    def validate(self, attrs):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        assigned_to = attrs.get('assigned_to')
        if user and assigned_to is not None and not can_manage_leads(user):
            if assigned_to.id != user.id:
                raise serializers.ValidationError({
                    'assigned_to': 'Only managers and admins can assign contacts to another user.'
                })
        return attrs
