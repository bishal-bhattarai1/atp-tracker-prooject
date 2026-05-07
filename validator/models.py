from django.db import models


class ATPValidation(models.Model):
    sample = models.CharField(max_length=200)
    validated_at = models.DateTimeField(auto_now_add=True)
    is_valid = models.BooleanField()
    validation_message = models.CharField(max_length=255)
    details = models.JSONField(blank=True, null=True)

    class Meta:
        ordering = ['-validated_at']

    def __str__(self):
        return f"{self.sample} ({'valid' if self.is_valid else 'invalid'})"


class SheetRow(models.Model):
    spreadsheet_id = models.CharField(max_length=128)
    worksheet_name = models.CharField(max_length=128, blank=True, null=True)
    gid = models.IntegerField(blank=True, null=True)
    row_number = models.IntegerField()
    row_key = models.CharField(max_length=255, blank=True, null=True, db_index=True)
    data = models.JSONField()
    imported_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-imported_at']

    def __str__(self):
        title = self.worksheet_name or self.spreadsheet_id
        key = self.row_key or self.row_number
        return f"{title} row {key}"
