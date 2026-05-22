from django.core.management.base import BaseCommand

from praccel.trial.log_converter import convert_error_log_to_excel


class Command(BaseCommand):
    help = "Convert error logs to Excel"

    def add_arguments(self, parser):
        # Optional arguments for log file path and output directory
        parser.add_argument("--log-path", type=str, help="Path to the log file")
        parser.add_argument(
            "--output-dir", type=str, help="Directory to save Excel file"
        )

    def handle(self, *args, **options):
        # Get optional arguments
        log_path = options.get("log_path")
        output_dir = options.get("output_dir")

        # Convert logs
        excel_file = convert_error_log_to_excel(
            log_file_path=log_path, output_dir=output_dir
        )

        if excel_file:
            self.stdout.write(self.style.SUCCESS(f"Logs converted to: {excel_file}"))
        else:
            self.stdout.write(self.style.ERROR("Failed to convert logs"))
