from django.urls import path
from apps.streaming.views import (
    media_stream_proxy_view, subtitle_vtt_view, live_studio_view, live_watch_room_view,
    watch_hub_view, watch_video_view, teacher_videos_view, admin_video_control_view,
    streaming_progress_api, streaming_note_api, streaming_chat_api,
    streaming_attendance_api, livekit_webhook_view,
    video_download_view, streaming_save_toggle_api, streaming_playlist_api,
    streaming_mark_completed_api, streaming_interaction_api
)

urlpatterns = [
    path('streaming/media/<str:token>/', media_stream_proxy_view, name='media_stream_proxy'),
    path('streaming/subtitles/<int:asset_id>/<str:lang_code>.vtt', subtitle_vtt_view, name='subtitle_vtt'),
    path('streaming/download/<int:asset_id>/', video_download_view, name='video_download'),
    path('studio/', live_studio_view, name='live_studio'),
    path('studio/<str:room_name>/', live_studio_view, name='live_studio_room'),
    path('live/watch/<str:room_name>/', live_watch_room_view, name='live_watch_room'),
    path('watch/', watch_hub_view, name='watch_hub'),
    path('watch/<int:asset_id>/', watch_video_view, name='watch_video'),
    path('teacher/videos/', teacher_videos_view, name='teacher_videos'),
    path('admin-portal/videos/', admin_video_control_view, name='admin_video_control'),

    # Streaming APIs & Provider Webhooks
    path('api/v1/streaming/progress/', streaming_progress_api, name='streaming_progress_api'),
    path('api/v1/streaming/note/', streaming_note_api, name='streaming_note_api'),
    path('api/v1/streaming/chat/', streaming_chat_api, name='streaming_chat_api'),
    path('api/v1/streaming/attendance/', streaming_attendance_api, name='streaming_attendance_api'),
    path('api/v1/streaming/save/', streaming_save_toggle_api, name='streaming_save_toggle_api'),
    path('api/v1/streaming/playlist/', streaming_playlist_api, name='streaming_playlist_api'),
    path('api/v1/streaming/complete/', streaming_mark_completed_api, name='streaming_mark_completed_api'),
    path('api/v1/streaming/interaction/', streaming_interaction_api, name='streaming_interaction_api'),
    path('api/v1/streaming/livekit/webhook/', livekit_webhook_view, name='livekit_webhook'),
]
