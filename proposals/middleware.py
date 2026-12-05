"""
Authentication and Session Cache Control Middleware
Ensures authenticated sessions and private pages are never cached by the browser,
preventing back-button exposure after logout.
"""
from django.utils.cache import add_never_cache_headers


class AuthCacheControlMiddleware:
    """
    Applies 'no-cache, no-store, must-revalidate' headers to all authenticated
    responses and logout responses so browser back-navigation requires re-authentication.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.user.is_authenticated or request.path.startswith('/logout/'):
            add_never_cache_headers(response)
        return response
