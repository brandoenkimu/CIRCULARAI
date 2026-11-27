from django.contrib import admin
from .models import Conversation, Message, Ticket

admin.site.register([Conversation, Message, Ticket])
