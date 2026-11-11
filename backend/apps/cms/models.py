"""Editorial content managed in Wagtail and served headlessly via the v2 API.

Pages are localised with Wagtail's native i18n (one tree per locale); editors
translate with the built-in "Translate" action from simple_translation.
"""

from __future__ import annotations

from django.db import models
from wagtail import blocks
from wagtail.admin.panels import FieldPanel
from wagtail.api import APIField
from wagtail.fields import RichTextField, StreamField
from wagtail.images.api.fields import ImageRenditionField
from wagtail.images.blocks import ImageChooserBlock
from wagtail.models import Page
from wagtail.search import index


class StatBlock(blocks.StructBlock):
    value = blocks.CharBlock(max_length=16, help_text="e.g. 3,200")
    label = blocks.CharBlock(max_length=80)

    class Meta:
        icon = "pick"


class CallToActionBlock(blocks.StructBlock):
    title = blocks.CharBlock(max_length=120)
    text = blocks.TextBlock(required=False)
    link_label = blocks.CharBlock(max_length=40)
    link_url = blocks.CharBlock(max_length=200, help_text="Relative path like /events or a full URL")


class BodyBlock(blocks.StreamBlock):
    heading = blocks.CharBlock(form_classname="title", icon="title")
    paragraph = blocks.RichTextBlock(features=["bold", "italic", "link", "ol", "ul", "h3"])
    image = ImageChooserBlock()
    quote = blocks.StructBlock(
        [("text", blocks.TextBlock()), ("attribution", blocks.CharBlock(required=False))], icon="openquote"
    )
    stats = blocks.ListBlock(StatBlock(), icon="list-ul")
    cta = CallToActionBlock()


class HomePage(Page):
    hero_title = models.CharField(max_length=140)
    hero_subtitle = models.TextField(max_length=400)
    mission = RichTextField(features=["bold", "italic", "link"], blank=True)
    impact = StreamField([("stat", StatBlock())], blank=True)
    land_acknowledgement = models.TextField(blank=True)

    content_panels = [
        *Page.content_panels,
        FieldPanel("hero_title"),
        FieldPanel("hero_subtitle"),
        FieldPanel("mission"),
        FieldPanel("impact"),
        FieldPanel("land_acknowledgement"),
    ]
    api_fields = [APIField(f) for f in ("hero_title", "hero_subtitle", "mission", "impact", "land_acknowledgement")]
    subpage_types = ["cms.StandardPage", "cms.StoryIndexPage"]


class StandardPage(Page):
    intro = models.TextField(max_length=500, blank=True)
    body = StreamField(BodyBlock(), blank=True)

    content_panels = [*Page.content_panels, FieldPanel("intro"), FieldPanel("body")]
    search_fields = [*Page.search_fields, index.SearchField("intro"), index.SearchField("body")]
    api_fields = [APIField("intro"), APIField("body")]


class StoryIndexPage(Page):
    intro = models.TextField(max_length=500, blank=True)

    content_panels = [*Page.content_panels, FieldPanel("intro")]
    api_fields = [APIField("intro")]
    subpage_types = ["cms.StoryPage"]


class StoryPage(Page):
    published_on = models.DateField()
    excerpt = models.TextField(max_length=300)
    cover = models.ForeignKey("wagtailimages.Image", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    author_name = models.CharField(max_length=80, blank=True)
    body = StreamField(BodyBlock())

    content_panels = [
        *Page.content_panels,
        FieldPanel("published_on"),
        FieldPanel("excerpt"),
        FieldPanel("cover"),
        FieldPanel("author_name"),
        FieldPanel("body"),
    ]
    search_fields = [*Page.search_fields, index.SearchField("excerpt"), index.SearchField("body")]
    api_fields = [
        APIField("published_on"),
        APIField("excerpt"),
        APIField("author_name"),
        APIField("cover", serializer=ImageRenditionField("fill-1200x800|format-webp")),
        APIField("cover_thumb", serializer=ImageRenditionField("fill-600x400|format-webp", source="cover")),
        APIField("body"),
    ]
    parent_page_types = ["cms.StoryIndexPage"]

    class Meta:
        ordering = ["-published_on"]
