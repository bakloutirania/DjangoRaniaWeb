from datetime import timedelta

from django.contrib import admin, messages
from django.utils import timezone

from .models import Appointment


class AppointmentInline(admin.StackedInline):
    """Affiche l'historique des rendez-vous dans la fiche d'un patient."""

    model = Appointment
    extra = 0
    readonly_fields = ("created_at", "updated_at")
    fields = (
        "doctor",
        "appointment_date",
        "duration_minutes",
        "status",
        "reason",
        "prescription",
        "created_at",
        "updated_at",
    )


class DateRangeFilter(admin.SimpleListFilter):
    """Filtre personnalisé par période sur la date du rendez-vous."""

    title = "Date du rendez-vous"
    parameter_name = "date_range"

    def lookups(self, request, model_admin):
        return (
            ("today", "Aujourd'hui"),
            ("week", "Cette semaine"),
            ("upcoming", "À venir"),
        )

    def queryset(self, request, queryset):
        today = timezone.localdate()
        if self.value() == "today":
            return queryset.filter(appointment_date__date=today)
        if self.value() == "week":
            start_of_week = today - timedelta(days=today.weekday())
            end_of_week = start_of_week + timedelta(days=6)
            return queryset.filter(appointment_date__date__range=(start_of_week, end_of_week))
        if self.value() == "upcoming":
            return queryset.filter(appointment_date__gte=timezone.now())
        return queryset


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("appointment_date", "doctor", "patient", "duration_minutes", "status")
    list_filter = ("status", "doctor", DateRangeFilter)
    search_fields = (
        "patient__last_name",
        "patient__first_name",
        "patient__national_id",
        "doctor__last_name",
        "doctor__first_name",
        "doctor__license_number",
    )
    ordering = ("-appointment_date",)
    readonly_fields = ("created_at", "updated_at")
    autocomplete_fields = ("doctor", "patient")
    list_per_page = 25
    fieldsets = (
        ("Participants", {"fields": ("doctor", "patient")}),
        ("Planification", {"fields": ("appointment_date", "duration_minutes", "status")}),
        ("Dossier", {"fields": ("reason", "prescription")}),
        ("Suivi", {"fields": ("created_at", "updated_at")}),
    )
    actions = ["confirm_appointments", "cancel_appointments"]

    @admin.action(description="Confirmer les rendez-vous sélectionnés")
    def confirm_appointments(self, request, queryset):
        updated = queryset.update(status=Appointment.Status.CONFIRMED)
        self.message_user(
            request,
            f"{updated} rendez-vous confirmé(s).",
            messages.SUCCESS,
        )

    @admin.action(description="Annuler les rendez-vous sélectionnés")
    def cancel_appointments(self, request, queryset):
        updated = queryset.update(status=Appointment.Status.CANCELLED)
        self.message_user(
            request,
            f"{updated} rendez-vous annulé(s).",
            messages.SUCCESS,
        )
