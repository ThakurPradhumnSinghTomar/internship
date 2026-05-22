# Generated migration for adding translation meaning fields

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('assignment', '0094_readingcontent_kannada_translation_and_more'),
    ]

    operations = [
        migrations.AddField(
            model_name='readingcontent',
            name='kannada_translation_meaning',
            field=models.TextField(blank=True, help_text='Write the meaning of Kannada translation.', null=True, verbose_name='Kannada Translation Meaning'),
        ),
        migrations.AddField(
            model_name='readingcontent',
            name='marathi_translation_meaning',
            field=models.TextField(blank=True, help_text='Write the meaning of Marathi translation.', null=True, verbose_name='Marathi Translation Meaning'),
        ),
    ]
