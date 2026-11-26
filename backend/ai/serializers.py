from rest_framework import serializers
from rest_framework.reverse import reverse
from .audio import validated_audio_mime
from .models import Call
from leads.permissions import can_access_lead


def validate_audio_upload(value):
    try:
        validated_audio_mime(value)
    except ValueError as error:
        raise serializers.ValidationError(str(error)) from error


class CallSerializer(serializers.ModelSerializer):
    audio_file = serializers.FileField(required=False, allow_null=True, validators=[validate_audio_upload])
    lead_name = serializers.CharField(source='lead.name', read_only=True)
    lead_company = serializers.CharField(source='lead.company_name', read_only=True)
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Call
        fields = [
            'id',
            'lead',
            'lead_name',
            'lead_company',
            'created_by',
            'created_by_name',
            'call_type',
            'started_at',
            'duration_seconds',
            'audio_file',
            'transcript',
            'ai_summary',
            'key_points',
            'customer_requirements',
            'objections',
            'customer_intent',
            'next_action',
            'follow_up_date',
            'ai_provider',
            'ai_model',
            'processing_status',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_by', 'created_at', 'updated_at']

    def get_created_by_name(self, obj):
        if obj.created_by:
            name = f"{obj.created_by.first_name} {obj.created_by.last_name}".strip()
            return name or obj.created_by.email
        return 'System'

    def validate_lead(self, lead):
        request = self.context.get('request')
        if request and not can_access_lead(request.user, lead):
            raise serializers.ValidationError('This lead is outside your scope.')
        if self.instance and lead.pk != self.instance.lead_id:
            raise serializers.ValidationError('A call cannot be moved to another lead.')
        return lead

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.audio_file:
            data['audio_file'] = reverse('calls-audio', args=[instance.pk], request=self.context.get('request'))
        return data


class AIChatRequestSerializer(serializers.Serializer):
    prompt = serializers.CharField(required=True, max_length=2000)
    context = serializers.DictField(required=False, default=dict)
    conversation_history = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list
    )


class CallSummaryRequestSerializer(serializers.Serializer):
    lead_id = serializers.IntegerField(required=False, allow_null=True)
    notes = serializers.CharField(required=False, allow_blank=True, default='')
    audio_file = serializers.FileField(required=False, allow_null=True, validators=[validate_audio_upload])
    call_type = serializers.CharField(required=False, default='Outbound')
    duration_seconds = serializers.IntegerField(required=False, default=0)
    call_id = serializers.IntegerField(required=False, allow_null=True)



class UpdateTranscriptSerializer(serializers.Serializer):
    transcript = serializers.CharField(required=True)
    reanalyze = serializers.BooleanField(required=False, default=False)
