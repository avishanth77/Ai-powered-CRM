from decimal import Decimal
from rest_framework import serializers
from .models import Product, LeadProduct, CustomerProduct


def _get_custom_pipeline(obj):
    try:
        return obj.custom_pipeline
    except Exception:
        return None


class ProductSimpleSerializer(serializers.ModelSerializer):
    has_custom_pipeline = serializers.SerializerMethodField()
    custom_pipeline_id = serializers.SerializerMethodField()
    custom_pipeline_name = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id',
            'name',
            'code',
            'category',
            'unit_price',
            'currency',
            'billing_cycle',
            'is_active',
            'has_custom_pipeline',
            'custom_pipeline_id',
            'custom_pipeline_name',
        ]

    def get_has_custom_pipeline(self, obj):
        cp = _get_custom_pipeline(obj)
        return bool(cp and cp.is_active)

    def get_custom_pipeline_id(self, obj):
        cp = _get_custom_pipeline(obj)
        return cp.id if cp and cp.is_active else None

    def get_custom_pipeline_name(self, obj):
        cp = _get_custom_pipeline(obj)
        return cp.name if cp and cp.is_active else None


class ProductSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source='created_by.get_full_name', read_only=True)
    leads_count = serializers.SerializerMethodField()
    billing_cycle_display = serializers.CharField(source='get_billing_cycle_display', read_only=True)
    has_custom_pipeline = serializers.SerializerMethodField()
    custom_pipeline_id = serializers.SerializerMethodField()
    custom_pipeline_name = serializers.SerializerMethodField()
    custom_pipeline_active = serializers.SerializerMethodField()
    custom_pipeline_stages_count = serializers.SerializerMethodField()
    has_chatbot_secret = serializers.SerializerMethodField()
    chatbot_secret_preview = serializers.SerializerMethodField()
    chatbot_secret_rotated_at = serializers.SerializerMethodField()
    chatbot_webhook_path = serializers.SerializerMethodField()
    chatbot_sessions_count = serializers.SerializerMethodField()
    generated_chatbot_secret = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            'id',
            'name',
            'code',
            'description',
            'category',
            'unit_price',
            'currency',
            'billing_cycle',
            'billing_cycle_display',
            'is_active',
            'chatbot_enabled',
            'chatbot_unmatched_behavior',
            'chatbot_closed_lead_behavior',
            'chatbot_source_name',
            'has_chatbot_secret',
            'chatbot_secret_preview',
            'chatbot_secret_rotated_at',
            'chatbot_webhook_path',
            'chatbot_sessions_count',
            'generated_chatbot_secret',
            'created_by',
            'created_by_name',
            'leads_count',
            'has_custom_pipeline',
            'custom_pipeline_id',
            'custom_pipeline_name',
            'custom_pipeline_active',
            'custom_pipeline_stages_count',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'created_at',
            'updated_at',
            'created_by',
            'has_chatbot_secret',
            'chatbot_secret_preview',
            'chatbot_secret_rotated_at',
            'chatbot_webhook_path',
            'chatbot_sessions_count',
            'generated_chatbot_secret',
        ]

    def _is_manager_or_admin(self):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if not user or not user.is_authenticated:
            return False
        return getattr(user, 'role', None) in ['ADMIN', 'MANAGER'] or getattr(user, 'is_superuser', False)

    def get_has_chatbot_secret(self, obj):
        return bool(obj.chatbot_secret_hash)

    def get_chatbot_secret_preview(self, obj):
        if not self._is_manager_or_admin():
            return ''
        return obj.chatbot_secret_preview or ''

    def get_chatbot_secret_rotated_at(self, obj):
        if not self._is_manager_or_admin():
            return None
        return obj.chatbot_secret_rotated_at

    def get_chatbot_webhook_path(self, obj):
        return '/api/leads/chatbot-webhook/'

    def get_chatbot_sessions_count(self, obj):
        return obj.website_chat_sessions.count()

    def get_generated_chatbot_secret(self, obj):
        if not self._is_manager_or_admin():
            return None
        return getattr(obj, '_generated_chatbot_secret', None)

    def create(self, validated_data):
        instance = super().create(validated_data)
        if instance.chatbot_enabled and not instance.chatbot_secret_hash:
            instance._generated_chatbot_secret = instance.generate_chatbot_secret(save=True)
        return instance

    def update(self, instance, validated_data):
        instance = super().update(instance, validated_data)
        if instance.chatbot_enabled and not instance.chatbot_secret_hash:
            instance._generated_chatbot_secret = instance.generate_chatbot_secret(save=True)
        return instance

    def get_leads_count(self, obj):
        return obj.product_leads.count()

    def get_has_custom_pipeline(self, obj):
        cp = _get_custom_pipeline(obj)
        return bool(cp)

    def get_custom_pipeline_id(self, obj):
        cp = _get_custom_pipeline(obj)
        return cp.id if cp else None

    def get_custom_pipeline_name(self, obj):
        cp = _get_custom_pipeline(obj)
        return cp.name if cp else None

    def get_custom_pipeline_active(self, obj):
        cp = _get_custom_pipeline(obj)
        return bool(cp.is_active) if cp else False

    def get_custom_pipeline_stages_count(self, obj):
        cp = _get_custom_pipeline(obj)
        return cp.stages.filter(is_active=True).count() if cp else 0


class LeadProductSerializer(serializers.ModelSerializer):
    product = ProductSimpleSerializer(read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.filter(is_active=True),
        source='product',
        write_only=True
    )
    product_name = serializers.CharField(source='product.name', read_only=True)
    product_code = serializers.CharField(source='product.code', read_only=True)

    class Meta:
        model = LeadProduct
        fields = [
            'id',
            'lead',
            'product',
            'product_id',
            'product_name',
            'product_code',
            'quantity',
            'unit_price',
            'discount_percent',
            'total_price',
            'notes',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'total_price', 'created_at', 'updated_at']

    def validate_lead(self, lead):
        if self.instance and lead.pk != self.instance.lead_id:
            raise serializers.ValidationError('A product item cannot be moved to another lead.')
        return lead

    def create(self, validated_data):
        # Auto-fill unit_price if not passed
        if 'unit_price' not in validated_data or validated_data['unit_price'] is None:
            validated_data['unit_price'] = validated_data['product'].unit_price
        return super().create(validated_data)


class CustomerProductSerializer(serializers.ModelSerializer):
    product = ProductSimpleSerializer(read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(),
        source='product',
        write_only=True
    )

    class Meta:
        model = CustomerProduct
        fields = [
            'id',
            'customer',
            'product',
            'product_id',
            'quantity',
            'unit_price',
            'total_price',
            'status',
            'purchased_at',
        ]
        read_only_fields = ['id', 'purchased_at']

