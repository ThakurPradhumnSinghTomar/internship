import json
import os
import re
from datetime import datetime

import pandas as pd


def convert_error_log_to_excel(log_file_path=None, output_dir=None):
    """
    Convert detailed JSON error log file to Excel spreadsheet

    Args:
        log_file_path (str, optional): Full path to the log file
        output_dir (str, optional): Directory to save the Excel file

    Returns:
        str: Path to the generated Excel file
    """
    import json
    import os
    import re
    from datetime import datetime

    import pandas as pd

    # Attempt to use Django settings for path
    try:
        from django.conf import settings

        base_dir = getattr(settings, "BASE_DIR", os.getcwd())
    except (ImportError, AttributeError):
        base_dir = os.getcwd()

    # Default log file path if not provided
    if log_file_path is None:
        log_file_path = os.path.join(base_dir, "error_logs", "audio_errors.log")

    # Default output directory
    if output_dir is None:
        output_dir = os.path.join(base_dir, "error_logs")

    # Ensure output directory exists
    os.makedirs(output_dir, exist_ok=True)

    # Prepare to collect log entries
    log_entries = []

    # Read and parse log file
    with open(log_file_path) as log_file:
        log_content = log_file.read()

    # Use regex to find complete JSON objects
    json_pattern = r"\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}"
    matches = re.findall(json_pattern, log_content)

    for match in matches:
        try:
            entry = json.loads(match)
            if "timestamp" in entry:
                dt = datetime.fromisoformat(entry["timestamp"])
                entry["date"] = dt.strftime("%d-%m-%Y")
                entry["time"] = dt.time().isoformat()
                del entry["timestamp"]
            log_entries.append(entry)
        except json.JSONDecodeError as e:
            print(f"Could not parse JSON: {match}")
            print(f"Error: {e}")
        except Exception as e:
            print(f"Unexpected error processing entry: {e}")

    if not log_entries:
        print("No log entries found.")
        return None

    df = pd.DataFrame(log_entries)

    # Reorder columns to have date first, then time
    column_order = ["date", "time"] + [
        col for col in df.columns if col not in ["date", "time"]
    ]
    df = df[column_order]

    excel_filename = "error_log.xlsx"
    excel_path = os.path.join(output_dir, excel_filename)

    try:
        df.to_excel(excel_path, index=False, engine="openpyxl")
        print(f"Excel file created: {excel_path}")
        return excel_path
    except Exception as e:
        print(f"Error creating Excel file: {e}")
        return None


# Convenience function for Django shell or command line
def convert_logs():
    """
    Quickly convert logs to Excel
    """
    excel_file = convert_error_log_to_excel()
    if excel_file:
        print(f"Logs successfully converted to: {excel_file}")
    else:
        print("Failed to convert logs to Excel")


# If you want to run this as a script
if __name__ == "__main__":
    convert_logs()
