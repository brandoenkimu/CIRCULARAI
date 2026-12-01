from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.db.models.functions import Coalesce
from django.core.cache import cache
from django.utils import timezone
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST
from apps.core.audit import audit, notify
from apps.core.permissions import role_required
from apps.core.ratelimit import limit
from .models import Conversation, Message, Ticket
from .relations import relations, get_conversation, can_chat

U = get_user_model()

REACTIONS = ['👍', '❤️', '😂', '😮', '😢', '🙏']
WINDOW = 60  # how many recent messages the poll keeps in sync (deleted / reactions / read ticks)


def _conversation_for(request, cid):
    """The conversation if the signed-in user is one of its two people, otherwise 404."""
    conv = get_object_or_404(Conversation, pk=cid)
    if not conv.has(request.user):
        raise Http404
    return conv


def _mark_seen(conv, me):
    """Record that the other person's messages reached this user (delivered) and were opened (read).

    Called whenever this user's chat is loaded. The read time is set only the first time.
    """
    now = timezone.now()
    # one UPDATE instead of two: only rows that still need a tick are touched
    conv.messages.exclude(sender=me).filter(Q(delivered=False) | Q(read=False)).update(
        delivered=True, read=True, read_at=Coalesce('read_at', now)
    )


def _state(messages_qs, me_id):
    """Current status of recent messages, so the client can update ticks, deletes and reactions."""
    recent = messages_qs.order_by('-pk')[:WINDOW].values(
        'pk', 'deleted', 'read', 'delivered', 'read_at', 'reactions'
    )
    return {
        r['pk']: {
            'deleted': r['deleted'],
            'read': r['read'],
            'delivered': bool(r['delivered'] or r['read']),
            'read_at': timezone.localtime(r['read_at']).isoformat() if r['read_at'] else None,
            'reactions': {e: len(u) for e, u in (r['reactions'] or {}).items() if u},
            'mine': [e for e, u in (r['reactions'] or {}).items() if me_id in u],
        }
        for r in recent
    }


def message_json(m, me_id):
    """Everything the browser needs to draw one message (deleted messages carry no text)."""
    reply = None
    if m.reply_to_id:
        parent = m.reply_to
        reply = {
            'id': parent.pk,
            'name': parent.sender.name,
            'body': '' if parent.deleted else parent.body[:90],
        }
    return {
        'id': m.pk,
        'uid': m.sender_id,
        'name': m.sender.name,
        'body': '' if m.deleted else m.body,
        'deleted': m.deleted,
        'at': timezone.localtime(m.created).isoformat(),
        'read': m.read,
        'delivered': bool(m.delivered or m.read),
        'read_at': timezone.localtime(m.read_at).isoformat() if m.read_at else None,
        'reply': reply,
        'reactions': {e: len(u) for e, u in (m.reactions or {}).items() if u},
        'mine': [e for e, u in (m.reactions or {}).items() if me_id in u],
    }


def peer_json(peer, conv, me):
    typing = bool(cache.get(f'typing:{conv.pk}:{peer.pk}'))
    return {'online': peer.is_online, 'status': peer.last_seen_text, 'typing': typing}


@login_required
def inbox(request, cid=None):
    rel = relations(request.user)
    convs = list(
        Conversation.objects.filter(Q(user_a=request.user) | Q(user_b=request.user)).select_related(
            'user_a', 'user_b'
        )
    )
    for c in convs:
        c.peer = c.other(request.user)
        c.unread = c.messages.filter(read=False).exclude(sender=request.user).count()
        c.last = c.messages.last()
        c.allowed = c.peer.pk in rel
    started = {c.peer.pk for c in convs}
    people = [
        (u, rel[u.pk]) for u in U.objects.filter(pk__in=rel.keys()).exclude(pk__in=started)[:30]
    ]
    active = None
    if cid:
        active = get_object_or_404(Conversation, pk=cid)
        if not active.has(request.user):
            raise Http404
        active.peer = active.other(request.user)
        active.allowed = active.peer.pk in rel
        _mark_seen(active, request.user)
        active.msgs = list(active.messages.select_related('sender').order_by('-created')[:100])[
            ::-1
        ]
        active.msgs = [message_json(m, request.user.pk) for m in active.msgs]
    return render(
        request,
        'chat/inbox.html',
        {'convs': convs, 'people': people, 'active': active, 'reactions': REACTIONS},
    )


@login_required
@require_POST
def start(request, uid):
    other = get_object_or_404(U, pk=uid)
    if not can_chat(request.user, other):
        audit(request, 'chat.denied', f'to {other.email}')
        raise Http404
    c = get_conversation(request.user, other)
    return redirect('chat-room', cid=c.pk)


