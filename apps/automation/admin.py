from django.contrib import admin
from apps.automation.models import AutomationRule, AutomationExecution

admin.site.register(AutomationRule)
admin.site.register(AutomationExecution)
