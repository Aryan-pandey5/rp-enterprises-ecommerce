from django.conf import settings
import logging
from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status

logger = logging.getLogger(__name__)

def custom_exception_handler(exc, context):
    """
    Custom DRF exception handler ensuring all unhandled exceptions,
    database outages, and operational errors return structured JSON instead
    of HTML error pages.
    """
    response = exception_handler(exc, context)

    if response is None:
        logger.error(f"Unhandled exception in API request: {exc}", exc_info=True)
        exc_str = str(exc)
        exc_lower = exc_str.lower()

        if any(keyword in exc_lower for keyword in ['connection', 'tenant', 'database', 'operationalerror', 'server closed', 'psycopg2']):
            message = "Database service is temporarily unavailable. Please verify your database connection and try again."
            status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        else:
            message = "An unexpected server error occurred. Please try again."
            status_code = status.HTTP_500_INTERNAL_SERVER_ERROR

        return Response(
            {
                "error": message,
                "detail": exc_str if settings.DEBUG else message
            },
            status=status_code
        )

    return response
