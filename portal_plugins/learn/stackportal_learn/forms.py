from django import forms
from django.forms import formset_factory

from .models import Course


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "lesson"]
        labels = {"title": "Titre", "lesson": "Cours"}
        widgets = {"lesson": forms.Textarea(attrs={"rows": 15, "maxlength": 30000})}

    def clean_lesson(self):
        lesson = self.cleaned_data["lesson"]
        if len(lesson) > 30000:
            raise forms.ValidationError("La leçon dépasse 30 000 caractères.")
        return lesson


class QuestionForm(forms.Form):
    text = forms.CharField(label="Question", max_length=500)
    option_1 = forms.CharField(label="Réponse A", max_length=300)
    option_2 = forms.CharField(label="Réponse B", max_length=300)
    option_3 = forms.CharField(label="Réponse C", max_length=300)
    option_4 = forms.CharField(label="Réponse D", max_length=300)
    correct = forms.TypedChoiceField(label="Bonne réponse", choices=list(enumerate("ABCD")), coerce=int)
    explanation = forms.CharField(label="Explication", max_length=1000, widget=forms.Textarea(attrs={"rows": 2}))

    def clean(self):
        values = super().clean()
        options = [values.get(f"option_{i}") for i in range(1, 5)]
        if all(options) and len({option.casefold() for option in options}) != 4:
            raise forms.ValidationError("Proposez quatre réponses différentes.")
        return values


QuestionSet = formset_factory(QuestionForm, extra=0, min_num=3, max_num=8, validate_min=True, validate_max=True)
