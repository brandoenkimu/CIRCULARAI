"""Chat: replies, reactions, deletion, presence, and the rule that outsiders can never read or write a conversation."""

from django.test import Client
from apps.core.tests import Base
from .models import Conversation, Message
from .relations import get_conversation


class ChatTests(Base):
    def setUp(self):
        super().setUp()
        self.conv = get_conversation(self.gen, self.sup)  # customer <-> support is always allowed
        self.me = self.login(self.gen)
        self.peer = self.login(self.sup)

    def send(self, client, body, **extra):
        return client.post(f'/chat/{self.conv.pk}/send/', {'body': body, **extra})

    def test_send_reply_and_poll(self):
        first = self.send(self.me, 'Hello support').json()
        reply = self.send(self.peer, 'How can I help?', reply_to=first['id']).json()
        self.assertEqual(reply['reply']['body'], 'Hello support')
        data = self.me.get(f'/chat/{self.conv.pk}/poll/?after={first["id"]}').json()
        self.assertEqual([m['body'] for m in data['messages']], ['How can I help?'])
        self.assertIn('peer', data)

    def test_reply_to_other_conversation_is_ignored(self):
        other = get_conversation(self.gen, self.adm)
        foreign = Message.objects.create(conversation=other, sender=self.adm, body='secret')
        sent = self.send(self.me, 'hi', reply_to=foreign.pk).json()
        self.assertIsNone(sent['reply'])

    def test_react_toggle_and_validation(self):
        mid = self.send(self.me, 'Nice').json()['id']
        self.assertEqual(
            self.peer.post(f'/chat/message/{mid}/react/', {'emoji': '👍'}).status_code, 200
        )
        self.assertEqual(Message.objects.get(pk=mid).reactions, {'👍': [self.sup.pk]})
        self.peer.post(f'/chat/message/{mid}/react/', {'emoji': '👍'})
        self.assertEqual(Message.objects.get(pk=mid).reactions, {'👍': []})
        self.assertEqual(
            self.peer.post(f'/chat/message/{mid}/react/', {'emoji': '<script>'}).status_code, 400
        )

    def test_only_sender_can_delete_and_text_is_wiped(self):
        mid = self.send(self.me, 'oops').json()['id']
        self.assertEqual(self.peer.post(f'/chat/message/{mid}/delete/').status_code, 404)
        self.assertEqual(self.me.post(f'/chat/message/{mid}/delete/').status_code, 200)
        m = Message.objects.get(pk=mid)
        self.assertTrue(m.deleted)
        self.assertEqual(m.body, '')
        shown = self.peer.get(f'/chat/{self.conv.pk}/poll/').json()['messages'][-1]
        self.assertTrue(shown['deleted'])
        self.assertEqual(shown['body'], '')

    def test_outsider_cannot_read_send_react_or_delete(self):
        mid = self.send(self.me, 'private').json()['id']
        outsider = self.login(self.col)
        self.assertEqual(outsider.get(f'/chat/{self.conv.pk}/poll/').status_code, 404)
        self.assertEqual(outsider.get(f'/chat/{self.conv.pk}/').status_code, 404)
        self.assertEqual(
            outsider.post(f'/chat/{self.conv.pk}/send/', {'body': 'x'}).status_code, 404
        )
        self.assertEqual(
            outsider.post(f'/chat/message/{mid}/react/', {'emoji': '👍'}).status_code, 404
        )
        self.assertEqual(outsider.post(f'/chat/message/{mid}/delete/').status_code, 404)

    def test_anonymous_and_get_are_blocked(self):
        anon = Client()
        self.assertEqual(anon.post(f'/chat/{self.conv.pk}/send/', {'body': 'x'}).status_code, 302)
        self.assertEqual(self.me.get(f'/chat/{self.conv.pk}/send/').status_code, 405)

    def test_message_is_not_rendered_as_html(self):
        self.send(self.me, '<img src=x onerror=alert(1)>')
        page = self.peer.get(f'/chat/{self.conv.pk}/').content.decode()
        self.assertNotIn('<img src=x', page)

    def test_presence(self):
        from django.core.cache import cache

        self.me.get('/dashboard/')  # middleware stamps last_seen
        self.gen.refresh_from_db()
        self.assertTrue(self.gen.is_online)
        self.assertEqual(self.gen.last_seen_text, 'online')
        self.peer.post(f'/chat/{self.conv.pk}/typing/')
        self.assertTrue(self.me.get(f'/chat/{self.conv.pk}/poll/').json()['peer']['typing'])
