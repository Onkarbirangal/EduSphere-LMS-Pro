from celery import shared_task

@shared_task(bind=True, max_retries=3)
def process_video_asset_task(self, asset_id):
    from apps.streaming.services import VideoProcessingEngine
    return VideoProcessingEngine.process_video_asset(asset_id)
