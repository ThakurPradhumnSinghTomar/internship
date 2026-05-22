# praccel/school/migrations/0014_....py (CORRECTED VERSION)

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ('school', '0013_remove_section_textbook_section_textbook'),
    ]

    operations = [
        # Step 1: Create the COMPLETE 'through' model first, with all its fields defined at once.
        migrations.CreateModel(
            name='SectionTextbookPreference',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('preference_number', models.PositiveIntegerField(default=1)),
                ('section', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='school.section')),
                ('textbook', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to='school.textbook')),
            ],
            options={
                'ordering': ['preference_number'],
                'unique_together': {('section', 'textbook')},
            },
        ),

        # Step 2: Remove the old ManyToManyField. This is a safe operation once the new table exists.
        # WARNING: This deletes existing Section-to-Textbook relationships. See my previous
        # note about data migration if you need to preserve data.
        migrations.RemoveField(
            model_name='section',
            name='textbook',
        ),

        # Step 3: Add the ManyToManyField back, now correctly configured to use the new 'through' model.
        migrations.AddField(
            model_name='section',
            name='textbook',
            field=models.ManyToManyField(
                blank=True,
                related_name='textbook_sections',
                through='school.SectionTextbookPreference',
                to='school.textbook',
                verbose_name='Textbooks'
            ),
        ),
    ]