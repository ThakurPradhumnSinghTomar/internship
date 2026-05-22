# Add session_start_date and session_end_date fields to GameSession

from django.db import migrations, models
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ('classroom', '0024_alter_classroomsession_type_add_drawing_game_models'),
    ]

    operations = [
        migrations.AddField(
            model_name='gamesession',
            name='session_start_date',
            field=models.DateTimeField(
                default=django.utils.timezone.now,
                help_text='Date and time when the game session started',
                verbose_name='Session Start Date'
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='gamesession',
            name='session_end_date',
            field=models.DateTimeField(
                default=django.utils.timezone.now,
                help_text='Date and time when the game session ended',
                verbose_name='Session End Date'
            ),
            preserve_default=False,
        ),
    ]
