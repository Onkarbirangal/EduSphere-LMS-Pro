from django.contrib import admin
from apps.alumni.models import AlumniProfile, AlumniReferral, AlumniDonation

admin.site.register(AlumniProfile)
admin.site.register(AlumniReferral)
admin.site.register(AlumniDonation)
