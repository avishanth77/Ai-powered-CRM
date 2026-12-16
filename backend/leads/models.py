from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal

class LeadSource(models.Model):
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['name']
        verbose_name = 'Lead Source'
        verbose_name_plural = 'Lead Sources'

    def __str__(self):
        return self.name


class Pipeline(models.Model):
    """
    Sales Pipeline model supporting both the Default Global Pipeline and
    completely custom product-specific pipelines with independent stages,
    win probabilities, custom fields, and task automation rules.
    """
    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=140, unique=True)
    description = models.TextField(blank=True, default='')
    product = models.OneToOneField(
        'products.Product',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='custom_pipeline',
        help_text='Optional product that owns this custom pipeline.'
    )
    is_default = models.BooleanField(
        default=False,
        db_index=True,
        help_text='Marks the default global pipeline used when no product custom pipeline applies.'
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-is_default', 'name', 'id']
        verbose_name = 'Pipeline'
        verbose_name_plural = 'Pipelines'

    def __str__(self):
        if self.product_id:
            return f"{self.name} ({self.product.name})"
        return self.name

    @classmethod
    def get_default(cls):
        default = cls.objects.filter(is_default=True).first()
        if not default:
            default, _ = cls.objects.get_or_create(
                slug='default',
                defaults={
                    'name': 'Default Pipeline',
                    'description': 'Standard sales pipeline used across all products without a custom pipeline.',
                    'is_default': True,
                    'is_active': True,
                }
            )
            if not default.is_default:
                default.is_default = True
                default.save(update_fields=['is_default'])
        return default

    @classmethod
    def get_for_product(cls, product_or_id):
        pid = getattr(product_or_id, 'id', product_or_id)
        if pid:
            custom = cls.objects.filter(product_id=pid, is_active=True).first()
            if custom:
                return custom
        return cls.get_default()


class LeadStage(models.Model):
    pipeline = models.ForeignKey(
        Pipeline,
        on_delete=models.CASCADE,
        related_name='stages',
        null=True,
        blank=True,
        db_index=True
    )
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=120)
    description = models.TextField(blank=True, null=True)
    color = models.CharField(max_length=30, default='#6366F1')
    display_order = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False)
    require_manager_approval = models.BooleanField(default=False, help_text='Require manager approval before a lead can advance beyond this stage.')
    win_probability = models.PositiveIntegerField(
        default=10,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text='Win probability percentage for leads in this stage (0-100%).'
    )
    win_probability_reason = models.TextField(
        blank=True,
        default='',
        help_text='Rationale or milestone justification for this stage win probability.'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['display_order', 'id']
        verbose_name = 'Lead Stage'
        verbose_name_plural = 'Lead Stages'
        unique_together = [('pipeline', 'name'), ('pipeline', 'slug')]

    def save(self, *args, **kwargs):
        if not self.pipeline_id:
            self.pipeline = Pipeline.get_default()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


def get_default_stage(pipeline=None):
    target_pipeline = pipeline or Pipeline.get_default()
    qs = LeadStage.objects.filter(pipeline=target_pipeline, is_active=True)
    stage = (
        qs.filter(is_system=True, slug='new').first()
        or qs.filter(slug='new').first()
        or qs.order_by('display_order', 'id').first()
        or LeadStage.objects.filter(pipeline=target_pipeline).order_by('display_order', 'id').first()
    )
    return stage.id if stage else None


class Lead(models.Model):
    class Status:
        NEW = 'New'
        CONTACTED = 'Contacted'
        DEMO_SCHEDULED = 'Demo Scheduled'
        NEGOTIATION = 'Negotiation'
        QUALIFIED = 'Qualified'
        WON = 'Won'
        LOST = 'Lost'
        choices = [
            ('NEW', 'New'),
            ('CONTACTED', 'Contacted'),
            ('DEMO_SCHEDULED', 'Demo Scheduled'),
            ('NEGOTIATION', 'Negotiation'),
            ('QUALIFIED', 'Qualified'),
            ('WON', 'Won'),
            ('LOST', 'Lost'),
        ]

    class Priority(models.TextChoices):
        LOW = 'LOW', 'Low'
        MEDIUM = 'MEDIUM', 'Medium'
        HIGH = 'HIGH', 'High'
        URGENT = 'URGENT', 'Urgent'

    class ICPStatus(models.TextChoices):
        NOT_TESTED = 'NOT_TESTED', 'Not Tested'
        POOR_FIT = 'POOR_FIT', 'Poor Fit'
        POTENTIAL_FIT = 'POTENTIAL_FIT', 'Potential Fit'
        GOOD_FIT = 'GOOD_FIT', 'Good Fit'
        STRONG_ICP_FIT = 'STRONG_ICP_FIT', 'Strong ICP Fit'

    class PLDStatus(models.TextChoices):
        NOT_ASSESSED = 'NOT_ASSESSED', 'Not Assessed'
        UNQUALIFIED = 'UNQUALIFIED', 'Unqualified'
        QUALIFIED_PLD = 'QUALIFIED_PLD', 'Qualified PLD'

    class LeadType(models.TextChoices):
        INBOUND = 'INBOUND', 'Inbound'
        OUTBOUND = 'OUTBOUND', 'Outbound'
        REFERRAL = 'REFERRAL', 'Referral'
        PARTNER = 'PARTNER', 'Partner'
        EVENT = 'EVENT', 'Event / Trade Show'
        EXISTING_CUSTOMER = 'EXISTING_CUSTOMER', 'Existing Customer'
        OTHER = 'OTHER', 'Other'

    class BuyingRole(models.TextChoices):
        DECISION_MAKER = 'DECISION_MAKER', 'Decision Maker'
        INFLUENCER = 'INFLUENCER', 'Influencer'
        BUDGET_HOLDER = 'BUDGET_HOLDER', 'Budget Holder'
        CHAMPION = 'CHAMPION', 'Champion'
        END_USER = 'END_USER', 'End User'
        GATEKEEPER = 'GATEKEEPER', 'Gatekeeper'
        OTHER = 'OTHER', 'Other'

    class CompanySize(models.TextChoices):
        SIZE_1_10 = '1-10', '1-10 employees'
        SIZE_11_50 = '11-50', '11-50 employees'
        SIZE_51_200 = '51-200', '51-200 employees'
        SIZE_201_500 = '201-500', '201-500 employees'
        SIZE_501_1000 = '501-1000', '501-1000 employees'
        SIZE_1000_PLUS = '1000+', '1000+ employees'

    class BuyingIntent(models.TextChoices):
        HIGH = 'HIGH', 'High'
        MEDIUM = 'MEDIUM', 'Medium'
        LOW = 'LOW', 'Low'

    class PurchasingTimeline(models.TextChoices):
        IMMEDIATE = 'IMMEDIATE', 'Immediate (< 1 month)'
        M_1_3 = '1_3_MONTHS', '1 - 3 months'
        M_3_6 = '3_6_MONTHS', '3 - 6 months'
        M_6_12 = '6_12_MONTHS', '6 - 12 months'
        NO_TIMELINE = 'NO_TIMELINE', 'No immediate plan'

    name = models.CharField(max_length=150, blank=True, default='Prospect Lead')
    phone = models.CharField(max_length=25, blank=True, default='', db_index=True)
    email = models.EmailField(blank=True, null=True, db_index=True)
    company_name = models.CharField(max_length=150, blank=True, null=True, db_index=True)
    source = models.ForeignKey(
        LeadSource,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='leads'
    )
    pipeline = models.ForeignKey(
        Pipeline,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='leads',
        db_index=True
    )
    stage = models.ForeignKey(
        LeadStage,
        on_delete=models.PROTECT,
        related_name='leads',
        db_index=True
    )
    priority = models.CharField(
        max_length=20,
        choices=Priority.choices,
        default=Priority.MEDIUM,
        db_index=True
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_leads',
        db_index=True
    )
    expected_value = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    address = models.TextField(blank=True, null=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_leads'
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    converted_at = models.DateTimeField(null=True, blank=True)
    lost_reason = models.TextField(blank=True, null=True)
    icp_status = models.CharField(
        max_length=20,
        choices=ICPStatus.choices,
        default=ICPStatus.NOT_TESTED,
        db_index=True
    )
    pld_score = models.PositiveIntegerField(
        default=0,
        help_text='Points earned by the most recent PLD assessment.',
    )
    pld_status = models.CharField(
        max_length=20,
        choices=PLDStatus.choices,
        default=PLDStatus.NOT_ASSESSED,
        db_index=True
    )
    win_probability_override = models.PositiveIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text='Custom win probability override (0-100%). If empty, defaults to stage win probability.'
    )
    win_probability_reason = models.TextField(
        blank=True,
        default='',
        help_text='Reason for deal win probability or override justification.'
    )
    website_deleted_flag = models.BooleanField(
        default=False,
        help_text='Set when a linked website person requested deletion (flagged for manager review)'
    )

    # --- HubSpot Extended Fields ---
    # Contact Information
    first_name = models.CharField(max_length=80, blank=True, default='')
    last_name = models.CharField(max_length=80, blank=True, default='')
    mobile_phone = models.CharField(max_length=25, blank=True, default='')
    job_title = models.CharField(max_length=100, blank=True, default='')
    department = models.CharField(max_length=100, blank=True, default='')
    linkedin_url = models.URLField(blank=True, null=True)
    buying_role = models.CharField(
        max_length=50,
        choices=BuyingRole.choices,
        blank=True,
        default=''
    )

    # Company Information
    website = models.URLField(blank=True, null=True)
    industry = models.CharField(max_length=100, blank=True, default='')
    company_size = models.CharField(
        max_length=50,
        choices=CompanySize.choices,
        blank=True,
        default=''
    )
    annual_revenue = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    country = models.CharField(max_length=100, blank=True, default='')
    state = models.CharField(max_length=100, blank=True, default='')
    city = models.CharField(max_length=100, blank=True, default='')

    # Lead Qualification
    lead_score = models.IntegerField(default=0)
    buying_intent = models.CharField(
        max_length=20,
        choices=BuyingIntent.choices,
        default=BuyingIntent.MEDIUM,
        blank=True
    )
    estimated_budget = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.00'))]
    )
    customer_requirements = models.TextField(blank=True, default='')
    purchasing_timeline = models.CharField(
        max_length=50,
        choices=PurchasingTimeline.choices,
        blank=True,
        default=''
    )
    decision_maker = models.CharField(max_length=150, blank=True, default='')
    competitor_info = models.TextField(blank=True, default='')
    qualification_notes = models.TextField(blank=True, default='')

    # Sales Information
    lead_type = models.CharField(
        max_length=50,
        choices=LeadType.choices,
        default=LeadType.INBOUND,
        blank=True
    )
    partner = models.ForeignKey(
        'partners.Partner',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='leads',
        db_index=True
    )
    previous_stage = models.ForeignKey(
        'LeadStage',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='exited_leads'
    )
    stage_entered_at = models.DateTimeField(null=True, blank=True)
    expected_close_date = models.DateField(null=True, blank=True)
    next_followup_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['phone']),
            models.Index(fields=['email']),
            models.Index(fields=['pipeline']),
            models.Index(fields=['stage']),
            models.Index(fields=['assigned_to']),
            models.Index(fields=['partner']),
            models.Index(fields=['created_at']),
        ]

    @property
    def status(self):
        return self.stage.name if self.stage else ''

    @status.setter
    def status(self, value):
        if isinstance(value, LeadStage):
            self.stage = value
            if value.pipeline_id:
                self.pipeline_id = value.pipeline_id
        elif isinstance(value, str):
            val = value.strip()
            target_pipeline = self.pipeline if self.pipeline_id else Pipeline.get_default()
            stage_q = (
                models.Q(slug__iexact=val.lower().replace('_', '-')) |
                models.Q(slug__iexact=val) |
                models.Q(name__iexact=val)
            )
            stage = LeadStage.objects.filter(pipeline=target_pipeline).filter(stage_q).first()
            if not stage:
                stage = LeadStage.objects.filter(stage_q).first()
            if stage:
                self.stage = stage
                if stage.pipeline_id:
                    self.pipeline_id = stage.pipeline_id

    @property
    def effective_win_probability(self):
        if self.stage and (self.stage.slug == 'lost' or self.stage.name.lower() == 'lost'):
            return 0
        if self.win_probability_override is not None:
            return self.win_probability_override
        if self.stage and hasattr(self.stage, 'win_probability'):
            return self.stage.win_probability
        return 0

    @property
    def effective_win_probability_reason(self):
        if self.stage and (self.stage.slug == 'lost' or self.stage.name.lower() == 'lost'):
            return self.lost_reason or self.win_probability_reason or "Deal marked as lost"
        if self.win_probability_reason:
            return self.win_probability_reason
        if self.stage and hasattr(self.stage, 'win_probability_reason'):
            return self.stage.win_probability_reason
        return ''

    @property
    def weighted_value(self):
        val = self.expected_value or Decimal('0.00')
        prob = Decimal(self.effective_win_probability)
        return (val * prob / Decimal('100.00')).quantize(Decimal('0.01'))

    def get_stage_task_summary(self, stage=None):
        target_stage = stage or self.stage
        if not target_stage or not getattr(self, 'pk', None):
            return {
                'total': 0,
                'completed': 0,
                'mandatory_total': 0,
                'mandatory_completed': 0,
                'mandatory_pending': 0,
                'percent': 100,
                'status': 'STAGE_COMPLETED',
                'status_label': 'Stage Completed',
                'can_progress': True,
            }
        tasks = list(self.stage_tasks.filter(stage=target_stage))
        total = len(tasks)
        if total == 0:
            return {
                'total': 0,
                'completed': 0,
                'mandatory_total': 0,
                'mandatory_completed': 0,
                'mandatory_pending': 0,
                'percent': 100,
                'status': 'STAGE_COMPLETED',
                'status_label': 'Stage Completed',
                'can_progress': True,
            }

        completed = sum(1 for t in tasks if t.status == 'COMPLETED')
        mandatory_tasks = [t for t in tasks if t.is_mandatory]
        mandatory_total = len(mandatory_tasks)
        mandatory_completed = sum(1 for t in mandatory_tasks if t.status == 'COMPLETED')
        mandatory_pending = mandatory_total - mandatory_completed
        percent = int(round((completed / total) * 100)) if total > 0 else 100

        if mandatory_total > 0 and mandatory_pending > 0:
            has_progress = any(t.status in ('IN_PROGRESS', 'COMPLETED') for t in tasks)
            status_code = 'TASKS_IN_PROGRESS' if has_progress else 'TASKS_PENDING'
            status_label = 'Tasks In Progress' if has_progress else 'Tasks Pending'
            can_progress = False
        else:
            status_code = 'READY_FOR_NEXT_STAGE' if completed < total else 'STAGE_COMPLETED'
            status_label = 'Ready for Next Stage' if completed < total else 'Stage Completed'
            can_progress = True

        return {
            'total': total,
            'completed': completed,
            'mandatory_total': mandatory_total,
            'mandatory_completed': mandatory_completed,
            'mandatory_pending': mandatory_pending,
            'percent': percent,
            'status': status_code,
            'status_label': status_label,
            'can_progress': can_progress,
        }

    def save(self, *args, **kwargs):
        from django.utils import timezone
        if self.stage_id and self.stage and self.stage.pipeline_id:
            self.pipeline_id = self.stage.pipeline_id
        elif not self.pipeline_id:
            self.pipeline = Pipeline.get_default()

        if not self.stage_id:
            target_pipeline = self.pipeline or Pipeline.get_default()
            default_stage = (
                LeadStage.objects.filter(pipeline=target_pipeline, is_system=True, slug='new').first()
                or LeadStage.objects.filter(pipeline=target_pipeline, slug='new').first()
                or LeadStage.objects.filter(pipeline=target_pipeline).order_by('display_order', 'id').first()
                or LeadStage.objects.filter(is_system=True, slug='new').first()
                or LeadStage.objects.order_by('display_order', 'id').first()
            )
            if default_stage:
                self.stage = default_stage
                if default_stage.pipeline_id:
                    self.pipeline_id = default_stage.pipeline_id

        # Stage change tracking
        if self.pk:
            orig = Lead.objects.filter(pk=self.pk).only('stage_id').first()
            if orig and orig.stage_id != self.stage_id:
                self.previous_stage_id = orig.stage_id
                self.stage_entered_at = timezone.now()
        elif not self.stage_entered_at:
            self.stage_entered_at = timezone.now()

        # If entering Won stage, record converted_at timestamp for progression target tracking
        if self.stage and (getattr(self.stage, 'slug', '') == 'won' or getattr(self.stage, 'win_probability', 0) == 100):
            if not self.converted_at:
                self.converted_at = timezone.now()

        # Synchronize first_name/last_name with name
        if (self.first_name or self.last_name) and (not self.name or self.name == 'Prospect Lead'):
            self.name = f"{self.first_name} {self.last_name}".strip()
        elif self.name and self.name != 'Prospect Lead' and not self.first_name and not self.last_name:
            parts = self.name.strip().split(' ', 1)
            self.first_name = parts[0]
            if len(parts) > 1:
                self.last_name = parts[1]

        is_new = not self.pk
        super().save(*args, **kwargs)
        if is_new and self.stage and not getattr(self, '_skip_stage_tasks', False):
            try:
                from leads.services.progression import instantiate_stage_tasks
                instantiate_stage_tasks(self, self.stage, actor=getattr(self, 'created_by', None))
            except Exception:
                pass

    def __str__(self):
        return f"{self.name} ({self.company_name or 'No Company'}) - {self.status}"


