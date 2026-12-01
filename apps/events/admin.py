from django.contrib import admin
from apps.events.models import CampusEvent, EventRegistration

admin.site.register(CampusEvent)
admin.site.register(EventRegistration)
