from django.dispatch import Signal

event_proposed = Signal()  # event
event_approved = Signal()  # event
event_removed = Signal()  # event
attendee_checked_in = Signal()  # registration
event_hosted = Signal()  # event
