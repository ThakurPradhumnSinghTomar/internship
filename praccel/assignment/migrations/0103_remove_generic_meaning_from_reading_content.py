# Generated migration for removing generic meaning translation fields from ReadingContent

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('assignment', '0102_meaning_generic_meaning_translations'),
    ]

    operations = [
        # Remove Generic Meaning Translation fields from ReadingContent as they are now in Meaning model
        migrations.RemoveField(
            model_name='readingcontent',
            name='generic_meaning_kannada',
        ),
        migrations.RemoveField(
            model_name='readingcontent',
            name='generic_meaning_kannada_linebreaks',
        ),
        migrations.RemoveField(
            model_name='readingcontent',
            name='generic_meaning_marathi',
        ),
        migrations.RemoveField(
            model_name='readingcontent',
            name='generic_meaning_marathi_linebreaks',
        ),
        migrations.RemoveField(
            model_name='readingcontent',
            name='generic_meaning_urdu',
        ),
        migrations.RemoveField(
            model_name='readingcontent',
            name='generic_meaning_urdu_linebreaks',
        ),
        migrations.RemoveField(
            model_name='readingcontent',
            name='generic_meaning_hindi',
        ),
        migrations.RemoveField(
            model_name='readingcontent',
            name='generic_meaning_hindi_linebreaks',
        ),
    ]
