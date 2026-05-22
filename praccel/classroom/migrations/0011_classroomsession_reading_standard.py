# Generated migration for reading_standard field in ClassroomSession

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('classroom', '0010_classroomvideo'),
        ('school', '0001_initial'),  # Adjust based on your actual school app migrations
    ]

    operations = [
        migrations.AddField(
            model_name='classroomsession',
            name='reading_standard',
            field=models.ForeignKey(
                blank=True,
                help_text='Standard of content to read (can be different from class standard)',
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name='sessions_reading_standard',
                to='school.standard',
                verbose_name='Reading Standard'
            ),
        ),
    ]
