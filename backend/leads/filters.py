import django_filters
from django.db.models import Q
from .models import Lead, LeadSource, LeadStage, Pipeline

class LeadFilter(django_filters.FilterSet):
    pipeline = django_filters.ModelChoiceFilter(queryset=Pipeline.objects.all())
    stage = django_filters.ModelChoiceFilter(queryset=LeadStage.objects.all())
    status = django_filters.CharFilter(method='filter_status')
    priority = django_filters.ChoiceFilter(choices=Lead.Priority.choices)
    icp_status = django_filters.ChoiceFilter(choices=Lead.ICPStatus.choices)
    pld_status = django_filters.ChoiceFilter(choices=Lead.PLDStatus.choices)
    buying_intent = django_filters.ChoiceFilter(choices=Lead.BuyingIntent.choices)
    lead_type = django_filters.ChoiceFilter(choices=Lead.LeadType.choices)
    source = django_filters.ModelChoiceFilter(queryset=LeadSource.objects.all())
    partner = django_filters.NumberFilter(field_name='partner__id')
    partner_code = django_filters.CharFilter(field_name='partner__code', lookup_expr='iexact')
    assigned_to = django_filters.NumberFilter(field_name='assigned_to__id')
    created_after = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='gte')
    created_before = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='lte')
    updated_after = django_filters.DateTimeFilter(field_name='updated_at', lookup_expr='gte')
    updated_before = django_filters.DateTimeFilter(field_name='updated_at', lookup_expr='lte')
    expected_value_min = django_filters.NumberFilter(field_name='expected_value', lookup_expr='gte')
    expected_value_max = django_filters.NumberFilter(field_name='expected_value', lookup_expr='lte')
    keyword = django_filters.CharFilter(method='filter_keyword')
    from_website = django_filters.CharFilter(method='filter_from_website')
    website_channel = django_filters.CharFilter(method='filter_website_channel')
    website_campaign = django_filters.CharFilter(method='filter_website_campaign')
    product_code = django_filters.CharFilter(method='filter_product_code')
    country = django_filters.CharFilter(field_name='country', lookup_expr='icontains')

    class Meta:
        model = Lead
        fields = [
            'pipeline',
            'stage',
            'status',
            'priority',
            'icp_status',
            'pld_status',
            'buying_intent',
            'lead_type',
            'source',
            'partner',
            'partner_code',
            'assigned_to',
            'created_after',
            'created_before',
            'updated_after',
            'updated_before',
            'expected_value_min',
            'expected_value_max',
            'keyword',
            'from_website',
            'website_channel',
            'website_campaign',
            'product_code',
            'country',
        ]

    def filter_status(self, queryset, name, value):
        if not value:
            return queryset
        val = value.strip()
        q = Q(stage__slug__iexact=val.lower().replace('_', '-')) | Q(stage__slug__iexact=val) | Q(stage__name__iexact=val)
        if val.isdigit():
            q |= Q(stage__id=int(val))
        return queryset.filter(q)

    def filter_keyword(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(
            Q(name__icontains=value) |
            Q(first_name__icontains=value) |
            Q(last_name__icontains=value) |
            Q(phone__icontains=value) |
            Q(mobile_phone__icontains=value) |
            Q(email__icontains=value) |
            Q(company_name__icontains=value) |
            Q(job_title__icontains=value) |
            Q(city__icontains=value) |
            Q(industry__icontains=value)
        )

    def filter_from_website(self, queryset, name, value):
        val = str(value or '').strip().lower()
        if val in ('1', 'true', 'yes'):
            return queryset.filter(website_profiles__isnull=False).distinct()
        if val in ('0', 'false', 'no'):
            return queryset.filter(website_profiles__isnull=True)
        return queryset

    def filter_website_channel(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(website_profiles__first_channel__iexact=value.strip()).distinct()

    def filter_website_campaign(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(website_profiles__first_utm_campaign__icontains=value.strip()).distinct()

    def filter_product_code(self, queryset, name, value):
        if not value:
            return queryset
        return queryset.filter(lead_products__product__code__iexact=value.strip()).distinct()
