"""
Middleware to exempt JWT-authenticated endpoints from CSRF verification.
"""

from django.utils.deprecation import MiddlewareMixin


class ExemptJWTAuthFromCSRF(MiddlewareMixin):
    """
    Exempts JWT Bearer token requests from CSRF checks.
    Must be placed BEFORE CsrfViewMiddleware in MIDDLEWARE setting.
    
    NOTE: WebSocket connections (e.g., /ws/classroom-audio/) are routed via
    Channels' ProtocolTypeRouter (ASGI layer) and bypass Django's HTTP middleware
    stack entirely, so CSRF exemptions don't apply to them.
    """
    
    EXEMPT_PATHS = [
        '/api/v2/assignments/',
        '/api/quiz/',
        '/api/get_quiz/',
    ]
    
    def process_request(self, request):
        auth_header = request.META.get('HTTP_AUTHORIZATION', '')
        
        if auth_header.startswith('Bearer '):
            for exempt_path in self.EXEMPT_PATHS:
                if request.path.startswith(exempt_path):
                    request._dont_enforce_csrf_checks = True
                    return None
        
        return None
