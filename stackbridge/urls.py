from importlib import import_module

from django.conf import settings
from django.contrib import admin
from django.http import Http404
from django.urls import path
from workspace import pwa, views


def tool(module, handler=None, *, legacy=None, advanced=False):
    def dispatch(request, *args, **kwargs):
        if settings.STACKBRIDGE_LEGACY_TOOLS and legacy and module in settings.STACKBRIDGE_MODULES:
            legacy_module = "advanced_views" if advanced else "module_views"
            return getattr(import_module(f"workspace.{legacy_module}"), legacy)(request, *args, **kwargs)
        if not handler or module not in settings.STACKBRIDGE_MODULES:
            raise Http404
        return getattr(import_module(f"stackbridge_addons.{module}.views"), handler)(request, *args, **kwargs)
    return dispatch


urlpatterns = [
    path("", views.home, name="home"),
    path("manifest.webmanifest", pwa.manifest, name="pwa_manifest"),
    path("service-worker.js", pwa.service_worker, name="pwa_worker"),
    path("pwa/icon-<int:size>.png", pwa.icon, name="pwa_icon"),
    path("documents/", views.documents, name="documents"),
    path("documents/<uuid:key>/delete", views.delete_document, name="delete_document"),
    path("flow/", tool("flow", "index", legacy="flow"), name="stackflow"),
    path("flow/builder/", tool("flow", "builder", legacy="flow_builder"), name="stackflow_builder"),
    path("flow/builder/<int:pk>/", tool("flow", "builder", legacy="flow_builder"), name="stackflow_builder_edit"),
    path("flow/<int:pk>/step", tool("flow", "step", legacy="flow_step"), name="stackflow_step"),
    path("intelligence/", tool("ai", "index", legacy="ai"), name="stackai"),
    path("intelligence/rag/", tool("ai", legacy="rag_workspace", advanced=True), name="stackai_rag"),
    path("intelligence/rag/<int:pk>/", tool("ai", legacy="rag_result", advanced=True), name="stackai_rag_result"),
    path("collaboration/", tool("collab", "index", legacy="collab"), name="stackcollab"),
    path("collaboration/<uuid:key>/", tool("collab", legacy="collab_doc"), name="stackcollab_doc"),
    path("collaboration/<uuid:key>/editor/", tool("collab", legacy="draft_editor", advanced=True), name="stackcollab_editor"),
    path("collaboration/<uuid:key>/sync", tool("collab", legacy="draft_sync", advanced=True), name="stackcollab_sync"),
    path("learn/", tool("learn", "index", legacy="learn"), name="stacklearn"),
    path("learn/<int:pk>/", tool("learn", "detail", legacy="course_detail"), name="stacklearn_course"),
    path("history/", views.history, name="history"),
    path("auth/login", views.user_login, name="user_login"),
    path("auth/oidc/login", views.oidc_login, name="oidc_login"),
    path("auth/oidc/callback", views.oidc_callback, name="oidc_callback"),
    path("auth/logout", views.user_logout, name="user_logout"),
    path("admin", views.admin, name="admin"),
    path("admin/login", views.user_login, name="admin_login"),
    path("admin/logout", views.user_logout, name="admin_logout"),
    path("gestion/", admin.site.urls),
    path("brand/logo.png", views.brand_logo, name="brand_logo"),
    path("admin/brand", views.update_logo, name="update_logo"),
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
