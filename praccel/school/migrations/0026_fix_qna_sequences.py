# Generated migration to fix auto-increment sequences for QNA tables
# This ensures sequences are set correctly after data migration

from django.db import migrations


def fix_sequences(apps, schema_editor):
    """
    Reset auto-increment sequences for all school_* QNA tables.
    This prevents duplicate key errors when creating new records.
    
    The issue occurs because we copied data from classroom_* to school_* tables.
    Django creates sequences starting at 1, but copied data may use existing IDs.
    This function advances each sequence to MAX(id) + 1.
    """
    from django.db import connection
    
    school_tables = [
        'school_chapterheading',
        'school_chaptersubheading',
        'school_question',
        'school_option',
        'school_matchleft',
        'school_matchright',
        'school_matchanswer',
        'school_questionanswerimage',
        'school_questionimage',
        'school_gridrow',
        'school_gridcell'
    ]
    
    with connection.cursor() as cursor:
        for table in school_tables:
            # Get the max ID from the table
            cursor.execute(f"SELECT COALESCE(MAX(id), 0) FROM {table}")
            max_id = cursor.fetchone()[0]
            next_id = max_id + 1
            
            # Reset the sequence
            sequence_name = f"{table}_id_seq"
            cursor.execute(f"ALTER SEQUENCE {sequence_name} RESTART WITH {next_id}")


def reverse_sequences(apps, schema_editor):
    """
    This migration is safe to reverse - sequences will be recreated on next makemigrations
    if needed. This is a no-op reverse to be safe.
    """
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('school', '0025_gridrow_chapterheading_chaptersubheading_gridcell_and_more'),
    ]

    operations = [
        migrations.RunPython(fix_sequences, reverse_sequences),
    ]
