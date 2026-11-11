from django.dispatch import Signal

profile_registered = Signal()  # profile
matched = Signal()  # match
match_completed = Signal()  # match
