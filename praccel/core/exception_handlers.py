from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler


def exception_handler(exc, context):
    """
    Custom exception handler for DRF that outputs a consistent JSON format.
    """
    # Call REST framework's default exception handler first
    response = drf_exception_handler(exc, context)

    # If the exception is not handled by DRF, it's an unhandled server error
    if response is None:
        # You can log the error here if you want
        # logger.error(f"Unhandled exception: {exc}")

        # Return a generic 500 server error response
        return Response(
            {
                "status": "failure",
                "message": "A server error occurred.",
                "data": [],
                "errors": ["Internal Server Error"],
            },
            status=500,
        )

    # Now, format the handled DRF exception into your custom structure

    # Start with your desired base structure
    custom_response_data = {
        "status": "failure",
        "message": "An error occurred",  # We'll try to make this more specific
        "data": [],
        "errors": [],
    }

    # Determine a more specific message based on status code
    if 400 <= response.status_code < 500:
        custom_response_data["message"] = "Client Error"
        if response.status_code == 400:
            custom_response_data["message"] = "Validation Error"
        elif response.status_code == 401:
            custom_response_data["message"] = "Authentication Error"
        elif response.status_code == 403:
            custom_response_data["message"] = "Permission Denied"
        elif response.status_code == 404:
            custom_response_data["message"] = "Not Found"

    elif response.status_code >= 500:
        custom_response_data["message"] = "Server Error"

    # Format the errors into a simple list of strings
    if isinstance(response.data, dict):
        # Handle dictionary errors (most common case)
        # Such as {'field': ['error msg'], 'detail': 'auth failed'}
        for key, value in response.data.items():
            if isinstance(value, list):
                # Format field errors like "field : error message"
                error_message = f"{key}: {value[0]}"
            else:
                # Format detail errors
                error_message = str(value)
            custom_response_data["errors"].append(error_message)
    elif isinstance(response.data, list):
        # Handle list of errors
        custom_response_data["errors"] = response.data

    # Set the custom data on the response
    response.data = custom_response_data

    # The original return was "resp", which is a typo. It should be "response".
    return response
