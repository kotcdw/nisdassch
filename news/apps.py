from django.apps import AppConfig


class NewsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'news'
    verbose_name = 'News & Announcements'

    def ready(self):
        # Import the alerts module so its post_save signal is registered.
        try:
            import api.views.alerts  # noqa: F401
        except Exception:
            pass
