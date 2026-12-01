from django.contrib import admin
from apps.streaming.models import (
    RecordingPolicy, Broadcast, LiveEgressJob, VideoAsset, VideoProcessingJob,
    VideoRendition, VideoSubtitle, VideoChapter, VideoProgress, VideoPlaybackEvent,
    VideoNote, VideoCheckpointQuestion, PlaybackAccessLog, StreamQualityMetric, LiveChatMessage
)

admin.site.register(RecordingPolicy)
admin.site.register(Broadcast)
admin.site.register(LiveEgressJob)
admin.site.register(VideoAsset)
admin.site.register(VideoProcessingJob)
admin.site.register(VideoRendition)
admin.site.register(VideoSubtitle)
admin.site.register(VideoChapter)
admin.site.register(VideoProgress)
admin.site.register(VideoPlaybackEvent)
admin.site.register(VideoNote)
admin.site.register(VideoCheckpointQuestion)
admin.site.register(PlaybackAccessLog)
admin.site.register(StreamQualityMetric)
admin.site.register(LiveChatMessage)
