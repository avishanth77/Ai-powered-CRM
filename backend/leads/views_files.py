from pathlib import PurePath
import django_filters
from django.db.models import Q
from django.http import FileResponse, Http404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from activity.models import ActivityLog
from activity.services import log_activity
from leads.models import Lead, LeadFile
from leads.permissions import can_manage_leads, scope_leads

MAX_LEAD_FILE_BYTES = 25 * 1024 * 1024  # 25 MiB
BLOCKED_EXTENSIONS = {
    '.exe', '.bat', '.cmd', '.sh', '.ps1', '.msi', '.dll',
    '.scr', '.vbs', '.js', '.mjs', '.html', '.htm', '.svg',
}
IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'}
PDF_EXTENSIONS = {'.pdf'}
SPREADSHEET_EXTENSIONS = {'.csv', '.xls', '.xlsx', '.ods'}
DOCUMENT_EXTENSIONS = {'.doc', '.docx', '.txt', '.rtf', '.odt', '.ppt', '.pptx'}


def validate_uploaded_lead_file(uploaded_file):
    if not uploaded_file:
        raise serializers.ValidationError('A file is required.')
    if uploaded_file.size <= 0:
        raise serializers.ValidationError('Uploaded file cannot be empty.')
    if uploaded_file.size > MAX_LEAD_FILE_BYTES:
        raise serializers.ValidationError('File size must be 25 MiB or smaller.')
    ext = PurePath(uploaded_file.name).suffix.lower()
    if ext in BLOCKED_EXTENSIONS:
        raise serializers.ValidationError(f'File type "{ext}" is not permitted for security reasons.')
    return uploaded_file


class LeadFileSerializer(serializers.ModelSerializer):
    lead_name = serializers.CharField(source='lead.name', read_only=True)
    lead_company = serializers.CharField(source='lead.company_name', read_only=True)
    uploaded_by_name = serializers.SerializerMethodField()
    file_extension = serializers.SerializerMethodField()
    file_type_group = serializers.SerializerMethodField()
    category_label = serializers.CharField(source='get_category_display', read_only=True)

    class Meta:
        model = LeadFile
        fields = [
            'id',
            'lead',
            'lead_name',
            'lead_company',
            'title',
            'category',
            'category_label',
            'file',
            'original_filename',
            'file_size',
            'content_type',
            'file_extension',
            'file_type_group',
            'notes',
            'uploaded_by',
            'uploaded_by_name',
            'created_at',
            'updated_at',
        ]
        read_only_fields = [
            'id',
            'original_filename',
            'file_size',
            'content_type',
            'uploaded_by',
            'created_at',
            'updated_at',
        ]

    def get_uploaded_by_name(self, obj):
        if not obj.uploaded_by:
            return None
        return obj.uploaded_by.get_full_name() or obj.uploaded_by.email

    def get_file_extension(self, obj):
        name = obj.original_filename or (obj.file.name if obj.file else '')
        return PurePath(name).suffix.lower().lstrip('.')

    def get_file_type_group(self, obj):
        name = obj.original_filename or (obj.file.name if obj.file else '')
        ext = PurePath(name).suffix.lower()
        if ext in IMAGE_EXTENSIONS or (obj.content_type or '').startswith('image/'):
            return 'image'
        if ext in PDF_EXTENSIONS or obj.content_type == 'application/pdf':
            return 'pdf'
        if ext in SPREADSHEET_EXTENSIONS:
            return 'spreadsheet'
        if ext in DOCUMENT_EXTENSIONS:
            return 'document'
        return 'other'

    def validate_lead(self, lead):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if user and not scope_leads(Lead.objects.filter(pk=lead.pk), user).exists():
            raise serializers.ValidationError('You do not have access to this lead.')
        return lead

    def validate_file(self, value):
        return validate_uploaded_lead_file(value)


