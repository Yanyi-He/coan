from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Verb(models.TextChoices):
        COMMENT_ON_POST = "comment_on_post"
        REPLY_TO_COMMENT = "reply_to_comment"
        ANSWER_ACCEPTED = "answer_accepted"
        NEW_MESSAGE = "new_message"
        EVENT_CONFIRMED = "event_confirmed"
        EVENT_WAITLISTED = "event_waitlisted"
        EVENT_PROMOTED = "event_promoted"
        EVENT_APPROVED = "event_approved"
        EVENT_CANCELLED = "event_cancelled"
        MENTOR_REQUEST = "mentor_request"
        MENTOR_ACCEPTED = "mentor_accepted"
        MENTOR_DECLINED = "mentor_declined"
        ORDER_UPDATED = "order_updated"
        DONATION_ACCEPTED = "donation_accepted"
        VOLUNTEER_APPLICATION = "volunteer_application"
        CONTACT_MESSAGE = "contact_message"
        JOB_SOURCE_DISABLED = "job_source_disabled"
        SPEAKING_REQUEST = "speaking_request"
        SPEAKING_MATCHED = "speaking_matched"
        SPEAKING_EXPIRED = "speaking_expired"
        WEEKLY_READ_DRAFT = "weekly_read_draft"

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    verb = models.CharField(max_length=32, choices=Verb.choices)
    target_type = models.CharField(max_length=32, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    data = models.JSONField(default=dict, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["recipient", "read_at", "-created_at"])]
