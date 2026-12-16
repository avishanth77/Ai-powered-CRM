from decimal import Decimal
from django.db import migrations


WEBSITE_SOURCES = [
    'entaura.ai: Contact form',
    'entaura.ai: Book a demo',
    'entaura.ai: Calendar booking',
    'entaura.ai: Chat',
    'entaura.ai: Live demo (Try)',
    'entaura.ai: Website popup',
    'entaura.ai: Updates signup',
]

WEBSITE_PRODUCTS = [
    ('ask', 'entaura.ai Ask'),
    ('insight', 'entaura.ai Insight'),
    ('watch', 'entaura.ai Watch'),
    ('actions', 'entaura.ai Actions'),
]


def seed_website_data(apps, schema_editor):
    LeadSource = apps.get_model('leads', 'LeadSource')
    Product = apps.get_model('products', 'Product')
    WebsiteInquiry = apps.get_model('leads', 'WebsiteInquiry')

    for source_name in WEBSITE_SOURCES:
        LeadSource.objects.get_or_create(
            name=source_name,
            defaults={'is_active': True},
        )

    for code, name in WEBSITE_PRODUCTS:
        if not Product.objects.filter(code__iexact=code).exists():
            Product.objects.create(
                code=code,
                name=name,
                unit_price=Decimal('0.00'),
                is_active=True,
            )

    WebsiteInquiry.objects.filter(kind='').update(kind='web_to_lead_repeat')


def noop_reverse(apps, schema_editor):
    # Preserve seeded sources/products on rollback to avoid deleting user-linked data.
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('leads', '0021_websitesyncstate_lead_website_deleted_flag_and_more'),
        ('products', '0002_product_chatbot_closed_lead_behavior_and_more'),
    ]

    operations = [
        migrations.RunPython(seed_website_data, noop_reverse),
    ]
