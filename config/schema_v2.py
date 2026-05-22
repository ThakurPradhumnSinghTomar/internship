# config/schema_v2.py

from drf_spectacular.generators import SchemaGenerator

from config.api_router_v2 import urlpatterns as v2_urlpatterns


class V2SchemaGenerator(SchemaGenerator):
    """
    Generate schema only for /api/v2/ endpoints
    """

    def get_schema(self, request=None, public=False):
        original_patterns = self.patterns
        self.patterns = v2_urlpatterns
        schema = super().get_schema(request, public)
        self.patterns = original_patterns
        return schema
