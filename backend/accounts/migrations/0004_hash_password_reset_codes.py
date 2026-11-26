from django.db import migrations, models


def clear_legacy_codes(apps, schema_editor):
    user_model = apps.get_model('accounts', 'User')
    user_model.objects.using(schema_editor.connection.alias).update(
        reset_otp=None, reset_otp_expires_at=None,
    )


class Migration(migrations.Migration):
    dependencies = [('accounts', '0003_user_reset_otp_user_reset_otp_expires_at')]

    operations = [
        migrations.RunPython(clear_legacy_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='user', name='reset_otp',
            field=models.CharField(blank=True, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name='user', name='reset_otp_attempts',
            field=models.PositiveSmallIntegerField(default=0),
        ),
    ]
