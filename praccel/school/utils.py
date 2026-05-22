def content_directory_path_textbook(instance, filename):
    upload_to = "reading_content/expert_audio/textbooks/"
    upload_to += f"grade_{int(instance.textbook_chapter.textbook.standard.name):02d}/{instance.textbook_chapter.title}/{filename}"
    return upload_to
