from django.urls import path

from praccel.trial.views import (
    meaning_script,
    passage_transcription_script,
    passage_word_mapping_script,
    user_subscription_script,
    passage_explanation_script,
    wordcontent_page,
    check_highlight_mismatch_script,
    textbook_user_script,
)

from . import scripts_views as views

urlpatterns = [
    # path('get-students', views.get_students, name='get-students'),
    path("get-trail-story", views.get_trail_story, name="get-trail-story"),
    path(
        "word-content/bulk-upload/",
        views.WordContentBulkUploadView.as_view(),
        name="word-content-bulk-upload",
    ),
    path(
        "reading-content-textbook/bulk-upload/",
        views.TextbookBulkUploadView.as_view(),
        name="reading-content-textbook-bulk-upload",
    ),
    path(
        "reading-content-story/bulk-upload/",
        views.PassageContentUploadView.as_view(),
        name="reading-content-story-bulk-upload",
    ),
    path(
        "bulk-delete-reading-content/",
        views.BulkDeleteReadingContentView.as_view(),
        name="bulk-delete-reading-content",
    ),
    path(
        "bulk-image-upload/",
        views.ImageContentUploadView.as_view(),
        name="bulk-image-upload",
    ),
    path(
        "bulk-image-delete/",
        views.BulkDeleteReadingContentImagesView.as_view(),
        name="bulk-image-delete",
    ),
    path("bulk-user-add/", views.UserBulkUploadView.as_view(), name="bulk-user-add"),
    # path('lufs-report/', views.AudioAnalysisView.as_view(), name='lufs-report'),
    # NEW SCRIPTS **
    path(
        "import-meanings-csv/",
        meaning_script.CsvImportView.as_view(),
        name="import-meanings-csv",
    ),
    path(
        "create-user-subscription/",
        user_subscription_script.CreateUserSubscriptionView.as_view(),
    ),
    path(
        "reading-content-word-mapping/",
        passage_word_mapping_script.ReadingContentWordMappingView.as_view(),
        name="reading-content-word-mapping",
    ),
    path("generate-timed-transcript/", passage_transcription_script.GenerateTimedTranscriptFromExcelView.as_view(),
         name="generate_timed_transcript"),

    path("bulk-explanation-update/", passage_explanation_script.UpdatePassageExplanationView.as_view()),

    path("word-audios/", wordcontent_page.WordContentAudioListView.as_view()),
    path("compute-loudness/", wordcontent_page.ComputeLoudnessView.as_view(), name="compute-loudness"),
    path("normalize-compute-loudness/", wordcontent_page.NormalizeAndComputeLoudnessView.as_view(), name="compute-loudness"),
    path("highlight-mismatch/", check_highlight_mismatch_script.ReadingContentWordMismatchAPIView.as_view(),
         name="reading-content-word-mismatch"),
    path("create-textbookhelp-user/", textbook_user_script.UserTextbookHelpBulkUploadView.as_view()),
]
