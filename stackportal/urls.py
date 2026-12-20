from django.conf import settings
from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import include, path

from . import views

admin.site.site_header = "Administration de StackPortal"

urlpatterns = [
    path("", views.start, name="portal-start"),
    path("portail/", views.home, name="portal-home"),
    path("preferences/", views.preferences, name="portal-preferences"),
    path("parametres/", views.configuration, name="portal-configuration"),
    path("activite/", views.jobs, name="portal-jobs"),
    path("activite/<uuid:pk>/", views.job_detail, name="portal-job"),
    path("connexion/", auth.LoginView.as_view(template_name="portal/login.html",
                                              redirect_authenticated_user=True), name="portal-login"),
    path("deconnexion/", auth.LogoutView.as_view(), name="portal-logout"),
    path("gestion/", admin.site.urls),
    *(path(prefix, include(routes)) for extension in settings.EXTENSIONS for prefix, routes in extension.MOUNTS),
    path("health/", views.health, name="portal-health"),
    *(path(f"apps/{slug}/", include((module.routes, slug), namespace=slug))
      for slug, module in settings.MODULES.items()),
]
