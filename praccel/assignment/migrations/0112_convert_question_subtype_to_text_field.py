# Generated migration - Convert question_subtype from choice field to text field

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('assignment', '0111_quizquestion_question_subtype'),
    ]

    operations = [
        migrations.AlterField(
            model_name='quizquestion',
            name='question_subtype',
            field=models.CharField(
                blank=True,
                help_text="Enter a custom subtype (e.g., 'Grammar - Past Tense', 'Vocabulary - Synonyms')",
                max_length=250,
                null=True,
                verbose_name='Question Subtype'
            ),
        ),
    ]
