from decimal import Decimal
from django.db import migrations


PRODUCT_NAMES = [
    ('ask', 'entaura.ai Ask', 'Ask'),
    ('insight', 'entaura.ai Insight', 'Insight'),
    ('watch', 'entaura.ai Watch', 'Watch'),
    ('actions', 'entaura.ai Actions', 'Actions'),
]


def sync_entaura_product_names(apps, schema_editor):
    Product = apps.get_model('products', 'Product')
    for code, full_name, short_name in PRODUCT_NAMES:
        existing = Product.objects.filter(code__iexact=code).first()
        if existing:
            if existing.name == short_name:
                existing.name = full_name
                existing.save(update_fields=['name'])
        else:
            Product.objects.create(
                code=code,
                name=full_name,
                unit_price=Decimal('0.00'),
                is_active=True,
            )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('leads', '0023_remove_websitechatsession_leads_websi_lead_id_5fda3b_idx_and_more'),
        ('products', '0003_remove_product_chatbot_closed_lead_behavior_and_more'),
    ]

    operations = [
        migrations.RunPython(sync_entaura_product_names, noop_reverse),
    ]
