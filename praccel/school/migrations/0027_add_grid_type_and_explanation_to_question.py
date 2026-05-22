# Generated migration

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('school', '0026_fix_qna_sequences'),
    ]

    operations = [
        migrations.AddField(
            model_name='question',
            name='grid_type',
            field=models.BooleanField(
                default=False,
                verbose_name='Grid Type',
                help_text='Whether to use grid layout for this question'
            ),
        ),
        migrations.AddField(
            model_name='question',
            name='explanation',
            field=models.TextField(
                blank=True,
                null=True,
                verbose_name='Explanation',
                help_text='Detailed explanation for the answer'
            ),
        ),
    ]
