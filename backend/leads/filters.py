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
