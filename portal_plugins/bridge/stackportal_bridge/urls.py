from django.urls import path
from django.views.generic import RedirectView

from . import views

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="home"), name="index"),
    path("atelier/", views.index, name="atelier"),
    path("lot/<uuid:pk>/", views.batch, name="batch"),
    path("document/<uuid:pk>/", views.document, name="document"),
    path("document/<uuid:pk>/apercu/", views.preview, name="preview"),
    path("document/<uuid:pk>/supprimer/", views.delete, name="delete"),
]
