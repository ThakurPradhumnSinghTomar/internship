# Generated migration for adding question_subtype, removing answer_image, and adding answer videos

from django.core.validators import FileExtensionValidator
from django.db import migrations, models
import django.db.models.deletion
from django.utils.translation import gettext_lazy as _


class Migration(migrations.Migration):

    dependencies = [
        ('school', '0031_remove_question_grid_type'),
    ]

    operations = [
        # Remove answer_image field from Question model
        migrations.RemoveField(
            model_name='question',
            name='answer_image',
        ),
        
        # Create new QuestionAnswerVideo model
        migrations.CreateModel(
            name='QuestionAnswerVideo',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('video', models.FileField(
                    upload_to='questions/answers/videos/',
                    verbose_name=_('Answer Video'),
                    validators=[FileExtensionValidator(
                        allowed_extensions=['mp4', 'webm', 'ogg', 'mov', 'avi', 'mkv', 'flv', 'wmv', 'm4v'],
                        message=_('Only video files are allowed'),
                    )],
                )),
                ('video_type', models.CharField(
                    choices=[
                        ('mp4', _('MP4')),
                        ('webm', _('WebM')),
                        ('ogg', _('Ogg')),
                        ('mov', _('MOV')),
                        ('avi', _('AVI')),
                        ('mkv', _('MKV')),
                        ('flv', _('FLV')),
                        ('wmv', _('WMV')),
                        ('m4v', _('M4V')),
                    ],
                    help_text=_('Format of the video file'),
                    max_length=10,
                    verbose_name=_('Video Type'),
                )),
                ('order', models.PositiveIntegerField(verbose_name=_('Display Order'))),
                ('title', models.CharField(
                    blank=True,
                    help_text=_('Optional title for the video'),
                    max_length=255,
                    null=True,
                    verbose_name=_('Video Title'),
                )),
                ('description', models.TextField(
                    blank=True,
                    help_text=_('Optional description for the video'),
                    null=True,
                    verbose_name=_('Video Description'),
                )),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('question', models.ForeignKey(
                    db_index=True,
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name='answer_videos',
                    to='school.question',
                    verbose_name=_('Question'),
                )),
            ],
            options={
                'verbose_name': _('Question Answer Video'),
                'verbose_name_plural': _('Question Answer Videos'),
                'db_table': 'school_questionanswervideo',
                'ordering': ['question', 'order'],
            },
        ),
        
        # Add unique constraint for QuestionAnswerVideo
        migrations.AddConstraint(
            model_name='questionanswervideo',
            constraint=models.UniqueConstraint(fields=['question', 'order'], name='sch_uq_qav_per_q'),
        ),
        
        # Add index for QuestionAnswerVideo
        migrations.AddIndex(
            model_name='questionanswervideo',
            index=models.Index(fields=['question', 'order'], name='sch_qav_q_ord_idx'),
        ),
    ]
