from django.contrib import admin
from apps.inventory.models import AssetCategory, CampusAsset, StockMovement

admin.site.register(AssetCategory)
admin.site.register(CampusAsset)
admin.site.register(StockMovement)
