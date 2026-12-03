from django.db import migrations, models


def clear_pending_codes(apps, schema_editor):
    profile = apps.get_model('telegram_bot', 'TelegramProfile')
    profile.objects.using(schema_editor.connection.alias).update(
        verification_code=None, code_expires_at=None,
    )


class Migration(migrations.Migration):
    dependencies = [('telegram_bot', '0001_initial')]

    operations = [
        migrations.RunPython(clear_pending_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='telegramprofile', name='verification_code',
            field=models.CharField(blank=True, db_index=True, max_length=32, null=True),
        ),
    ]
