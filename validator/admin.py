from django.contrib import admin

from .models import ATPValidation


@admin.register(ATPValidation)
class ATPValidationAdmin(admin.ModelAdmin):
    list_display = ('sample', 'is_valid', 'validated_at')
    list_filter = ('is_valid', 'validated_at')
    search_fields = ('sample', 'validation_message')
