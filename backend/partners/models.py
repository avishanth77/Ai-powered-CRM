from decimal import Decimal
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction


class Partner(models.Model):
    """
    Channel / Commercial Partner organisation (Reseller, Referral, SI, Distributor, Technology).
    """
    class PartnerType(models.TextChoices):
        RESELLER = 'RESELLER', 'Reseller'
        REFERRAL = 'REFERRAL', 'Referral'
        SYSTEM_INTEGRATOR = 'SYSTEM_INTEGRATOR', 'System Integrator'
        DISTRIBUTOR = 'DISTRIBUTOR', 'Distributor'
        TECHNOLOGY = 'TECHNOLOGY', 'Technology'

    class Status(models.TextChoices):
        PROSPECT = 'PROSPECT', 'Prospect'
        ONBOARDING = 'ONBOARDING', 'Onboarding'
        ENABLED = 'ENABLED', 'Enabled'
        AUTHORISED = 'AUTHORISED', 'Authorised'
        ACTIVE = 'ACTIVE', 'Active'
        SUSPENDED = 'SUSPENDED', 'Suspended'
        INACTIVE = 'INACTIVE', 'Inactive'

    name = models.CharField(max_length=200, unique=True, db_index=True)
    code = models.CharField(max_length=50, unique=True, blank=True, db_index=True)
    partner_type = models.CharField(
        max_length=30,
        choices=PartnerType.choices,
        default=PartnerType.RESELLER,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PROSPECT,
        db_index=True,
    )
    territory = models.CharField(max_length=150, blank=True, default='', db_index=True)
    country = models.CharField(max_length=100, blank=True, default='')
    city = models.CharField(max_length=100, blank=True, default='')
    primary_contact_name = models.CharField(max_length=150, blank=True, default='')
    primary_contact_email = models.EmailField(blank=True, default='')
    primary_contact_phone = models.CharField(max_length=25, blank=True, default='')
    website = models.URLField(blank=True, default='')
    default_commission_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('10.00'),
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
    )
    commercial_terms = models.TextField(blank=True, default='')
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='owned_partners',
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_partners',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', 'partner_type']),
        ]

    def save(self, *args, **kwargs):
        if not self.code:
            with transaction.atomic():
                if not self.pk:
                    # Temporary placeholder so insert succeeds, then derive deterministic code
                    self.code = f"PRT-TMP-{Partner.objects.count() + 1}"
                    super().save(*args, **kwargs)
                    candidate = f"PRT-{self.pk:04d}"
                    idx = self.pk
                    while Partner.objects.filter(code=candidate).exclude(pk=self.pk).exists():
                        idx += 1
                        candidate = f"PRT-{idx:04d}"
                    self.code = candidate
                    super().save(update_fields=['code'])
                    return
                candidate = f"PRT-{self.pk:04d}"
                idx = self.pk
                while Partner.objects.filter(code=candidate).exclude(pk=self.pk).exists():
                    idx += 1
                    candidate = f"PRT-{idx:04d}"
                self.code = candidate
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name} ({self.code})"


class PartnerUser(models.Model):
    """
    Maps a CRM User (role=PARTNER_USER) to their Partner organisation and portal role.
    """
    class Role(models.TextChoices):
        PARTNER_ADMIN = 'PARTNER_ADMIN', 'Partner Admin'
        PARTNER_REP = 'PARTNER_REP', 'Partner Rep'

    partner = models.ForeignKey(
        Partner,
        on_delete=models.CASCADE,
        related_name='partner_users',
    )
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='partner_profile',
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.PARTNER_REP,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.email} @ {self.partner.name} ({self.role})"


class PartnerProduct(models.Model):
    """
    Authorisation of a Partner to sell/refer a specific Product with territory & commission terms.
    """
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending'
        AUTHORISED = 'AUTHORISED', 'Authorised'
        CERTIFIED = 'CERTIFIED', 'Certified'
        SUSPENDED = 'SUSPENDED', 'Suspended'
        EXPIRED = 'EXPIRED', 'Expired'

    partner = models.ForeignKey(
        Partner,
        on_delete=models.CASCADE,
        related_name='partner_products',
    )
    product = models.ForeignKey(
        'products.Product',
        on_delete=models.CASCADE,
        related_name='partner_authorisations',
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    territory = models.CharField(max_length=150, blank=True, default='')
    commission_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
    )
    valid_from = models.DateField(null=True, blank=True)
    valid_to = models.DateField(null=True, blank=True)
    authorised_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='authorised_partner_products',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('partner', 'product')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.partner.code} - {self.product.code} ({self.status})"


