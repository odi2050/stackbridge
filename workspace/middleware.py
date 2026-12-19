class SecurityMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
    def __call__(self, request):
        response = self.get_response(request)
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        # Never persist dynamic responses, even anonymous login/SSO redirects.
        # WhiteNoise serves static assets before this middleware.
        response["Cache-Control"] = "no-store"
        return response


def oidc_admin_claims(claims, client_id):
    """Only realm groups/roles and roles issued for this specific OIDC client."""
    resource = claims.get("resource_access")
    client = resource.get(client_id) if isinstance(resource, dict) else None
    realm = claims.get("realm_access")
    values = (claims.get("groups"), claims.get("roles"),
              realm.get("roles") if isinstance(realm, dict) else None,
              client.get("roles") if isinstance(client, dict) else None)
    if not any(isinstance(value, list) for value in values):
        return []
    return sorted({item for value in values if isinstance(value, list)
                   for item in value if isinstance(item, str) and 0 < len(item) <= 255})


class AdministrationMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.user.is_authenticated:
            from services.settings import load
            config = load()
            oidc = request.session.get("verified_oidc", {})
            role = config.get("oidc_admin_role")
            is_oidc_admin = (
                config.get("oidc_enabled") and role
                and oidc.get("issuer") == config["oidc_issuer"].rstrip("/")
                and oidc.get("client") == config["oidc_client_id"]
                and role in oidc.get("roles", ())
            )
            if is_oidc_admin or request.user.has_perm("workspace.administer_stackbridge"):
                # Provider-derived access is confined to this verified session.
                request.user.is_staff = request.user.is_superuser = True
        return self.get_response(request)
