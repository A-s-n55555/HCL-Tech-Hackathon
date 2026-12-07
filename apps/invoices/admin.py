from django.contrib import admin

from .models import Invoice, InvoiceLine


class LineInline(admin.TabularInline):
    model = InvoiceLine
    extra = 0


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ("invoice_no", "organization", "po", "status", "total", "due_date")
    list_filter = ("status", "organization")
    inlines = [LineInline]
