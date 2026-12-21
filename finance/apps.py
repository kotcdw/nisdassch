from django.apps import AppConfig


class FinanceConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'finance'
    verbose_name = 'Accounts: income, expenses & canteen'

    def ready(self):
        from finance import signals  # noqa: F401
