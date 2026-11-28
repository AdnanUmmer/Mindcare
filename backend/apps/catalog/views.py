from __future__ import annotations

from rest_framework import serializers
from rest_framework.generics import ListAPIView

from core.permissions import PublicDirectory

from .models import Language, Specialty


class LanguageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Language
        fields = ["code", "name"]


class SpecialtySerializer(serializers.ModelSerializer):
    class Meta:
        model = Specialty
        fields = ["slug", "name"]


class LanguageListView(ListAPIView):
    # Public: the site's filters show these to visitors (decision of 2026-11-28).
    permission_classes = [PublicDirectory]
    throttle_scope = "directory"
    serializer_class = LanguageSerializer
    queryset = Language.objects.filter(is_active=True)


class SpecialtyListView(ListAPIView):
    permission_classes = [PublicDirectory]
    throttle_scope = "directory"
    serializer_class = SpecialtySerializer
    queryset = Specialty.objects.filter(is_active=True)
