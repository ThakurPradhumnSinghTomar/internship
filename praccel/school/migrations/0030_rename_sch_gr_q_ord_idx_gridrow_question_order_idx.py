# Generated migration - renames index on gridrow table

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('school', '0029_gridrow_heading'),
    ]

    operations = [
        migrations.RenameIndex(
            model_name='gridrow',
            new_name='gr_q_order_idx',
            old_name='sch_gr_q_ord_idx',
        ),
    ]