class LeadNote(models.Model):
    class NoteType(models.TextChoices):
        CALL = 'CALL', 'Phone Call'
        WHATSAPP = 'WHATSAPP', 'WhatsApp'
        EMAIL = 'EMAIL', 'Email'
        MEETING = 'MEETING', 'Meeting'
        DEMO = 'DEMO', 'Demo'
        OBJECTION = 'OBJECTION', 'Objection'
        GENERAL = 'GENERAL', 'General'

    lead = models.ForeignKey(
        Lead,
        on_delete=models.CASCADE,
        related_name='notes'
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='lead_notes'
    )
    note_type = models.CharField(
        max_length=20,
        choices=NoteType.choices,
        default=NoteType.GENERAL
    )
    note_text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.note_type} on Lead #{self.lead_id} by {self.user}"


class LeadHandover(models.Model):
    lead = models.ForeignKey(
        Lead,
        on_delete=models.CASCADE,
        related_name='handovers'
    )
    previous_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='handovers_from'
    )
    new_assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='handovers_to'
    )
    reason = models.TextField()
    handed_over_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='handovers_performed'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Lead Handover'
        verbose_name_plural = 'Lead Handovers'

    def __str__(self):
        prev = self.previous_assignee.get_full_name() if self.previous_assignee else 'Unassigned'
        new = self.new_assignee.get_full_name() if self.new_assignee else 'None'
        return f"Handover for Lead #{self.lead_id}: {prev} -> {new}"


