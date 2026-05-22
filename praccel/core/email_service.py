# praccel/core/services/email_service.py

from django.conf import settings
from django.core.mail import send_mail
from numpy import stack


class EmailService:
    """
    A reusable service for sending emails via Django's send_mail
    """

    @staticmethod
    def send_email(subject, body, to_email, from_email=None):
        """
        Send an email using Django's send_mail

        Args:
            subject (str): Email subject
            body (str): Email body text
            to_email (str or list): Recipient email address(es)
            from_email (str, optional): Sender email address. Defaults to settings.DEFAULT_FROM_EMAIL

        Returns:
            bool: True if email was sent successfully, False otherwise
        """
        if from_email is None:
            from_email = settings.DEFAULT_FROM_EMAIL

        if isinstance(to_email, str):
            to_email = [to_email]

        try:
            send_mail(
                subject,
                body,
                from_email,
                to_email,
                fail_silently=False,
            )
            return True
        except Exception as e:
            print(f"Error sending email: {str(e)}")
            return False

    @classmethod
    def send_contact_confirmation(cls, user_email):
        subject = "Thank you for contacting us"
        body = """
We have received your inquiry and will get back to you soon.

Thank you,
Admin,
Praccel - Read Aloud app,
www.praccel.com
Ph: 89516 21660
        """
        return cls.send_email(subject, body, user_email)

    @classmethod
    def send_contact_notification(cls, name, email, mobile, content):
        subject = "Contact Us - New Enquiry"
        body = f"Contact Details: \nName: {name}, \n"
        if email:
            body += f"Email: {email}, \n"
        if mobile:
            body += f"Mobile: {mobile}, \n"
        body += f"Content: {content}\n"

        return cls.send_email(subject, body, settings.DEFAULT_TO_EMAIL)

    @classmethod
    def send_low_content_alert(
        cls, teacher_email, student_name, standard_name, remaining_count
    ):
        subject = f"Low Content Alert - {student_name}"
        body = f"""
Attention Required: Low Reading Content

Student: {student_name}
Reading Standard: {standard_name}
Remaining content items: {remaining_count}

This student is running low on available reading content. Please consider adding more content
suitable for this student's reading level to ensure continued learning progress.

Thank you,
Praccel System
www.praccel.com
        """
        return cls.send_email(subject, body, teacher_email)

    @classmethod
    def send_admin_alert_email(cls, suspicious_activity_report, subject_extra=""):
        """Format and send the email. Report is a list of dicts."""
        if not suspicious_activity_report:
            return

        subject = f"🚨 Daily Multi-IP Login Alert {subject_extra}"
        lines = [
            f"{len(suspicious_activity_report)} user(s) detected with multiple IPs in the last 24 hrs",
            "",
            "Summary (User | Distinct IPs | Device rows):",
        ]

        for report in suspicious_activity_report:
            lines.append(
                f"- {report['username']:20} | {report['distinct_ip_count']:>2} IPs | {report['device_rows_count']} devices"
            )

        lines.append("\nDetailed information (top 5 recent device entries per user):\n")

        for report in suspicious_activity_report:
            lines.append(f"User: {report['username']}")
            lines.append(f"Distinct IPs: {', '.join(report['distinct_ips'])}")
            lines.append("Recent device entries (IP — last_seen — user_agent):")
            for row in report["device_rows"][:5]:
                last_seen_str = row["last_seen"].strftime("%Y-%m-%d %H:%M:%S")
                ua = row["user_agent"] or "—"
                ip = row["ip"] or "—"
                lines.append(f"  • {ip} — {last_seen_str} — {ua}")
            lines.append("...")
            lines.append("")

        message_body = "\n".join(lines)

        # Handle ADMINS
        admin_emails = []
        if isinstance(settings.ADMINS, (list, tuple)):
            for item in settings.ADMINS:
                if isinstance(item, (list, tuple)) and len(item) == 2:
                    admin_emails.append(item[1])
                elif isinstance(item, str):
                    admin_emails.append(item)

        if not admin_emails:
            print("WARNING: No admin emails configured in settings.ADMINS")
            return

        cls.send_email(subject, message_body, admin_emails)
        print(f"Sent multi-IP alert to {', '.join(admin_emails)}")

    @classmethod
    def send_assignement_creation_failed_alert(
        cls,
        teacher,
        school_branch,
        assignment_summary,
        number_of_unassigned_students,
        unassigned_students_details,
    ):
        """
        Send an alert to the admin when assignment creation fails for some students.

        Args:
            school_branch (str): Name of the school branch
            assignment_summary (list of dict): List of assignment summaries with standard, section, status, reason
            number_of_unassigned_students (int): Number of students for whom assignment failed
            unassigned_students_details (list of dict): Each dict contains student info (student_username, standard, section, reason)

        Returns:
            bool: True if email sent successfully, False otherwise
        """
        # Format assignment summary nicely
        summary_lines = []
        for a in assignment_summary:
            summary_lines.append(
                f"Standard: {a.get('standard', '—')}, "
                f"Section: {a.get('section', '—')}, "
                f"Status: {a.get('status', '—')}, "
                f"Reason: {a.get('reason', '—')}"
            )

        subject = f"⚠️ Assignment Creation Failed - {school_branch}"
        lines = [
            f"School Branch: {school_branch}",
            "",
            f"Teacher: {teacher}",
            "",
            "Assignment Summary:",
            *summary_lines,
            "",
            f"Number of students not assigned: {number_of_unassigned_students}",
            "",
            "The following students could not be assigned due to errors:",
            "",
        ]

        for i, student in enumerate(unassigned_students_details, start=1):
            username = student.get("student_username", "—")
            standard = student.get("standard", "—")
            section = student.get("section", "—")
            reason = student.get("reason", "—")
            lines.append(f"{i}. {username} (Standard {standard}, Section {section})")
            lines.append(f"   Reason: {reason}")
            lines.append("")  # spacing between students

        lines.append("Please review the issues and take necessary actions.")
        lines.append("")
        lines.append("Thank you,")
        lines.append("Praccel System")
        lines.append("www.praccel.com")

        message_body = "\n".join(lines)

        # Collect admin emails
        admin_emails = []
        if isinstance(settings.ADMINS, (list, tuple)):
            for item in settings.ADMINS:
                if isinstance(item, (list, tuple)) and len(item) == 2:
                    admin_emails.append(item[1])
                elif isinstance(item, str):
                    admin_emails.append(item)

        if not admin_emails:
            print("WARNING: No admin emails configured in settings.ADMINS")
            return False

        return cls.send_email(subject, message_body, admin_emails)

    @classmethod
    def send_individual_assignment_creation_failed_alert(
        cls,
        teacher,
        school_branch,
        student_username,
        error_message,
    ):
        """
        Send an alert to the admin when individual assignment creation fails for a student.

        Args:
            teacher (str): Name or username of the teacher
            school_branch (str): Name of the school branch
            student_username (str): Username or name of the student for whom creation failed
            error_message (str): Description of the error that occurred

        Returns:
            bool: True if email sent successfully, False otherwise
        """
        subject = f"⚠️ Individual Assignment Creation Failed - {school_branch}"

        lines = [
            f"School Branch: {school_branch}",
            "",
            f"Teacher: {teacher}",
            f"Student: {student_username}",
            "",
            "Error Details:",
            f"{error_message}",
            "",
            "Please review the issue and take necessary actions.",
            "",
            "Thank you,",
            "Praccel System",
            "www.praccel.com",
        ]

        message_body = "\n".join(lines)

        # Collect admin emails
        admin_emails = []
        if isinstance(settings.ADMINS, (list, tuple)):
            for item in settings.ADMINS:
                if isinstance(item, (list, tuple)) and len(item) == 2:
                    admin_emails.append(item[1])
                elif isinstance(item, str):
                    admin_emails.append(item)

        if not admin_emails:
            print("WARNING: No admin emails configured in settings.ADMINS")
            return False

        return cls.send_email(subject, message_body, admin_emails)
