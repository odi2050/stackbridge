from django import forms
from .models import Course, Document, DocumentAnalysis, Workflow

class OwnedDocumentForm(forms.Form):
    document = forms.ModelChoiceField(label="Document", queryset=Document.objects.none())

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["document"].queryset = Document.objects.filter(owner=user).only("title")


class WorkflowForm(forms.Form):
    name = forms.CharField(label="Nom du workflow", max_length=150)
    steps = forms.CharField(label="Étapes (une par ligne)", max_length=2500, widget=forms.Textarea(attrs={"rows": 4, "placeholder": "Relire le document\n@resume\nValider la publication"}))

    def clean_steps(self):
        lines = [line.strip() for line in self.cleaned_data["steps"].splitlines() if line.strip()]
        if not 1 <= len(lines) <= 12 or any(len(line) > 160 for line in lines):
            raise forms.ValidationError("De 1 à 12 étapes, chacune de 160 caractères maximum.")
        return [{"kind": "ai" if line == "@resume" else "manual", "label": "Générer un résumé IA" if line == "@resume" else line} for line in lines]


class RunForm(OwnedDocumentForm):
    workflow = forms.ModelChoiceField(label="Workflow", queryset=Workflow.objects.none())

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, user=user, **kwargs)
        self.fields["workflow"].queryset = Workflow.objects.filter(owner=user).order_by("name")


class AnalysisForm(OwnedDocumentForm):
    task = forms.ChoiceField(label="Analyse", choices=DocumentAnalysis.TASKS)
    source_version = forms.ChoiceField(label="Version", choices=[("original", "Originale"), ("ai", "IA améliorée")])
    question = forms.CharField(label="Question (si sélectionnée)", required=False, max_length=500, widget=forms.Textarea(attrs={"rows": 2}))

    def clean(self):
        data = super().clean()
        if data.get("task") == "question" and not data.get("question"):
            self.add_error("question", "Saisissez une question.")
        if data.get("source_version") == "ai" and data.get("document") and not data["document"].ai_html:
            self.add_error("source_version", "Ce document n'a pas de version IA.")
        return data


class CourseForm(forms.Form):
    title = forms.CharField(label="Titre de la formation", max_length=150)
    lesson = forms.CharField(label="Contenu du cours", max_length=30000, widget=forms.Textarea(attrs={"rows": 8}))
    questions = forms.CharField(label="QCM (une question par ligne)", max_length=12000, widget=forms.Textarea(attrs={"rows": 5, "placeholder": "Question | Réponse A | Réponse B | Réponse C | Réponse D | 2"}))

    def clean_questions(self):
        questions = []
        for line in self.cleaned_data["questions"].splitlines():
            if not line.strip():
                continue
            parts = [p.strip() for p in line.split("|")]
            if len(parts) != 6 or not all(parts) or parts[-1] not in {"1", "2", "3", "4"} or len(set(parts[1:5])) != 4 or any(len(p) > 500 for p in parts):
                raise forms.ValidationError("Format : question | A | B | C | D | numéro de la bonne réponse (1-4), options distinctes.")
            questions.append({"text": parts[0], "options": parts[1:5], "correct": int(parts[-1]) - 1})
        if not 1 <= len(questions) <= 25:
            raise forms.ValidationError("Ajoutez entre 1 et 25 questions.")
        return questions
