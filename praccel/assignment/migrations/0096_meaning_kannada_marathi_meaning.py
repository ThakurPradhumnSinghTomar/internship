# Generated migration for adding meaning translation fields

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('assignment', '0095_readingcontent_translation_meanings'),
    ]

    operations = [
        migrations.AddField(
            model_name='meaning',
            name='kannada_meaning',
            field=models.TextField(blank=True, help_text='Kannada translation of the word meaning.', null=True, verbose_name='Kannada Meaning'),
        ),
        migrations.AddField(
            model_name='meaning',
            name='marathi_meaning',
            field=models.TextField(blank=True, help_text='Marathi translation of the word meaning.', null=True, verbose_name='Marathi Meaning'),
        ),
    ]