class InternalComment(models.Model):
    """
    Internal discussion system for team members on leads.
    Completely separated from customer communication notes (LeadNote).
    Supports threaded replies, editing, soft-deletion, and mentions.
    """
    lead = models.ForeignKey(
        Lead,
        on_delete=models.CASCADE,
        related_name='internal_comments'
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='internal_comments'
    )
    parent = models.ForeignKey(
        'self',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='replies'
    )
    content = models.TextField()
    is_edited = models.BooleanField(default=False)
    is_deleted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['created_at']
        verbose_name = 'Internal Comment'
        verbose_name_plural = 'Internal Comments'

    def __str__(self):
        return f"Comment #{self.id} on Lead #{self.lead_id} by {self.author}"


class CommentMention(models.Model):
    """
    Tracks internal @mentions within comments for active team members.
    """
    comment = models.ForeignKey(
        InternalComment,
        on_delete=models.CASCADE,
        related_name='mentions'
    )
    mentioned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='comment_mentions'
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('comment', 'mentioned_user')
        verbose_name = 'Comment Mention'
        verbose_name_plural = 'Comment Mentions'

    def __str__(self):
        return f"Mention of {self.mentioned_user} in Comment #{self.comment_id}"



class StageTaskRule(models.Model):
    """
    Automated task assignment rule triggered when a lead transitions to a specific stage.
    Completely customizable: trigger stage, task purpose, custom title & template notes,
    assignment strategy (Lead Owner, Specific User, Round Robin, Stage Mover, Lead Creator),
    dynamic due date offset (minutes, hours, days, weeks), and lead priority filtering.
    """
    class AssigneeStrategy(models.TextChoices):
        LEAD_OWNER = 'LEAD_OWNER', 'Lead Owner / Assigned Rep'
        SPECIFIC_USER = 'SPECIFIC_USER', 'Specific User'
        ROUND_ROBIN = 'ROUND_ROBIN', 'Round Robin'
        STAGE_MOVER = 'STAGE_MOVER', 'User Moving Stage'
        LEAD_CREATOR = 'LEAD_CREATOR', 'Lead Creator'

    class OffsetUnit(models.TextChoices):
        MINUTES = 'MINUTES', 'Minutes'
        HOURS = 'HOURS', 'Hours'
        DAYS = 'DAYS', 'Days'
        WEEKS = 'WEEKS', 'Weeks'

    TASK_PURPOSES = [
        ('Phone Call', 'Phone Call'),
        ('WhatsApp', 'WhatsApp'),
        ('Meeting', 'Meeting'),
        ('Demo', 'Demo'),
        ('Email', 'Email'),
        ('Proposal', 'Proposal'),
        ('Payment Follow-up', 'Payment Follow-up'),
        ('Other', 'Other'),
    ]

    stage = models.ForeignKey(
        LeadStage,
        on_delete=models.CASCADE,
        related_name='task_rules',
        help_text='Pipeline stage that triggers this task automation.'
    )
    name = models.CharField(
        max_length=150,
        help_text='Descriptive name for the automated task rule.'
    )
    purpose = models.CharField(
        max_length=50,
        choices=TASK_PURPOSES,
        default='Phone Call',
        help_text='Follow-up task purpose/type.'
    )
    title = models.CharField(
        max_length=200,
        blank=True,
        default='',
        help_text='Task summary or headline.'
    )
    description_template = models.TextField(
        blank=True,
        default='',
        help_text='Template for task instructions/notes. Placeholders: {lead_name}, {company_name}, {phone}, {email}, {stage_name}, {priority}, {assigned_to}.'
    )
    assignee_strategy = models.CharField(
        max_length=30,
        choices=AssigneeStrategy.choices,
        default=AssigneeStrategy.LEAD_OWNER,
        help_text='How the task assignee is determined.'
    )
    specific_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='specific_stage_task_rules',
        help_text='Target user when strategy is Specific User.'
    )
    fallback_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+',
        help_text='Fallback assignee when lead owner is unset or strategy yields no assignee.'
    )
    round_robin_users = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='round_robin_stage_task_rules',
        help_text='Pool of users to rotate assignments among when strategy is Round Robin.'
    )
    last_round_robin_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+',
        help_text='Last user selected in round-robin sequence.'
    )
    due_offset_value = models.PositiveIntegerField(
        default=1,
        help_text='Number of units after stage transition when task is due.'
    )
    due_offset_unit = models.CharField(
        max_length=20,
        choices=OffsetUnit.choices,
        default=OffsetUnit.DAYS,
        help_text='Offset unit (Minutes, Hours, Days, Weeks).'
    )
    priority_filter = models.CharField(
        max_length=20,
        default='ALL',
        help_text='Condition: Trigger only for leads with matching priority, or ALL.'
    )
    is_mandatory = models.BooleanField(
        default=True,
        help_text='If true, this task must be completed before the lead can advance to the next stage.'
    )
    order = models.PositiveIntegerField(
        default=1,
        help_text='Display and execution order in the stage sequence.'
    )
    dependency = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='dependent_rules',
        help_text='Prerequisite rule in this stage that must be completed first.'
    )
    task_priority = models.CharField(
        max_length=20,
        choices=Lead.Priority.choices,
        default=Lead.Priority.MEDIUM,
        help_text='Priority assigned to the instantiated task.'
    )
    requires_approval = models.BooleanField(
        default=False,
        help_text='If true, completing this task requires manager sign-off.'
    )
    prevent_duplicate = models.BooleanField(
        default=True,
        help_text='Prevent creating duplicate task if a pending task of same purpose exists for this lead.'
    )
    is_active = models.BooleanField(
        default=True,
        help_text='Enable or disable this automation rule.'
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_stage_task_rules'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['stage', 'id']
        verbose_name = 'Stage Task Automation Rule'
        verbose_name_plural = 'Stage Task Automation Rules'

    def __str__(self):
        return f"Rule: {self.name} [{self.stage.name} -> {self.purpose}]"


class LeadStageTask(models.Model):
    """
    An instantiated task assigned to a lead for a specific pipeline stage.
    Controls lead progression: leads cannot advance to the next stage
    until all mandatory stage tasks are completed.
    """
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        COMPLETED = 'COMPLETED', 'Completed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    lead = models.ForeignKey(
        Lead,
        on_delete=models.CASCADE,
        related_name='stage_tasks',
        help_text='The lead this task belongs to.'
    )
    stage = models.ForeignKey(
        LeadStage,
        on_delete=models.CASCADE,
        related_name='lead_stage_tasks',
        help_text='The pipeline stage this task must be performed in.'
    )
    rule = models.ForeignKey(
        StageTaskRule,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='instantiated_tasks',
        help_text='The automated rule that spawned this task, if any.'
    )
    follow_up = models.ForeignKey(
        'followups.FollowUp',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='stage_task_links',
        help_text='Corresponding FollowUp record for calendar and notifications.'
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default='')
    purpose = models.CharField(max_length=50, default='Other')
    priority = models.CharField(
        max_length=20,
        choices=Lead.Priority.choices,
        default=Lead.Priority.MEDIUM
    )
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_stage_tasks'
    )
    due_date = models.DateTimeField(db_index=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True
    )
    is_mandatory = models.BooleanField(
        default=True,
        help_text='If true, this task must be completed before the lead can advance.'
    )
    order = models.PositiveIntegerField(default=1)
    dependency = models.ForeignKey(
        'self',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='dependents',
        help_text='Prerequisite task on this lead that should be completed first.'
    )
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='completed_stage_tasks'
    )
    outcome_notes = models.TextField(blank=True, default='')
    requires_approval = models.BooleanField(default=False)
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_stage_tasks'
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['stage__display_order', 'order', 'due_date', 'id']
        indexes = [
            models.Index(fields=['lead', 'stage', 'status']),
            models.Index(fields=['assigned_to', 'status']),
            models.Index(fields=['due_date']),
        ]
        verbose_name = 'Lead Stage Task'
        verbose_name_plural = 'Lead Stage Tasks'

    def __str__(self):
        return f"[{self.stage.name}] {self.title} ({self.status}) for Lead #{self.lead_id}"

    @property
    def is_overdue(self):
        from django.utils import timezone
        return self.status in [self.Status.PENDING, self.Status.IN_PROGRESS] and self.due_date < timezone.now()

    @property
    def is_blocked_by_dependency(self):
        if not self.dependency_id:
            return False
        return self.dependency.status != self.Status.COMPLETED


