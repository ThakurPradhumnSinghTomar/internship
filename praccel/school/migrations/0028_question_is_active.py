# Generated migration

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('school', '0027_add_grid_type_and_explanation_to_question'),
    ]

    operations = [
        migrations.AddField(
            model_name='question',
            name='is_active',
            field=models.BooleanField(
                default=True,
                verbose_name='Is Active',
                help_text='Whether this question is active and visible'
            ),
        ),
        migrations.AlterField(
            model_name='question',
            name='question_type',
            field=models.CharField(
                choices=[
                    ('qa', 'Question & Answer'),
                    ('fill', 'Fill in the Blank'),
                    ('mcq', 'Multiple Choice'),
                    ('tf', 'True / False'),
                    ('match', 'Matching'),
                    ('image_exp', 'Image Explanation'),
                    ('grid', 'Grid Type'),
                    ('instructions', 'Instructions'),
                ],
                db_index=True,
                max_length=15,
                verbose_name='Question Type'
            ),
        ),
    ]