class LeadFileFilter(django_filters.FilterSet):
    lead = django_filters.NumberFilter(field_name='lead__id')
    category = django_filters.CharFilter(field_name='category', lookup_expr='iexact')
    uploaded_by = django_filters.NumberFilter(field_name='uploaded_by__id')
    from_date = django_filters.DateFilter(field_name='created_at__date', lookup_expr='gte')
    to_date = django_filters.DateFilter(field_name='created_at__date', lookup_expr='lte')
    file_type = django_filters.CharFilter(method='filter_file_type')

    class Meta:
        model = LeadFile
        fields = ['lead', 'category', 'uploaded_by', 'from_date', 'to_date', 'file_type']

    def filter_file_type(self, queryset, name, value):
        val = (value or '').strip().lower()
        ext_map = {
            'image': IMAGE_EXTENSIONS,
            'pdf': PDF_EXTENSIONS,
            'spreadsheet': SPREADSHEET_EXTENSIONS,
            'document': DOCUMENT_EXTENSIONS,
        }
        if val in ext_map:
            q = Q()
            for ext in ext_map[val]:
                q |= Q(original_filename__iendswith=ext)
            if val == 'image':
                q |= Q(content_type__istartswith='image/')
            return queryset.filter(q)
        if val == 'other':
            known = IMAGE_EXTENSIONS | PDF_EXTENSIONS | SPREADSHEET_EXTENSIONS | DOCUMENT_EXTENSIONS
            qs = queryset
            for ext in known:
                qs = qs.exclude(original_filename__iendswith=ext)
            return qs
        return queryset


SAFE_PREVIEW_MIME_TYPES = {
    '.png': 'image/png',
    '.jpg': 'image/jpeg',
    '.jpeg': 'image/jpeg',
    '.gif': 'image/gif',
    '.webp': 'image/webp',
    '.bmp': 'image/bmp',
    '.pdf': 'application/pdf',
    '.txt': 'text/plain; charset=utf-8',
    '.csv': 'text/plain; charset=utf-8',
}


class LeadFileViewSet(viewsets.ModelViewSet):
    """
    File Center API for attaching, filtering, and downloading files linked to Leads
    (proposals, images, contracts, quotations, documents, etc.).
    """
    serializer_class = LeadFileSerializer
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    filter_backends = [DjangoFilterBackend, SearchFilter, OrderingFilter]
    filterset_class = LeadFileFilter
    search_fields = ['title', 'original_filename', 'notes', 'lead__name', 'lead__company_name']
    ordering_fields = ['created_at', 'title', 'file_size', 'category']
    ordering = ['-created_at']

    def get_queryset(self):
        user = self.request.user
        scoped_leads = scope_leads(Lead.objects.all(), user)
        return LeadFile.objects.select_related('lead', 'uploaded_by').filter(lead__in=scoped_leads)

    def perform_create(self, serializer):
        uploaded_file = self.request.FILES.get('file')
        original_name = PurePath(uploaded_file.name).name if uploaded_file else ''
        title = (serializer.validated_data.get('title') or '').strip() or original_name
        file_size = uploaded_file.size if uploaded_file else 0
        content_type = getattr(uploaded_file, 'content_type', '') or ''

        instance = serializer.save(
            uploaded_by=self.request.user,
            title=title,
            original_filename=original_name,
            file_size=file_size,
            content_type=content_type[:120],
        )

        log_activity(
            entity_type=ActivityLog.EntityType.LEAD,
            entity_id=instance.lead_id,
            action=ActivityLog.ActionType.NOTE_ADDED,
            performed_by=self.request.user,
            notes=f"Attached file '{instance.title}' ({instance.get_category_display()}) via File Center",
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if not can_manage_leads(request.user) and instance.uploaded_by_id != request.user.id:
            return Response(
                {'success': False, 'message': 'You can only delete files you uploaded.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        return super().destroy(request, *args, **kwargs)

    @action(detail=True, methods=['get'])
    def download(self, request, pk=None):
        instance = self.get_object()
        if not instance.file:
            raise Http404
        try:
            file_handle = instance.file.open('rb')
        except FileNotFoundError as error:
            raise Http404 from error

        filename = instance.original_filename or PurePath(instance.file.name).name
        response = FileResponse(
            file_handle,
            as_attachment=True,
            filename=filename,
            content_type='application/octet-stream',
        )
        response['X-Content-Type-Options'] = 'nosniff'
        return response

    @action(detail=True, methods=['get'])
    def preview(self, request, pk=None):
        instance = self.get_object()
        if not instance.file:
            raise Http404

        filename = instance.original_filename or PurePath(instance.file.name).name
        ext = PurePath(filename).suffix.lower()
        preview_mime = SAFE_PREVIEW_MIME_TYPES.get(ext)
        if not preview_mime:
            return Response(
                {'success': False, 'message': f'Inline preview is not supported for {ext or "this"} files.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            file_handle = instance.file.open('rb')
        except FileNotFoundError as error:
            raise Http404 from error

        response = FileResponse(
            file_handle,
            as_attachment=False,
            filename=filename,
            content_type=preview_mime,
        )
        response['X-Content-Type-Options'] = 'nosniff'
        return response
