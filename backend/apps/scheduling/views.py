from __future__ import annotations

from typing import Any

from django.http import Http404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.doctors.models import DoctorProfile
from core.permissions import IsDoctor

from .models import AvailabilityException, AvailabilityRule


def _own_profile(request: Request) -> DoctorProfile:
    profile = DoctorProfile.objects.filter(user=request.user).first()
    if profile is None:
        raise Http404
    return profile


class RuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = AvailabilityRule
        fields = [
            "id",
            "weekday",
            "start_time",
            "end_time",
            "offers_video",
            "offers_chat",
            "effective_from",
            "effective_to",
        ]
        read_only_fields = ["id"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        merged = {**(self._current() if self.instance else {}), **attrs}
        if merged["start_time"] >= merged["end_time"]:
            raise serializers.ValidationError({"end_time": "End time must be after start time."})
        if not (merged.get("offers_video", True) or merged.get("offers_chat", True)):
            raise serializers.ValidationError("Offer at least one session type.")
        frm, to = merged.get("effective_from"), merged.get("effective_to")
        if frm and to and frm > to:
            raise serializers.ValidationError(
                {"effective_to": "Must be on or after the start date."}
            )
        others = AvailabilityRule.objects.filter(
            doctor=self.context["doctor"],
            weekday=merged["weekday"],
            start_time__lt=merged["end_time"],
            end_time__gt=merged["start_time"],
        )
        if self.instance:
            others = others.exclude(pk=self.instance.pk)
        for other in others:
            disjoint = (to and other.effective_from and to < other.effective_from) or (
                frm and other.effective_to and other.effective_to < frm
            )
            if not disjoint:
                raise serializers.ValidationError("This overlaps another window on the same day.")
        return attrs

    def _current(self) -> dict[str, Any]:
        return {f: getattr(self.instance, f) for f in self.Meta.fields if f != "id"}


class ExceptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AvailabilityException
        fields = ["id", "date", "kind", "start_time", "end_time", "offers_video", "offers_chat"]
        read_only_fields = ["id"]

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["date"] < timezone.localdate():
            raise serializers.ValidationError({"date": "Pick today or a future date."})
        start, end = attrs.get("start_time"), attrs.get("end_time")
        if (start is None) != (end is None):
            raise serializers.ValidationError("Give both a start and an end time, or neither.")
        if attrs["kind"] == AvailabilityException.Kind.EXTRA and start is None:
            raise serializers.ValidationError("Extra availability needs a start and end time.")
        if start is not None and start >= end:
            raise serializers.ValidationError({"end_time": "End time must be after start time."})
        return attrs


class RuleListView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request: Request) -> Response:
        rules = _own_profile(request).availability_rules.all()
        return Response(RuleSerializer(rules, many=True).data)

    def post(self, request: Request) -> Response:
        doctor = _own_profile(request)
        serializer = RuleSerializer(data=request.data, context={"doctor": doctor})
        serializer.is_valid(raise_exception=True)
        serializer.save(doctor=doctor)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class RuleDetailView(APIView):
    permission_classes = [IsDoctor]

    def _get(self, request: Request, rule_id: str) -> tuple[DoctorProfile, AvailabilityRule]:
        doctor = _own_profile(request)
        rule = AvailabilityRule.objects.filter(pk=rule_id, doctor=doctor).first()
        if rule is None:
            raise Http404
        return doctor, rule

    def patch(self, request: Request, rule_id: str) -> Response:
        doctor, rule = self._get(request, rule_id)
        serializer = RuleSerializer(
            rule, data=request.data, partial=True, context={"doctor": doctor}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request: Request, rule_id: str) -> Response:
        _, rule = self._get(request, rule_id)
        rule.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ExceptionListView(APIView):
    permission_classes = [IsDoctor]

    def get(self, request: Request) -> Response:
        items = _own_profile(request).availability_exceptions.filter(date__gte=timezone.localdate())
        return Response(ExceptionSerializer(items, many=True).data)

    def post(self, request: Request) -> Response:
        doctor = _own_profile(request)
        serializer = ExceptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(doctor=doctor)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ExceptionDetailView(APIView):
    permission_classes = [IsDoctor]

    def delete(self, request: Request, exception_id: str) -> Response:
        item = AvailabilityException.objects.filter(
            pk=exception_id, doctor=_own_profile(request)
        ).first()
        if item is None:
            raise Http404
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
