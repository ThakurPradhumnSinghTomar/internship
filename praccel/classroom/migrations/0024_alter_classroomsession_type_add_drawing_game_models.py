# Generated migration for Drawing Activity and Speed Math Game submissions
# Adds new models: DrawingActivity, GameSession, GamePlayerResult
# Updates ClassroomSession.type field to include new content types

from django.core import validators
from django.db import migrations, models
import django.db.models.deletion
import django.utils.timezone


class Migration(migrations.Migration):

    dependencies = [
        ('classroom', '0023_remove_qna_models_classroom'),
        ('users', '0066_preloadedprofileimage_user_profile_image'),
    ]

    operations = [
        # Update ClassroomSession.type field with new choices
        migrations.AlterField(
            model_name='classroomsession',
            name='type',
            field=models.CharField(
                choices=[
                    ('passage', 'Story'),
                    ('textbook', 'Textbook'),
                    ('drawing', 'Drawing Activity'),
                    ('game', 'Speed Math Game'),
                ],
                default='passage',
                max_length=10,
                verbose_name='Content Type'
            ),
        ),
        
        # Create DrawingActivity model
        migrations.CreateModel(
            name='DrawingActivity',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('level', models.PositiveSmallIntegerField(help_text='Difficulty level of the drawing', verbose_name='Level')),
                ('shape_name', models.CharField(help_text='Name of the shape drawn (e.g., Circle, Triangle, Semi-Circle)', max_length=100, verbose_name='Shape Name')),
                ('accuracy_score', models.FloatField(help_text='Accuracy percentage (0-100) - how well the shape matches reference', validators=[validators.MinValueValidator(0), validators.MaxValueValidator(100)], verbose_name='Accuracy Score')),
                ('time_spent_seconds', models.PositiveIntegerField(help_text='Total time spent on this drawing in seconds', verbose_name='Time Spent (seconds)')),
                ('completed_at', models.DateTimeField(auto_now_add=True, verbose_name='Completed At')),
                ('session', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='drawing_activities', to='classroom.classroomsession', verbose_name='Session')),
                ('teacher', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='drawing_activities', to='users.teacher', verbose_name='Teacher')),
            ],
            options={
                'verbose_name': 'Drawing Activity',
                'verbose_name_plural': 'Drawing Activities',
                'ordering': ['-completed_at'],
            },
        ),
        
        # Create GameSession model
        migrations.CreateModel(
            name='GameSession',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('operation_mode', models.CharField(choices=[('+', 'Addition'), ('-', 'Subtraction'), ('x', 'Multiplication'), ('÷', 'Division'), ('mixed', 'Mixed Operations')], help_text='Type of math operations in the game', max_length=10, verbose_name='Operation Mode')),
                ('level', models.PositiveSmallIntegerField(help_text='Difficulty level of the game', verbose_name='Level')),
                ('number_of_players', models.PositiveSmallIntegerField(validators=[validators.MinValueValidator(1)], verbose_name='Number of Players')),
                ('total_game_time_seconds', models.PositiveIntegerField(help_text='Duration from game start to finish (when all players completed)', verbose_name='Total Game Time (seconds)')),
                ('completed_at', models.DateTimeField(auto_now_add=True, verbose_name='Completed At')),
                ('session', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='game_sessions', to='classroom.classroomsession', verbose_name='Session')),
                ('teacher', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='game_sessions', to='users.teacher', verbose_name='Teacher')),
            ],
            options={
                'verbose_name': 'Game Session',
                'verbose_name_plural': 'Game Sessions',
                'ordering': ['-completed_at'],
            },
        ),
        
        # Create GamePlayerResult model
        migrations.CreateModel(
            name='GamePlayerResult',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('player_name', models.CharField(max_length=150, verbose_name='Player Name')),
                ('rank', models.PositiveSmallIntegerField(help_text='Final rank/position of the player (1st, 2nd, etc.)', verbose_name='Rank')),
                ('correct_answers', models.PositiveSmallIntegerField(default=0, verbose_name='Correct Answers')),
                ('wrong_answers', models.PositiveSmallIntegerField(default=0, verbose_name='Wrong Answers')),
                ('finish_time_seconds', models.PositiveIntegerField(help_text='Time taken by this player to complete/finish the game', verbose_name='Finish Time (seconds)')),
                ('game_session', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='player_results', to='classroom.gamesession', verbose_name='Game Session')),
            ],
            options={
                'verbose_name': 'Game Player Result',
                'verbose_name_plural': 'Game Player Results',
                'ordering': ['rank'],
                'unique_together': {('game_session', 'player_name')},
            },
        ),
        
        # Add index for DrawingActivity
        migrations.AddIndex(
            model_name='drawingactivity',
            index=models.Index(fields=['session', 'teacher'], name='classroom_d_session_teacher_idx'),
        ),
        migrations.AddIndex(
            model_name='drawingactivity',
            index=models.Index(fields=['teacher', '-completed_at'], name='classroom_d_teacher_completed_idx'),
        ),
        
        # Add indexes for GameSession
        migrations.AddIndex(
            model_name='gamesession',
            index=models.Index(fields=['session', 'teacher'], name='classroom_g_session_teacher_idx'),
        ),
        migrations.AddIndex(
            model_name='gamesession',
            index=models.Index(fields=['teacher', '-completed_at'], name='classroom_g_teacher_completed_idx'),
        ),
        
        # Add index for GamePlayerResult
        migrations.AddIndex(
            model_name='gameplayerresult',
            index=models.Index(fields=['game_session', 'rank'], name='classroom_gpr_session_rank_idx'),
        ),
    ]
