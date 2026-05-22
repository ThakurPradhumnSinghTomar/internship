# Generated migration for replacing meaning translation fields with generic meaning translations

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('assignment', '0101_readingcontent_content_translation_hindi_and_more'),
    ]

    operations = [
        # Remove old fields
        migrations.RemoveField(
            model_name='meaning',
            name='kannada_meaning',
        ),
        migrations.RemoveField(
            model_name='meaning',
            name='marathi_meaning',
        ),
        # Add new generic meaning translation fields
        migrations.AddField(
            model_name='meaning',
            name='generic_meaning_kannada',
            field=models.TextField(
                blank=True,
                help_text='Kannada translation of the word generic meaning.',
                null=True,
                verbose_name='Generic Meaning (Kannada)'
            ),
        ),
        migrations.AddField(
            model_name='meaning',
            name='generic_meaning_kannada_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Generic Meaning (Kannada)'
            ),
        ),
        migrations.AddField(
            model_name='meaning',
            name='generic_meaning_marathi',
            field=models.TextField(
                blank=True,
                help_text='Marathi translation of the word generic meaning.',
                null=True,
                verbose_name='Generic Meaning (Marathi)'
            ),
        ),
        migrations.AddField(
            model_name='meaning',
            name='generic_meaning_marathi_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Generic Meaning (Marathi)'
            ),
        ),
        migrations.AddField(
            model_name='meaning',
            name='generic_meaning_urdu',
            field=models.TextField(
                blank=True,
                help_text='Urdu translation of the word generic meaning.',
                null=True,
                verbose_name='Generic Meaning (Urdu)'
            ),
        ),
        migrations.AddField(
            model_name='meaning',
            name='generic_meaning_urdu_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Generic Meaning (Urdu)'
            ),
        ),
        migrations.AddField(
            model_name='meaning',
            name='generic_meaning_hindi',
            field=models.TextField(
                blank=True,
                help_text='Hindi translation of the word generic meaning.',
                null=True,
                verbose_name='Generic Meaning (Hindi)'
            ),
        ),
        migrations.AddField(
            model_name='meaning',
            name='generic_meaning_hindi_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Generic Meaning (Hindi)'
            ),
        ),
    ]
