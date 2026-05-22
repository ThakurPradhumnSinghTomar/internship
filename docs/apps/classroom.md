# Classroom App

Handles Classroom Reading Advance and Basic models and api , Textbook Help apis   

## Q&A System Organization

**Note:** The Q&A models (ChapterHeading, ChapterSubheading, Question) are defined in this app but administratively managed under the Schools section in the Django admin for better organization. They use `app_label='school'` while preserving their original database tables.

::: classroom.models


