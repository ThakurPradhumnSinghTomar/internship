# Generated migration

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('school', '0028_question_is_active'),
    ]

    operations = [
        migrations.AddField(
            model_name='gridrow',
            name='heading',
            field=models.BooleanField(
                default=False,
                verbose_name='Heading',
                help_text='Whether this row is a heading row'
            ),
        ),
    ]