class CustomPropertyDefinition(models.Model):
    """
    Dynamic property configuration enabling managers to define custom lead fields
    with rich validation, custom sections, ordering, and field types.
    """
    class FieldType(models.TextChoices):
        TEXT = 'text', 'Single-line Text'
        NUMBER = 'number', 'Number'
        EMAIL = 'email', 'Email Address'
        PHONE = 'phone', 'Phone Number'
        URL = 'url', 'URL / Website'
        DATE = 'date', 'Date'
        DROPDOWN = 'dropdown', 'Dropdown Select'
        MULTI_SELECT = 'multi_select', 'Multi-Select'
        CHECKBOX = 'checkbox', 'Checkbox (Boolean)'
        CURRENCY = 'currency', 'Currency'
        TEXTAREA = 'textarea', 'Multi-line Textarea'

    class Section(models.TextChoices):
        CONTACT = 'contact', 'Contact Information'
        COMPANY = 'company', 'Company Information'
        QUALIFICATION = 'qualification', 'Lead Qualification'
        SALES = 'sales', 'Sales Information'
        CUSTOM = 'custom', 'Custom Properties'
        STAGE = 'stage', 'Stage-Specific Properties'

    name = models.SlugField(max_length=60, unique=True, help_text='Machine-safe key (e.g. region_tier)')
    label = models.CharField(max_length=100, help_text='User-facing label')
    field_type = models.CharField(max_length=30, choices=FieldType.choices, default=FieldType.TEXT)
    section = models.CharField(max_length=30, choices=Section.choices, default=Section.CUSTOM)
    stage = models.ForeignKey(
        'leads.LeadStage',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='custom_properties',
        help_text='If set, this field belongs specifically to this pipeline stage'
    )
    options = models.JSONField(blank=True, default=list, help_text='Dropdown / multi-select options list')
    is_mandatory = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=1)
    placeholder = models.CharField(max_length=150, blank=True, default='')
    help_text = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['section', 'display_order', 'id']
        verbose_name = 'Custom Property Definition'
        verbose_name_plural = 'Custom Property Definitions'

    def __str__(self):
        return f"{self.label} ({self.name}) [{self.field_type}]"


