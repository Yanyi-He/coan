from django.urls import path

from . import views

urlpatterns = [
    path("conversations", views.ConversationListView.as_view(), name="conversations"),
    path("conversations/<int:pk>/messages", views.MessageListView.as_view(), name="conversation-messages"),
    path("block/<str:username>", views.BlockView.as_view(), name="block-user"),
]
