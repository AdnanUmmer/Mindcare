from __future__ import annotations

from django.conf import settings
from django.db import models


class Language(models.Model):
    code = models.SlugField(max_length=16, unique=True)  # ISO 639-1 where one exists
    name = models.CharField(max_length=64, unique=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class Specialty(models.Model):
    slug = models.SlugField(max_length=64, unique=True)
    name = models.CharField(max_length=128, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "specialties"

    def __str__(self) -> str:
        return self.name


class PlatformSettings(models.Model):
    """Versioned platform settings. Never edited in place: add a new version.

    Money is in paise, rates in basis points (1500 = 15%).
    """

    version = models.PositiveIntegerField(unique=True)
    effective_from = models.DateTimeField()
    commission_bps = models.PositiveIntegerField()
    video_fee_floor_paise = models.PositiveIntegerField()
    video_fee_ceiling_paise = models.PositiveIntegerField()
    video_fee_default_paise = models.PositiveIntegerField()
    chat_fee_floor_paise = models.PositiveIntegerField()
    chat_fee_ceiling_paise = models.PositiveIntegerField()
    chat_fee_default_paise = models.PositiveIntegerField()
    lead_time_minutes = models.PositiveIntegerField()
    session_minutes = models.PositiveIntegerField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(video_fee_floor_paise__lte=models.F("video_fee_ceiling_paise")),
                name="video_floor_lte_ceiling",
            ),
            models.CheckConstraint(
                condition=models.Q(chat_fee_floor_paise__lte=models.F("chat_fee_ceiling_paise")),
                name="chat_floor_lte_ceiling",
            ),
            models.CheckConstraint(
                condition=models.Q(commission_bps__lte=10000), name="commission_lte_100pct"
            ),
        ]

    def __str__(self) -> str:
        return f"Settings v{self.version}"

    @classmethod
    def current(cls) -> PlatformSettings:
        from django.utils import timezone

        found = cls.objects.filter(effective_from__lte=timezone.now()).order_by("-version").first()
        if found is None:
            raise RuntimeError("No platform settings configured")
        return found


class CancellationRule(models.Model):
    """Versioned cancellation policy (PRD §5, all values [CONFIRM]).

    Bookings will record the version in force when they were made, so changing
    the policy never changes the terms of existing bookings.
    """

    version = models.PositiveIntegerField(unique=True)
    effective_from = models.DateTimeField()
    free_before_hours = models.PositiveIntegerField()  # cancel earlier than this: free
    partial_from_hours = models.PositiveIntegerField()  # between this and free_before: partial
    partial_fee_bps = models.PositiveIntegerField()
    late_fee_bps = models.PositiveIntegerField()  # later than partial_from_hours
    no_show_fee_bps = models.PositiveIntegerField()
    doctor_cancel_refund_bps = models.PositiveIntegerField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-version"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(partial_from_hours__lt=models.F("free_before_hours")),
                name="partial_window_inside_free_window",
            ),
            models.CheckConstraint(
                condition=models.Q(partial_fee_bps__lte=10000)
                & models.Q(late_fee_bps__lte=10000)
                & models.Q(no_show_fee_bps__lte=10000)
                & models.Q(doctor_cancel_refund_bps__lte=10000),
                name="cancellation_bps_lte_100pct",
            ),
        ]

    def __str__(self) -> str:
        return f"Cancellation rule v{self.version}"

    @classmethod
    def current(cls) -> CancellationRule:
        from django.utils import timezone

        found = cls.objects.filter(effective_from__lte=timezone.now()).order_by("-version").first()
        if found is None:
            raise RuntimeError("No cancellation rule configured")
        return found


class BlockedMedicine(models.Model):
    """Medicines that may never be prescribed in a teleconsultation (Telemedicine Practice
    Guidelines 2020: Schedule X and NDPS-listed drugs). Matched against the generic name a
    psychiatrist types. Admin-editable; the starting list must be confirmed by a lawyer."""

    name = models.CharField(max_length=80, unique=True)  # lowercase generic name
    reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args: object, **kwargs: object) -> None:
        self.name = self.name.strip().lower()
        super().save(*args, **kwargs)  # type: ignore[arg-type]
