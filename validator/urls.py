from django.urls import path

from .views import (
    analytics_dashboard,
    favicon,
    home,
    nokia_dashboard,
    nokia_sheet_rows,
    regional_dashboard,
    reimport_nokia_sheet_rows,
    reimport_sheet,
    reimport_worldlink_sheet_rows,
    sheet_rows,
    sync_nokia_sheet,
    sync_sheet,
    worldlink_sheet_rows,
)

urlpatterns = [
    path('', home, name='home'),
    path('favicon.ico', favicon, name='favicon'),
    path('analytics/', analytics_dashboard, name='analytics_dashboard'),
    path('regional/', regional_dashboard, name='regional_dashboard'),
    path('sync-sheet/', sync_sheet, name='sync_sheet'),
    path('worldlink-atp/sheet-rows/', worldlink_sheet_rows, name='worldlink_sheet_rows'),
    path('worldlink-atp/sheet-rows/reimport/', reimport_worldlink_sheet_rows, name='reimport_worldlink_sheet_rows'),
    path('nokia-atp/', nokia_dashboard, name='nokia_dashboard'),
    path('nokia-atp/sync/', sync_nokia_sheet, name='sync_nokia_sheet'),
    path('nokia-atp/sheet-rows/', nokia_sheet_rows, name='nokia_sheet_rows'),
    path('nokia-atp/sheet-rows/reimport/', reimport_nokia_sheet_rows, name='reimport_nokia_sheet_rows'),
    path('sheet-rows/', sheet_rows, name='sheet_rows'),
    path('sheet-rows/reimport/', reimport_sheet, name='reimport_sheet'),
]
