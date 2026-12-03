from django.urls import path

from . import views as v

urlpatterns = [
    path("feed", v.FeedView.as_view()),
    path("capabilities", v.CapabilitiesView.as_view()),
    path("generation-requests", v.GenerationView.as_view()),
    path("mine", v.MineView.as_view()),
    path("review", v.ReviewQueueView.as_view()),
    path("uploads", v.UploadStartView.as_view()),
    path("uploads/<uuid:video_id>", v.UploadView.as_view()),
    path("uploads/<uuid:video_id>/parts", v.UploadPartsView.as_view()),
    path("uploads/<uuid:video_id>/complete", v.UploadCompleteView.as_view()),
    path("videos/<uuid:video_id>", v.VideoDetailView.as_view()),
    path("videos/<uuid:video_id>/like", v.LikeView.as_view()),
    path("videos/<uuid:video_id>/comments", v.CommentsView.as_view()),
    path("videos/<uuid:video_id>/report", v.ReportView.as_view()),
    path("videos/<uuid:video_id>/transition", v.TransitionView.as_view()),
    path("videos/<uuid:video_id>/ticket", v.PlaybackTicketView.as_view()),
    path("creators/<int:creator_id>/follow", v.FollowView.as_view()),
    path("comments/<uuid:comment_id>", v.CommentDeleteView.as_view()),
    path("playback/<uuid:video_id>/<path:asset>", v.PlaybackAssetView.as_view()),
    path("internal/jobs/<uuid:job_id>/claim", v.JobClaimView.as_view()),
    path("internal/jobs/<uuid:job_id>/heartbeat", v.JobHeartbeatView.as_view()),
    path("internal/jobs/<uuid:job_id>/complete", v.JobFinishView.as_view()),
    path("internal/jobs/<uuid:job_id>/fail", v.JobFailView.as_view()),
]
