# Generated migration for adding passage meaning translation fields

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('assignment', '0096_meaning_kannada_marathi_meaning'),
    ]

    operations = [
        migrations.AddField(
            model_name='readingcontentmeaningmapping',
            name='passage_meaning_kannada',
            field=models.TextField(blank=True, help_text='Kannada translation of passage meaning.', null=True, verbose_name='Passage Meaning (Kannada)'),
        ),
        migrations.AddField(
            model_name='readingcontentmeaningmapping',
            name='passage_meaning_marathi',
            field=models.TextField(blank=True, help_text='Marathi translation of passage meaning.', null=True, verbose_name='Passage Meaning (Marathi)'),
        ),
    ]
