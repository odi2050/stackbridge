from django.contrib import admin
from django.urls import path
from workspace import views

urlpatterns = [
    path("", views.home, name="home"),
    path("documents/", views.documents, name="documents"),
    path("documents/<uuid:key>/delete", views.delete_document, name="delete_document"),
    path("history/", views.history, name="history"),
    path("auth/login", views.user_login, name="user_login"),
    path("auth/oidc/login", views.oidc_login, name="oidc_login"),
    path("auth/oidc/callback", views.oidc_callback, name="oidc_callback"),
    path("auth/logout", views.user_logout, name="user_logout"),
    path("admin", views.admin, name="admin"),
    path("admin/login", views.user_login, name="admin_login"),
    path("admin/logout", views.user_logout, name="admin_logout"),
    path("gestion/", admin.site.urls),
    path("api/version", views.version_info),
    path("api/health", views.health),
    path("api/settings", views.public_settings),
    path("api/admin/settings", views.save_settings),
    path("api/admin/oidc/test", views.test_oidc),
    path("api/admin/password", views.change_admin_password),
    path("api/admin/models", views.available_models),
    path("api/admin/logs", views.admin_logs, name="admin_logs"),
    path("api/books", views.books),
    path("api/analyze", views.analyze),
    path("api/documents", views.document_list),
    path("api/preview/<uuid:key>", views.preview),
    path("api/ai/<uuid:key>", views.ai),
    path("api/ai/<uuid:key>/revise", views.revise_ai),
    path("api/download/<uuid:key>", views.download_document),
    path("api/import", views.publish),
]
