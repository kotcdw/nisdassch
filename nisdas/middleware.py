"""Content-Security-Policy header for every response Django sends.

Django serves only the JSON API, the admin site and uploaded files; the Vue
app is served separately. An API response or a downloaded file never needs
to run scripts, load styles or be framed, so those get the strictest policy.
That way a file someone uploads (an HTML or SVG "document", say) cannot run
script if it is opened straight from the server. The admin site gets a
policy that still lets its own scripts, styles and images load.
"""

API_POLICY = (
    "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
ADMIN_POLICY = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
    "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if 'Content-Security-Policy' not in response:
            admin = request.path.startswith('/admin/') or request.path.startswith('/static/admin/')
            response['Content-Security-Policy'] = ADMIN_POLICY if admin else API_POLICY
        return response