class CustomPropertyValue(models.Model):
    """
    Stores lead-specific values for defined custom properties.
    Supports both scalar text representation and structured JSON data.
    """
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name='custom_property_values')
    property_def = models.ForeignKey(CustomPropertyDefinition, on_delete=models.CASCADE, related_name='values')
    value_text = models.TextField(blank=True, default='')
    value_json = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('lead', 'property_def')
        indexes = [
            models.Index(fields=['lead', 'property_def']),
        ]
        verbose_name = 'Custom Property Value'
        verbose_name_plural = 'Custom Property Values'

    @property
    def value(self):
        return self.value_json if self.value_json is not None else self.value_text

    def __str__(self):
        return f"{self.property_def.label} for Lead #{self.lead_id}"


class LeadAssignmentConfig(models.Model):
    """
    Global auto-assignment configuration allowing Managers/Admins to customize
    how incoming leads are automatically distributed among salesmen.
    """
    class Strategy(models.TextChoices):
        ROUND_ROBIN = 'ROUND_ROBIN', 'Round Robin (Even Distribution)'
        LEAST_LOADED = 'LEAST_LOADED', 'Least Loaded (Workload Balanced)'
        SPECIFIC_USER = 'SPECIFIC_USER', 'Specific Salesperson'

    is_enabled = models.BooleanField(
        default=True,
        help_text='Enable or disable automatic lead assignment.'
    )
    strategy = models.CharField(
        max_length=30,
        choices=Strategy.choices,
        default=Strategy.ROUND_ROBIN,
        help_text='Distribution strategy across active salesmen.'
    )
    specific_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='default_assigned_configs',
        help_text='Default salesperson when strategy is SPECIFIC_USER.'
    )
    fallback_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='fallback_assigned_configs',
        help_text='Fallback salesperson if no pool users are available.'
    )
    salesmen_pool = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='assignment_pools',
        help_text='Pool of salespeople eligible for round-robin / least-loaded distribution.'
    )
    last_assigned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+',
        help_text='Last user selected in round-robin sequence.'
    )
    notify_salesman = models.BooleanField(
        default=True,
        help_text='Send in-app notification to salesman upon assignment.'
    )
    auto_assign_web_to_lead = models.BooleanField(
        default=True,
        help_text='Auto-assign leads arriving through Web-to-Lead forms.'
    )
    auto_assign_csv_import = models.BooleanField(
        default=True,
        help_text='Auto-assign leads imported via CSV when no owner is specified.'
    )
    auto_assign_manual_create = models.BooleanField(
        default=True,
        help_text='Auto-assign manually created leads when owner is left blank.'
    )
    updated_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'Lead Assignment Configuration'
        verbose_name_plural = 'Lead Assignment Configurations'

    @classmethod
    def get_solo(cls):
        obj = cls.objects.first()
        if not obj:
            obj = cls.objects.create()
        return obj

    def __str__(self):
        return f"Lead Assignment Config ({self.strategy}, Enabled={self.is_enabled})"


