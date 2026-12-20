from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("collection/<uuid:pk>/", views.collection, name="collection"),
    path("collection/<uuid:pk>/supprimer/", views.delete_collection, name="delete_collection"),
    path("collection/<uuid:pk>/sources/<int:source_pk>/supprimer/", views.remove_source, name="remove_source"),
    path("resultat/<uuid:pk>/", views.result, name="result"),
]
