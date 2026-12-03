from django.conf import settings


def option(name: str):
    return settings.COMMUNITY_MEDIA[name]
