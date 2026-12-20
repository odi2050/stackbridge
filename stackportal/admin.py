from django.contrib import admin
from django.conf import settings
from django import forms

from .models import ModuleAccess


class ModuleAccessForm(forms.ModelForm):
    slug = forms.ChoiceField(label="Application")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        choices = {slug: module.label for slug, module in settings.MODULES.items()}
        if self.instance.slug:
            choices.setdefault(self.instance.slug, self.instance.slug)
        self.fields["slug"].choices = list(choices.items())


@admin.register(ModuleAccess)
class ModuleAccessAdmin(admin.ModelAdmin):
    form = ModuleAccessForm
    filter_horizontal = ("groups",)
    list_display = ("slug",)
