from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("cours/<uuid:pk>/", views.course, name="course"),
    path("cours/<uuid:pk>/modifier/", views.edit, name="edit"),
    path("cours/<uuid:pk>/supprimer/", views.delete, name="delete"),
]