@login_required
def tickets(request):
    if request.method == 'POST':
        subj = request.POST.get('subject', '').strip()[:120]
        if len(subj) < 4:
            messages.error(request, 'Please describe the problem.')
            return redirect('tickets')
        agent = (
            U.objects.filter(role='support', is_active=True).order_by('assigned_tickets').first()
            or U.objects.filter(role='admin').first()
        )
        t = Ticket.objects.create(user=request.user, subject=subj, agent=agent)
        if agent:
            c = get_conversation(request.user, agent)
            Message.objects.create(
                conversation=c, sender=request.user, body=f'Ticket #{t.pk}: {subj}'
            )
            notify(agent, f'New ticket #{t.pk}', subj, f'/chat/{c.pk}/')
        audit(request, 'ticket.created', f'#{t.pk} {subj[:60]}')
        messages.success(request, 'Ticket opened. An agent will reply in chat.')
        return redirect('tickets')
    qs = (
        Ticket.objects.filter(Q(user=request.user) | Q(agent=request.user))
        if request.user.role != 'admin'
        else Ticket.objects.all()
    )
    return render(
        request, 'chat/tickets.html', {'tickets': qs.select_related('user', 'agent')[:100]}
    )


@role_required('support', 'admin')
@require_POST
def ticket_status(request, pk):
    t = get_object_or_404(Ticket, pk=pk)
    s = request.POST.get('status')
    if s in dict(Ticket.STATUS):
        t.status = s
        t.save()
        audit(request, 'ticket.status', f'#{t.pk} -> {s}')
    return redirect('tickets')


@login_required
@require_POST
@limit('chat-send', 40, 60)
def send(request, cid):
    """Send a message (optionally a reply). Works over plain HTTP so it also runs where WebSockets do not."""
    conv = _conversation_for(request, cid)
    if not can_chat(request.user, conv.other(request.user)):
        return JsonResponse({'error': 'You can no longer message this person.'}, status=403)
    body = request.POST.get('body', '').strip()[:2000]
    if not body:
        return JsonResponse({'error': 'Empty message.'}, status=400)
    parent = None
    if request.POST.get('reply_to', '').isdigit():
        parent = conv.messages.filter(
            pk=int(request.POST['reply_to'])
        ).first()  # must be in THIS chat
    m = Message.objects.create(conversation=conv, sender=request.user, body=body, reply_to=parent)
    conv.save()  # bumps "updated" so the conversation moves to the top
    cache.delete(f'typing:{conv.pk}:{request.user.pk}')
    notify(conv.other(request.user), request.user.name, body[:80], f'/chat/{conv.pk}/')
    return JsonResponse(message_json(m, request.user.pk))


@login_required
def poll(request, cid):
    """New messages after ?after=<id>, plus the current state of recent ones and the other person's presence."""
    conv = _conversation_for(request, cid)
    after = int(request.GET['after']) if request.GET.get('after', '').isdigit() else 0
    _mark_seen(conv, request.user)
    new = conv.messages.filter(pk__gt=after).select_related('sender', 'reply_to__sender')
    return JsonResponse(
        {
            'messages': [message_json(m, request.user.pk) for m in new],
            'state': _state(conv.messages.all(), request.user.pk),
            'peer': peer_json(conv.other(request.user), conv, request.user),
        }
    )


@login_required
@require_POST
@limit('chat-typing', 60, 60)
def typing(request, cid):
    conv = _conversation_for(request, cid)
    cache.set(f'typing:{conv.pk}:{request.user.pk}', 1, 4)
    return JsonResponse({'ok': True})


@login_required
@require_POST
def delete_message(request, pk):
    """Only the sender can delete their own message. The text is wiped, the row is kept for the audit trail."""
    m = get_object_or_404(Message, pk=pk, sender=request.user)
    m.deleted = True
    m.body = ''
    m.reactions = {}
    m.save(update_fields=['deleted', 'body', 'reactions'])
    audit(request, 'chat.message_deleted', f'message {m.pk} in conversation {m.conversation_id}')
    return JsonResponse({'ok': True})


@login_required
@require_POST
def react(request, pk):
    """Toggle one emoji reaction by the signed-in user on a message in one of their conversations."""
    m = get_object_or_404(Message, pk=pk)
    if not m.conversation.has(request.user) or m.deleted:
        raise Http404
    emoji = request.POST.get('emoji', '')
    if emoji not in REACTIONS:
        return JsonResponse({'error': 'Unknown reaction.'}, status=400)
    users = set((m.reactions or {}).get(emoji, []))
    users ^= {request.user.pk}  # add if missing, remove if present
    reactions = dict(m.reactions or {})
    reactions[emoji] = sorted(users)
    m.reactions = reactions
    m.save(update_fields=['reactions'])
    return JsonResponse({'ok': True})