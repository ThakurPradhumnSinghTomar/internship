from rest_framework.renderers import JSONRenderer


class ApiRenderer(JSONRenderer):
    media_type = "application/json"
    format = "json"

    def render(self, data, accepted_media_type=None, renderer_context=None):

        # Check if the response is already a formatted failure response from the exception handler.
        # This part of your original logic is good and is preserved.
        if isinstance(data, dict) and data.get("status") == "failure":
            final_response = data
        else:
            # Handle all successful responses.
            message = ""
            payload = (
                data  # By default, assume the entire response is the data payload.
            )

            if isinstance(data, dict):
                #
                # This is the new logic that fixes the double-wrapping:
                #
                # 1. Check for our custom structured payload first.
                if "data" in data and "message" in data:
                    payload = data.get("data")
                    message = data.get("message")
                # 2. If not, check for DRF's default "detail" key.
                elif "detail" in data:
                    message = data.pop("detail")
                    # The rest of the dictionary is the payload.
                    payload = data

            final_response = {
                "status": "success",
                "message": message,
                "errors": [],
                "data": payload,
            }

        # Call the parent renderer with the final, correctly structured response.
        return super().render(final_response, accepted_media_type, renderer_context)