class DealRegistration(models.Model):
    """
    Partner Deal Registration submitted through the Partner Portal and reviewed by Partner Managers.
    Includes automated conflict detection and protection window tracking.
    """
    class Status(models.TextChoices):
        SUBMITTED = 'SUBMITTED', 'Submitted'
        CONFLICT_REVIEW = 'CONFLICT_REVIEW', 'Conflict Review'
        ACCEPTED = 'ACCEPTED', 'Accepted'
        ACTIVE = 'ACTIVE', 'Active'
        REJECTED = 'REJECTED', 'Rejected'
        EXPIRED = 'EXPIRED', 'Expired'
        CONVERTED = 'CONVERTED', 'Converted'

    registration_code = models.CharField(max_length=30, unique=True, blank=True, db_index=True)
    partner = models.ForeignKey(
        Partner,
        on_delete=models.CASCADE,
        related_name='deal_registrations',
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='submitted_deal_registrations',
    )
    product = models.ForeignKey(
        'products.Product',
        on_delete=models.PROTECT,
        related_name='deal_registrations',
    )
    customer_name = models.CharField(max_length=150)
    customer_company = models.CharField(max_length=150, blank=True, default='')
    customer_email = models.EmailField(blank=True, default='')
    customer_phone = models.CharField(max_length=25, blank=True, default='')
    territory = models.CharField(max_length=150, blank=True, default='')
    expected_value = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    expected_close_date = models.DateField(null=True, blank=True)
    evidence = models.TextField(blank=True, default='')
    status = models.CharField(
        max_length=25,
        choices=Status.choices,
        default=Status.SUBMITTED,
        db_index=True,
    )
    has_conflict = models.BooleanField(default=False, db_index=True)
    conflict_details = models.JSONField(default=dict, blank=True)
    protection_expires_at = models.DateTimeField(null=True, blank=True)
    lead = models.OneToOneField(
        'leads.Lead',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='deal_registration',
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_deal_registrations',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['partner', 'status']),
            models.Index(fields=['has_conflict', 'status']),
        ]

    def save(self, *args, **kwargs):
        if not self.registration_code:
            with transaction.atomic():
                if not self.pk:
                    self.registration_code = f"DR-TMP-{DealRegistration.objects.count() + 1}"
                    super().save(*args, **kwargs)
                    candidate = f"DR-{self.pk:04d}"
                    idx = self.pk
                    while DealRegistration.objects.filter(registration_code=candidate).exclude(pk=self.pk).exists():
                        idx += 1
                        candidate = f"DR-{idx:04d}"
                    self.registration_code = candidate
                    super().save(update_fields=['registration_code'])
                    return
                candidate = f"DR-{self.pk:04d}"
                idx = self.pk
                while DealRegistration.objects.filter(registration_code=candidate).exclude(pk=self.pk).exists():
                    idx += 1
                    candidate = f"DR-{idx:04d}"
                self.registration_code = candidate
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.registration_code} - {self.customer_name} ({self.partner.code})"


class PartnerCommission(models.Model):
    """
    Partner commission earned from a partner-attributed Won Lead.
    """
    class Status(models.TextChoices):
        ESTIMATED = 'ESTIMATED', 'Estimated'
        APPROVED = 'APPROVED', 'Approved'
        PAID = 'PAID', 'Paid'
        CANCELLED = 'CANCELLED', 'Cancelled'

    partner = models.ForeignKey(
        Partner,
        on_delete=models.CASCADE,
        related_name='commissions',
    )
    lead = models.ForeignKey(
        'leads.Lead',
        on_delete=models.CASCADE,
        related_name='partner_commissions',
    )
    product = models.ForeignKey(
        'products.Product',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='partner_commissions',
    )
    deal_value = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    commission_pct = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))],
    )
    commission_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ESTIMATED,
        db_index=True,
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_commissions',
    )
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['partner', 'status']),
        ]

    def save(self, *args, **kwargs):
        if self.commission_amount is None or (
            not self.pk and self.commission_amount == Decimal('0.00')
            and self.deal_value and self.commission_pct
        ):
            self.commission_amount = (
                Decimal(self.deal_value) * Decimal(self.commission_pct) / Decimal('100.00')
            ).quantize(Decimal('0.01'))
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.partner.code} - Lead #{self.lead_id} ({self.status}: {self.commission_amount})"


class PartnerCertification(models.Model):
    """
    Product / enablement certification tracking for Partner organisations and users.
    """
    class Status(models.TextChoices):
        NOT_STARTED = 'NOT_STARTED', 'Not Started'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        CERTIFIED = 'CERTIFIED', 'Certified'
        EXPIRED = 'EXPIRED', 'Expired'

    partner = models.ForeignKey(
        Partner,
        on_delete=models.CASCADE,
        related_name='certifications',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='partner_certifications',
    )
    product = models.ForeignKey(
        'products.Product',
        on_delete=models.CASCADE,
        related_name='partner_certifications',
    )
    title = models.CharField(max_length=200)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NOT_STARTED,
        db_index=True,
    )
    certified_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.partner.code} - {self.title} ({self.status})"

