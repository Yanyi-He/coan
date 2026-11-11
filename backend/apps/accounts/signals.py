"""Domain events published by the accounts app."""

from django.dispatch import Signal

# kwargs: user
user_registered = Signal()
# kwargs: user
email_verified = Signal()
# kwargs: user, fields (list[str])
profile_updated = Signal()
# kwargs: user
profile_completed = Signal()
