from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('leads', '0015_alter_leadhandover_new_assignee')]

    operations = [
        migrations.CreateModel(
            name='WebsiteInquiry',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.TextField(blank=True)),
                ('email', models.TextField(blank=True)),
                ('phone', models.TextField(blank=True)),
                ('company_name', models.TextField(blank=True)),
                ('subject', models.TextField(blank=True)),
                ('message', models.TextField(blank=True)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
        ),
    ]
