# Generated migration - Complete ReadingContent field reorganization

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('assignment', '0097_readingcontentmeaningmapping_passage_meanings'),
    ]

    operations = [
        # =======================================================================
        # PHASE 1: RENAME existing database columns (preserve data)
        # =======================================================================
        
        # Rename content translation fields
        migrations.RenameField(
            model_name='readingcontent',
            old_name='kannada_translation',
            new_name='content_translation_kannada',
        ),
        migrations.RenameField(
            model_name='readingcontent',
            old_name='kannada_translation_line_breaks',
            new_name='content_translation_kannada_linebreaks',
        ),
        migrations.RenameField(
            model_name='readingcontent',
            old_name='marathi_translation',
            new_name='content_translation_marathi',
        ),
        migrations.RenameField(
            model_name='readingcontent',
            old_name='marathi_translation_line_breaks',
            new_name='content_translation_marathi_linebreaks',
        ),
        
        # Rename meaning fields
        migrations.RenameField(
            model_name='readingcontent',
            old_name='kannada_translation_meaning',
            new_name='generic_meaning_kannada',
        ),
        migrations.RenameField(
            model_name='readingcontent',
            old_name='marathi_translation_meaning',
            new_name='generic_meaning_marathi',
        ),
        
        # =======================================================================
        # PHASE 2: ADD new fields
        # =======================================================================
        
        # Add generic meaning linebreak fields
        migrations.AddField(
            model_name='readingcontent',
            name='generic_meaning_kannada_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Generic Meaning in Kannada'
            ),
        ),
        migrations.AddField(
            model_name='readingcontent',
            name='generic_meaning_marathi_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Generic Meaning in Marathi'
            ),
        ),
        
        # Add explanation of content fields
        migrations.AddField(
            model_name='readingcontent',
            name='explanation_of_content_kannada',
            field=models.TextField(
                blank=True,
                help_text='Write the explanation of the content in Kannada.',
                null=True,
                verbose_name='Explanation of Content in Kannada'
            ),
        ),
        migrations.AddField(
            model_name='readingcontent',
            name='explanation_of_content_kannada_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Explanation of Content in Kannada'
            ),
        ),
        migrations.AddField(
            model_name='readingcontent',
            name='explanation_of_content_marathi',
            field=models.TextField(
                blank=True,
                help_text='Write the explanation of the content in Marathi.',
                null=True,
                verbose_name='Explanation of Content in Marathi'
            ),
        ),
        migrations.AddField(
            model_name='readingcontent',
            name='explanation_of_content_marathi_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Explanation of Content in Marathi'
            ),
        ),
        
        # =======================================================================
        # PHASE 3: UPDATE verbose names for all fields
        # =======================================================================
        
        # Update renamed content translation fields
        migrations.AlterField(
            model_name='readingcontent',
            name='content_translation_kannada',
            field=models.TextField(
                blank=True,
                help_text='Write the Kannada translation for the reading content.',
                null=True,
                verbose_name='Content Translation in Kannada'
            ),
        ),
        migrations.AlterField(
            model_name='readingcontent',
            name='content_translation_kannada_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Content Translation in Kannada'
            ),
        ),
        migrations.AlterField(
            model_name='readingcontent',
            name='content_translation_marathi',
            field=models.TextField(
                blank=True,
                help_text='Write the Marathi translation for the reading content.',
                null=True,
                verbose_name='Content Translation in Marathi'
            ),
        ),
        migrations.AlterField(
            model_name='readingcontent',
            name='content_translation_marathi_linebreaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Content Translation in Marathi'
            ),
        ),
        
        # Update renamed generic meaning fields
        migrations.AlterField(
            model_name='readingcontent',
            name='generic_meaning_kannada',
            field=models.TextField(
                blank=True,
                help_text='Write the explanation/meaning of the content in Kannada.',
                null=True,
                verbose_name='Generic Meaning in Kannada'
            ),
        ),
        migrations.AlterField(
            model_name='readingcontent',
            name='generic_meaning_marathi',
            field=models.TextField(
                blank=True,
                help_text='Write the explanation/meaning of the content in Marathi.',
                null=True,
                verbose_name='Generic Meaning in Marathi'
            ),
        ),
        
        # Update existing explanation fields
        migrations.AlterField(
            model_name='readingcontent',
            name='explanation',
            field=models.TextField(
                blank=True,
                help_text='Write a short explanation for the reading content.',
                null=True,
                verbose_name='Explanation of Content in English'
            ),
        ),
        migrations.AlterField(
            model_name='readingcontent',
            name='explanation_line_breaks',
            field=models.CharField(
                blank=True,
                help_text="Comma-separated word counts at which to break lines (e.g., '5,10,12')",
                max_length=255,
                null=True,
                verbose_name='Linebreaks for Explanation of Content in English'
            ),
        ),
        
        # =======================================================================
        # PHASE 4: UPDATE ReadingContentMeaningMapping verbose names
        # =======================================================================
        
        migrations.AlterField(
            model_name='readingcontentmeaningmapping',
            name='passage_meaning',
            field=models.TextField(
                blank=True,
                help_text='Write the passage-specific meaning in English.',
                null=True,
                verbose_name='Passage Specific Meaning in English'
            ),
        ),
        migrations.AlterField(
            model_name='readingcontentmeaningmapping',
            name='passage_meaning_kannada',
            field=models.TextField(
                blank=True,
                help_text='Kannada translation of passage meaning.',
                null=True,
                verbose_name='Passage Specific Meaning in Kannada'
            ),
        ),
        migrations.AlterField(
            model_name='readingcontentmeaningmapping',
            name='passage_meaning_marathi',
            field=models.TextField(
                blank=True,
                help_text='Marathi translation of passage meaning.',
                null=True,
                verbose_name='Passage Specific Meaning in Marathi'
            ),
        ),
    ]