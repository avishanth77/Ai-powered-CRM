import hashlib
import secrets
from decimal import Decimal
from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.utils import timezone
from django.utils.crypto import constant_time_compare


class Product(models.Model):
    """
    Catalog of products and services offered in the CRM.
    Supports pricing, categories, SKU identification, and billing cycles.
    """
    class BillingCycle(models.TextChoices):
        ONE_TIME = 'ONE_TIME', 'One-time'
        MONTHLY = 'MONTHLY', 'Monthly Recurring'
        ANNUAL = 'ANNUAL', 'Annual Recurring'

    class ChatbotUnmatchedBehavior(models.TextChoices):
        CREATE_LEAD = 'CREATE_LEAD', 'Auto-create Lead (+ Contact)'
        CREATE_CONTACT = 'CREATE_CONTACT', 'Create Contact first'

    class ChatbotClosedLeadBehavior(models.TextChoices):
        NEW_LEAD = 'NEW_LEAD', 'Open a new Lead'
        ATTACH_EXISTING = 'ATTACH_EXISTING', 'Attach to existing closed Lead'

    name = models.CharField(max_length=200, db_index=True)
    code = models.CharField(
        max_length=50,
        unique=True,
        db_index=True,
        help_text="Product Code, SKU, or unique short identifier"
    )
    description = models.TextField(blank=True, default='')
    category = models.CharField(
        max_length=100,
        blank=True,
        default='Software',
        db_index=True
    )
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Standard unit / base price"
    )
    currency = models.CharField(max_length=10, default='INR')
    billing_cycle = models.CharField(
        max_length=20,
        choices=BillingCycle.choices,
        default=BillingCycle.ONE_TIME
    )
    is_active = models.BooleanField(
        default=True,
        db_index=True,
        help_text="Active products can be attached to deals"
    )
    chatbot_enabled = models.BooleanField(
        default=False,
        db_index=True,
        help_text="Enable website AI chatbot webhook integration for this product"
    )
    chatbot_secret_hash = models.CharField(
        max_length=128,
        blank=True,
        default='',
        db_index=True,
        help_text="SHA-256 hex digest of the per-product webhook secret key"
    )
    chatbot_secret_preview = models.CharField(
        max_length=32,
        blank=True,
        default='',
        help_text="Masked preview of the current webhook secret key"
    )
    chatbot_secret_rotated_at = models.DateTimeField(null=True, blank=True)
    chatbot_unmatched_behavior = models.CharField(
        max_length=20,
        choices=ChatbotUnmatchedBehavior.choices,
        default=ChatbotUnmatchedBehavior.CREATE_LEAD,
        help_text="How incoming chats without a matching Lead are handled"
    )
    chatbot_closed_lead_behavior = models.CharField(
        max_length=20,
        choices=ChatbotClosedLeadBehavior.choices,
        default=ChatbotClosedLeadBehavior.NEW_LEAD,
        help_text="Whether chats for Won/Lost leads open a new Lead or attach to the closed Lead"
    )
    chatbot_source_name = models.CharField(
        max_length=100,
        blank=True,
        default='',
        help_text="Optional LeadSource label (e.g. 'entaura.ai')"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_products'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['is_active', 'category']),
        ]

    def __str__(self):
        return f"{self.name} ({self.code})"

    @staticmethod
    def hash_chatbot_secret(raw_secret: str) -> str:
        return hashlib.sha256(raw_secret.encode('utf-8')).hexdigest()

    def generate_chatbot_secret(self, save: bool = True) -> str:
        raw_secret = f"ent_whsec_{secrets.token_urlsafe(32)}"
        self.chatbot_secret_hash = self.hash_chatbot_secret(raw_secret)
        self.chatbot_secret_preview = f"{raw_secret[:14]}...{raw_secret[-4:]}"
        self.chatbot_secret_rotated_at = timezone.now()
        if save and self.pk:
            self.save(update_fields=[
                'chatbot_secret_hash',
                'chatbot_secret_preview',
                'chatbot_secret_rotated_at',
                'updated_at',
            ])
        return raw_secret

    @classmethod
    def find_by_chatbot_secret(cls, raw_secret: str):
        token = (raw_secret or '').strip()
        if not token:
            return None
        digest = cls.hash_chatbot_secret(token)
        product = cls.objects.filter(chatbot_secret_hash=digest).first()
        if product and constant_time_compare(product.chatbot_secret_hash, digest):
            return product
        return None


class LeadProduct(models.Model):
    """
    Line item connecting a Lead to a Product.
    Enables multi-product opportunities with quantity, custom pricing, and discounts.
    """
    lead = models.ForeignKey(
        'leads.Lead',
        on_delete=models.CASCADE,
        related_name='lead_products'
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='product_leads'
    )
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)]
    )
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal('0.00'))],
        help_text="Custom negotiated price per unit"
    )
    discount_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        default=Decimal('0.00'),
        validators=[MinValueValidator(Decimal('0.00')), MaxValueValidator(Decimal('100.00'))]
    )
    total_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )
    notes = models.CharField(max_length=255, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('lead', 'product')
        ordering = ['created_at']

    def calculate_total(self):
        unit = Decimal(self.unit_price if self.unit_price is not None else (self.product.unit_price or 0))
        qty = Decimal(self.quantity or 1)
        gross = unit * qty
        disc = gross * (Decimal(self.discount_percent or 0) / Decimal('100.00'))
        return (gross - disc).quantize(Decimal('0.01'))

    def save(self, *args, **kwargs):
        if self.unit_price is None and self.product_id:
            self.unit_price = self.product.unit_price
        self.total_price = self.calculate_total()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.lead.name} - {self.product.name} (x{self.quantity})"


class CustomerProduct(models.Model):
    """
    Line item connecting a converted Customer to their purchased Products.
    """
    class Status(models.TextChoices):
        ACTIVE = 'ACTIVE', 'Active'
        TRIAL = 'TRIAL', 'Trial'
        CANCELLED = 'CANCELLED', 'Cancelled'
        EXPIRED = 'EXPIRED', 'Expired'

    customer = models.ForeignKey(
        'customers.Customer',
        on_delete=models.CASCADE,
        related_name='customer_products'
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,
        related_name='customer_purchases'
    )
    quantity = models.PositiveIntegerField(default=1)
    unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )
    total_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal('0.00')
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE
    )
    purchased_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-purchased_at']

    def __str__(self):
        return f"{self.customer.name} - {self.product.name}"

