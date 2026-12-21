"""OWASP A07 — Identification and Authentication Failures.

Strong password validator that enforces length, character diversity,
and rejects passwords that look like the user's email or name.
"""
import re
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _


class StrongPasswordValidator:
    """At least one lowercase, one uppercase, one digit, one symbol; min 12 chars."""

    MIN_LENGTH = 12

    def validate(self, password, user=None):
        errors = []
        if len(password) < self.MIN_LENGTH:
            errors.append(f'Must be at least {self.MIN_LENGTH} characters long.')
        if not re.search(r'[a-z]', password):
            errors.append('Must contain a lowercase letter.')
        if not re.search(r'[A-Z]', password):
            errors.append('Must contain an uppercase letter.')
        if not re.search(r'\d', password):
            errors.append('Must contain a digit.')
        if not re.search(r'[^\w\s]', password):
            errors.append('Must contain a symbol (e.g. ! @ # $).')

        # Reject passwords containing the user's email local-part or name
        if user is not None:
            tokens = []
            if getattr(user, 'email', ''):
                tokens.append(user.email.split('@')[0].lower())
            if getattr(user, 'full_name', ''):
                tokens.extend(user.full_name.lower().split())
            for tok in tokens:
                if len(tok) >= 4 and tok in password.lower():
                    errors.append(f'Must not contain your name or email ({tok}).')
                    break

        if errors:
            raise ValidationError(errors, code='password_too_weak')

    def get_help_text(self):
        return _(
            'Your password must be at least 12 characters and include lowercase, uppercase, '
            'a digit, and a symbol. It must not contain your name or email.'
        )
