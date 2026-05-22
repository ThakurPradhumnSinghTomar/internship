# Remove grid_type field from Question model
# Grid type functionality moved to ChapterSubheading level

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ('school', '0030_rename_sch_gr_q_ord_idx_gridrow_question_order_idx'),
    ]

    operations = [
        migrations.RemoveField(
            model_name='question',
            name='grid_type',
        ),
    ]
