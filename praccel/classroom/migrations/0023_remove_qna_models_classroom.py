# Generated migration to delete QNA models from classroom app
# These models (ChapterHeading, ChapterSubheading, Question, etc.) were created 
# in migrations 0012-0022 but have been moved to the school app.
# This migration properly deletes them using Django's DeleteModel operations.
# Deletion order respects foreign key dependencies.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('classroom', '0022_remove_chaptersubheading_heading_and_more'),
    ]

    operations = [
        # Delete models in reverse dependency order (children first)
        # Level 1: Models that only depend on Question
        migrations.DeleteModel(
            name='QuestionImage',
        ),
        migrations.DeleteModel(
            name='QuestionAnswerImage',
        ),
        
        # Level 2: MatchAnswer depends on MatchLeft and MatchRight
        migrations.DeleteModel(
            name='MatchAnswer',
        ),
        migrations.DeleteModel(
            name='MatchRight',
        ),
        migrations.DeleteModel(
            name='MatchLeft',
        ),
        migrations.DeleteModel(
            name='Option',
        ),
        
        # Level 3: GridCell depends on GridRow, so delete GridCell first
        migrations.DeleteModel(
            name='GridCell',
        ),
        migrations.DeleteModel(
            name='GridRow',
        ),
        
        # Level 4: Question depends on ChapterSubheading and ChapterHeading
        migrations.DeleteModel(
            name='Question',
        ),
        
        # Level 5: ChapterSubheading depends on ChapterHeading
        migrations.DeleteModel(
            name='ChapterSubheading',
        ),
        
        # Level 6: ChapterHeading has no dependencies within these models
        migrations.DeleteModel(
            name='ChapterHeading',
        ),
    ]
