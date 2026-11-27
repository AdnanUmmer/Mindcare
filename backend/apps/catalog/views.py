from __future__ import annotations

from rest_framework import serializers
from rest_framework.generics import ListAPIView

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
    serializer_class = LanguageSerializer
    queryset = Language.objects.filter(is_active=True)


class SpecialtyListView(ListAPIView):
    serializer_class = SpecialtySerializer
    queryset = Specialty.objects.filter(is_active=True)
