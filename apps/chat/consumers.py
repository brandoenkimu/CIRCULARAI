"""WebSocket consumers.
/ws/chat/<conversation_id>/  live messages, typing indicator, read receipts (only the two participants may join)
/ws/me/                      per-user channel for notifications and unread badges
"""

import json
from channels.db import database_sync_to_async as db
from channels.generic.websocket import AsyncWebsocketConsumer
from .models import Conversation, Message
from .relations import can_chat


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope['user']
        self.cid = int(self.scope['url_route']['kwargs']['cid'])
        ok = self.user.is_authenticated and await self.allowed()
        if not ok:
            return await self.close(code=4403)
        self.group = f'chat_{self.cid}'
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    @db
    def allowed(self):
        c = Conversation.objects.filter(pk=self.cid).first()
        return bool(
            c and c.has(self.user) and can_chat(self.user, c.other(self.user))
        )  # relationship must still exist

    async def disconnect(self, code):
        if hasattr(self, 'group'):
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def receive(self, text_data=None, bytes_data=None):
        try:
            d = json.loads(text_data)
        except ValueError:
            return
        t = d.get('type')
        if t == 'message':
            body = str(d.get('body', '')).strip()[:2000]
            if not body:
                return
            m = await self.save(body)
            await self.channel_layer.group_send(
                self.group, {'type': 'relay', 'event': {'type': 'message', **m}}
            )
            other = m.pop('other_id')
            await self.channel_layer.group_send(
                f'user_{other}',
                {
                    'type': 'push',
                    'kind': 'message',
                    'title': m['sender_name'],
                    'body': body[:80],
                    'url': f'/chat/{self.cid}/',
                },
            )
        elif t == 'typing':
            await self.channel_layer.group_send(
                self.group, {'type': 'relay', 'event': {'type': 'typing', 'uid': self.user.pk}}
            )
        elif t == 'read':
            await self.mark_read()
            await self.channel_layer.group_send(
                self.group, {'type': 'relay', 'event': {'type': 'read', 'uid': self.user.pk}}
            )

    @db
    def save(self, body):
        c = Conversation.objects.get(pk=self.cid)
        m = Message.objects.create(conversation=c, sender=self.user, body=body)
        c.save()
        return {
            'id': m.pk,
            'uid': self.user.pk,
            'sender_name': self.user.name,
            'body': m.body,
            'at': m.created.isoformat(),
            'other_id': c.other(self.user).pk,
        }

    @db
    def mark_read(self):
        Message.objects.filter(conversation_id=self.cid, read=False).exclude(
            sender=self.user
        ).update(read=True)

    async def relay(self, e):
        await self.send(json.dumps(e['event']))


class UserConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.user = self.scope['user']
        if not self.user.is_authenticated:
            return await self.close(code=4401)
        self.group = f'user_{self.user.pk}'
        await self.channel_layer.group_add(self.group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        if hasattr(self, 'group'):
            await self.channel_layer.group_discard(self.group, self.channel_name)

    async def push(self, e):
        await self.send(
            json.dumps({k: v for k, v in e.items() if k != 'type'} | {'type': e['kind']})
        )