class LeadAssignmentRule(models.Model):
    """
    Custom conditional routing rules that assign leads to specific salesmen
    or custom pools based on lead attributes (Source, Product, Country, etc.).
    """
    name = models.CharField(max_length=150, help_text='Descriptive rule name, e.g. "Website Inquiries to Digital Team"')
    is_active = models.BooleanField(default=True)
    order = models.PositiveIntegerField(default=1, help_text='Evaluation order (lower evaluates first)')
    
    # Matching Criteria
    source = models.ForeignKey(
        'leads.LeadSource',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assignment_rules',
        help_text='Match leads with this Source (empty matches any).'
    )
    lead_type = models.CharField(
        max_length=30,
        blank=True,
        default='',
        help_text='Match leads with this Lead Type (e.g. INBOUND, OUTBOUND; empty matches any).'
    )
    country = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text='Match leads from this country (case-insensitive substring; empty matches any).'
    )
    product = models.ForeignKey(
        'products.Product',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assignment_rules',
        help_text='Match leads requesting this product (empty matches any).'
    )

    # Assignment Action
    strategy = models.CharField(
        max_length=30,
        choices=LeadAssignmentConfig.Strategy.choices,
        default=LeadAssignmentConfig.Strategy.ROUND_ROBIN
    )
    specific_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='specific_lead_rules'
    )
    salesmen_pool = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name='rule_assignment_pools'
    )
    last_assigned_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = 'Lead Assignment Rule'
        verbose_name_plural = 'Lead Assignment Rules'

    def __str__(self):
        return f"Rule #{self.order}: {self.name} ({self.strategy})"




