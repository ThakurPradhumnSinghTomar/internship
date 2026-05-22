from django.urls import path

from praccel.classroom.api.v2 import views, hub_game_session_views

# NOTE: Textbook apis

urlpatterns = [
    # Get list of textbook options (for dropdown/selection page)
    path("options/", views.get_textbook_options, name="textbook_options"),
    # Get textbook(s) with chapters
    # Without query param: returns all textbooks for all sections
    # With ?textbook_id=<id>: returns specific textbook
    path("chapters/", views.get_textbook_with_chapters, name="textbook_chapters"),
    path("contents/", views.get_textbook_contents_per_page, name="textbook_contents"),

    path("parts-of-speech/", views.get_parts_of_speech_detail, name="parts_of_speech_detail"),
    
    # Q&A System APIs
    path("questions/search/", views.search_questions, name="search_questions"),
    path("questions/", views.get_chapter_questions, name="chapter_questions"),
    path("questions/<int:question_id>/", views.get_question_detail, name="question_detail"),

    # ========================================================================
    # GAME ASSETS API
    # Endpoint for fetching vehicle assets and variants for Speed Math game
    # ========================================================================
    path("game/assets/", views.get_game_assets, name="game_assets"),

    # ========================================================================
    # CLASSROOM HUB: Game Session APIs
    # Independent from Classroom Basics GameSession
    # ========================================================================
    path("hub/game-session/create/", hub_game_session_views.create_hub_game_session, name="create_hub_game_session"),
    path("hub/game-session/<int:session_id>/update/", hub_game_session_views.update_hub_game_session, name="update_hub_game_session"),
    path("hub/game-session/<int:session_id>/", hub_game_session_views.get_hub_game_session_detail, name="hub_game_session_detail"),
    path("hub/game-session/history/", hub_game_session_views.hub_game_session_history, name="hub_game_session_history"),
]