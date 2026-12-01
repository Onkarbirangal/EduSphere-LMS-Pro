import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from apps.communication.models import MessageThread, Message

class ChatThreadConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.thread_id = self.scope['url_route']['kwargs']['thread_id']
        self.room_group_name = f"edusphere_thread_{self.thread_id}"
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close()
            return
        is_member = await self._is_participant(user.id, self.thread_id)
        if not is_member:
            await self.close()
            return
        await self.channel_layer.group_add(self.room_group_name, self.channel_name)
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.room_group_name, self.channel_name)

    async def receive(self, text_data):
        data = json.loads(text_data)
        body = (data.get('message') or '').strip()
        if not body:
            return
        user = self.scope['user']
        msg_data = await self._save_message(user.id, self.thread_id, body)
        await self.channel_layer.group_send(
            self.room_group_name,
            {
                'type': 'chat_message',
                'message': msg_data['body'],
                'sender': msg_data['sender'],
                'sent_at': msg_data['sent_at'],
            }
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps(event))

    @database_sync_to_async
    def _is_participant(self, user_id, thread_id):
        return MessageThread.objects.filter(id=thread_id, participants__id=user_id).exists()

    @database_sync_to_async
    def _save_message(self, user_id, thread_id, body):
        msg = Message.objects.create(thread_id=thread_id, sender_id=user_id, body=body)
        return {
            'body': msg.body,
            'sender': msg.sender.get_full_name() or msg.sender.username,
            'sent_at': msg.sent_at.strftime('%H:%M')
        }