class WebsiteProfile(models.Model):
    """Stores website attribution, classification, consent, and activity summary for a website person."""

    class Classification(models.TextChoices):
        GENUINE = 'genuine', 'Genuine'
        UNCLASSIFIED = 'unclassified', 'Unclassified'
        INTERNAL = 'internal', 'Internal'
        TEST = 'test', 'Test'
        SPAM = 'spam', 'Spam'

    website_lead_id = models.UUIDField(unique=True)
    contact = models.OneToOneField('contacts.Contact', on_delete=models.CASCADE, related_name='website_profile')
    lead = models.ForeignKey(
        'leads.Lead',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='website_profiles',
    )
    classification = models.CharField(max_length=20, choices=Classification.choices, db_index=True)
    classification_reason = models.CharField(max_length=200, blank=True, default='')
    email_verified = models.BooleanField(default=False)
    auth_method = models.CharField(max_length=10, blank=True, default='')
    first_capture_method = models.CharField(max_length=20, blank=True, default='')
    last_capture_method = models.CharField(max_length=20, blank=True, default='')

    # First touch (written once)
    first_channel = models.CharField(max_length=40, blank=True, default='', db_index=True)
    first_utm_source = models.CharField(max_length=100, blank=True, default='')
    first_utm_medium = models.CharField(max_length=100, blank=True, default='')
    first_utm_campaign = models.CharField(max_length=150, blank=True, default='', db_index=True)
    first_utm_term = models.CharField(max_length=150, blank=True, default='')
    first_utm_content = models.CharField(max_length=150, blank=True, default='')
    first_click_id = models.BooleanField(default=False)
    first_referrer_host = models.CharField(max_length=200, blank=True, default='')
    first_landing_page = models.CharField(max_length=500, blank=True, default='')
    first_touch_at = models.DateTimeField(null=True, blank=True)

    # Latest touch (replaced when newer)
    latest_channel = models.CharField(max_length=40, blank=True, default='', db_index=True)
    latest_utm_source = models.CharField(max_length=100, blank=True, default='')
    latest_utm_medium = models.CharField(max_length=100, blank=True, default='')
    latest_utm_campaign = models.CharField(max_length=150, blank=True, default='', db_index=True)
    latest_utm_term = models.CharField(max_length=150, blank=True, default='')
    latest_utm_content = models.CharField(max_length=150, blank=True, default='')
    latest_click_id = models.BooleanField(default=False)
    latest_referrer_host = models.CharField(max_length=200, blank=True, default='')
    latest_landing_page = models.CharField(max_length=500, blank=True, default='')
    latest_touch_at = models.DateTimeField(null=True, blank=True)

    products_interest = models.JSONField(default=list, blank=True)
    products_viewed = models.JSONField(default=list, blank=True)
    chat_answers = models.JSONField(default=dict, blank=True)
    company_size_raw = models.CharField(max_length=40, blank=True, default='')
    country_source = models.CharField(max_length=20, blank=True, default='')
    time_zone = models.CharField(max_length=64, blank=True, default='')
    updates_opt_in = models.BooleanField(default=False)
    updates_opt_in_at = models.DateTimeField(null=True, blank=True)
    whatsapp_ok = models.BooleanField(default=False)
    submissions = models.PositiveIntegerField(default=0)
    sign_in_count = models.PositiveIntegerField(default=0)
    website_created_at = models.DateTimeField(null=True, blank=True)
    last_sign_in_at = models.DateTimeField(null=True, blank=True)
    last_activity_at = models.DateTimeField(null=True, blank=True, db_index=True)
    website_updated_at = models.DateTimeField()
    possible_duplicate_of = models.ForeignKey(
        'contacts.Contact',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='+',
    )
    synced_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-website_updated_at', '-id']

    def __str__(self):
        return f"WebsiteProfile #{self.id} ({self.website_lead_id})"


