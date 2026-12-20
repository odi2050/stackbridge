"""Configuration declared by installed modules and read by both processes."""
import os
from dataclasses import dataclass
from importlib import import_module
from importlib.util import find_spec
from urllib.parse import urlsplit

from django import forms
from django.conf import settings

from .jobs import cipher
from .models import IntegrationSetting


class ServiceURLField(forms.URLField):
    def clean(self, value):
        value = super().clean(value)
        parts = urlsplit(value)
        if value and (parts.scheme not in {"http", "https"} or parts.username is not None
                      or parts.query or parts.fragment):
            raise forms.ValidationError("Utilisez une adresse HTTP ou HTTPS sans identifiants, requête ni fragment.")
        return value


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str = "text"
    default: str = ""
    advanced: bool = False
    choices: tuple = ()

    def form_field(self, initial):
        options = {"label": self.label, "required": False}
        if self.choices:
            return forms.ChoiceField(label=self.label, choices=self.choices, initial=initial)
        if self.kind == "secret":
            return forms.CharField(**options, max_length=4000, widget=forms.PasswordInput(
                attrs={"autocomplete": "new-password"}),
                help_text="Laissez vide pour conserver la valeur existante.")
        if self.kind == "url":
            return ServiceURLField(**options, max_length=500, initial=initial, assume_scheme="https")
        if self.kind == "tokens":
            return forms.IntegerField(**options, min_value=500, max_value=6000, initial=initial)
        return forms.CharField(**options, max_length=255, initial=initial)


def configured(key, default=""):
    record = IntegrationSetting.objects.filter(pk=key).first()
    if record:
        return cipher().decrypt(record.value.encode()).decode()
    return os.getenv(key, default)


def installed_sections():
    sections = {}
    for module in settings.MODULES.values():
        reference = f"{module.package}.configuration"
        if find_spec(reference):
            for slug, title, fields in import_module(reference).SECTIONS:
                sections.setdefault(slug, (title, fields))
    return sections


def section_form(fields, data=None):
    form = forms.Form(data)
    for field in fields:
        form.fields[field.key] = field.form_field(None if field.kind == "secret" else configured(field.key, field.default))
        form.fields[field.key].advanced = field.advanced
        if field.kind == "secret":
            form.fields[field.key + "_clear"] = forms.BooleanField(required=False, label=f"Effacer · {field.label}")
    return form
