from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("lot/<uuid:pk>/", views.batch, name="batch"),
    path("document/<uuid:pk>/", views.document, name="document"),
    path("document/<uuid:pk>/apercu/", views.preview, name="preview"),
    path("document/<uuid:pk>/supprimer/", views.delete, name="delete"),
]