class WebsiteSyncState(models.Model):
    """Singleton configuration and health state for server-to-server website sync."""

    enabled = models.BooleanField(default=False)
    secret_hash = models.CharField(max_length=128, blank=True, default='')
    secret_preview = models.CharField(max_length=32, blank=True, default='')
    secret_rotated_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True, default='')
    rows_received_24h = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = 'Website Sync State'
        verbose_name_plural = 'Website Sync State'

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @staticmethod
    def hash_secret(raw_secret: str) -> str:
        import hashlib
        return hashlib.sha256(raw_secret.encode('utf-8')).hexdigest()

    def generate_secret(self, save: bool = True) -> str:
        import secrets
        from django.utils import timezone
        raw_secret = f"ent_wsync_{secrets.token_urlsafe(32)}"
        self.secret_hash = self.hash_secret(raw_secret)
        self.secret_preview = f"{raw_secret[:14]}...{raw_secret[-4:]}"
        self.secret_rotated_at = timezone.now()
        if save:
            self.save(update_fields=['secret_hash', 'secret_preview', 'secret_rotated_at'])
        return raw_secret


class WebsiteInquiry(models.Model):
    """Website enquiry, demo request, calendar booking, or unverified repeat contact."""

    class Kind(models.TextChoices):
        CONTACT_ENQUIRY = 'contact_enquiry', 'Contact Enquiry'
        DEMO_REQUEST = 'demo_request', 'Demo Request'
        CALENDAR_BOOKING = 'calendar_booking', 'Calendar Booking'
        WEB_TO_LEAD_REPEAT = 'web_to_lead_repeat', 'Web-to-Lead Repeat'

    external_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    kind = models.CharField(max_length=30, choices=Kind.choices, default=Kind.WEB_TO_LEAD_REPEAT)
    profile = models.ForeignKey(
        WebsiteProfile,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='inquiries',
    )
    contact = models.ForeignKey(
        'contacts.Contact',
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='website_inquiries',
    )
    lead = models.ForeignKey(
        Lead,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='website_inquiries',
    )
    name = models.TextField(blank=True)
    email = models.TextField(blank=True)
    phone = models.TextField(blank=True)
    company_name = models.TextField(blank=True)
    subject = models.TextField(blank=True)
    message = models.TextField(blank=True)
    interests = models.JSONField(default=list, blank=True)
    products = models.JSONField(default=list, blank=True)
    page_url = models.CharField(max_length=500, blank=True, default='')
    touch = models.JSONField(default=dict, blank=True)
    website_status = models.CharField(max_length=20, blank=True, default='')
    meeting_at = models.DateTimeField(null=True, blank=True)
    handled = models.BooleanField(default=False)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name='handled_website_inquiries',
    )
    handled_at = models.DateTimeField(null=True, blank=True)
    occurred_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['lead', 'created_at']),
        ]


class LeadFile(models.Model):
    """
    File Center attachment linked to a Lead (proposals, images, contracts, quotations, documents, etc.).
    """
    class FileCategory(models.TextChoices):
        PROPOSAL = 'PROPOSAL', 'Proposal'
        IMAGE = 'IMAGE', 'Image'
        CONTRACT = 'CONTRACT', 'Contract'
        QUOTATION = 'QUOTATION', 'Quotation'
        BROCHURE = 'BROCHURE', 'Brochure'
        DOCUMENT = 'DOCUMENT', 'Document'
        OTHER = 'OTHER', 'Other'

    lead = models.ForeignKey(
        Lead,
        on_delete=models.CASCADE,
        related_name='files',
        db_index=True,
    )
    title = models.CharField(max_length=200, blank=True, default='')
    category = models.CharField(
        max_length=20,
        choices=FileCategory.choices,
        default=FileCategory.DOCUMENT,
        db_index=True,
    )
    file = models.FileField(upload_to='leads/files/%Y/%m/')
    original_filename = models.CharField(max_length=255, blank=True, default='')
    file_size = models.PositiveBigIntegerField(default=0)
    content_type = models.CharField(max_length=120, blank=True, default='')
    notes = models.TextField(blank=True, default='')
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='uploaded_lead_files',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['lead', '-created_at']),
            models.Index(fields=['category', '-created_at']),
        ]

    def delete(self, *args, **kwargs):
        if self.file:
            try:
                self.file.delete(save=False)
            except Exception:
                pass
        super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.title or self.original_filename} ({self.category}) - Lead #{self.lead_id}"
