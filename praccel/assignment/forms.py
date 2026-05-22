from datetime import datetime

from django import forms

from praccel.users.models import Teacher


class TeacherTimeFrameForm(forms.Form):
    teacher_username = forms.CharField(label="Teacher Username", required=True)
    start_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}), required=True
    )
    end_date = forms.DateField(
        widget=forms.DateInput(attrs={"type": "date"}), required=True
    )
    PAUSE_CHOICES = [
        ("", "--"),
        ("paused", "Paused"),
        ("unpaused", "Unpaused"),
    ]
    actual_class = forms.CharField(label="Actual Class", required=False)

    paused_status = forms.ChoiceField(
        label="Student Status",
        choices=PAUSE_CHOICES,
        required=False,
        initial="",
    )
    all_submitted = forms.BooleanField(
        label="Show only students who submitted all assignments",
        required=False,
        initial=False,
    )

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")

        if start_date and end_date:
            # Make sure we're comparing date objects
            if isinstance(start_date, str):
                try:
                    # Try different format options
                    for fmt in ["%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y"]:
                        try:
                            start_date = datetime.strptime(start_date, fmt).date()
                            break
                        except ValueError:
                            continue
                except Exception:
                    raise forms.ValidationError("Invalid start date format.")

            if isinstance(end_date, str):
                try:
                    # Try different format options
                    for fmt in ["%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y"]:
                        try:
                            end_date = datetime.strptime(end_date, fmt).date()
                            break
                        except ValueError:
                            continue
                except Exception:
                    raise forms.ValidationError("Invalid end date format.")

            if start_date > end_date:
                raise forms.ValidationError(
                    {
                        "start_date": "Start date cannot be after end date.",
                        "end_date": "End date cannot be before start date.",
                    }
                )

        return cleaned_data


class StudentTimeFrameForm(forms.Form):
    student_username = forms.CharField(
        label="Student Username",
        max_length=100,
        required=True,
        widget=forms.TextInput(attrs={"class": "form-control"}),
    )

    start_date = forms.DateField(
        label="Start Date",
        required=True,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )

    end_date = forms.DateField(
        label="End Date",
        required=True,
        widget=forms.DateInput(attrs={"type": "date", "class": "form-control"}),
    )

    ASSIGNMENT_TYPE_CHOICES = (
        ("", "All Types"),
        ("textbook", "Textbook"),
        ("passage", "Passage"),
    )

    assignment_type = forms.ChoiceField(
        label="Assignment Type",
        required=False,
        choices=ASSIGNMENT_TYPE_CHOICES,
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    SUBMITTED_CHOICES = (
        ("", "All"),
        ("submitted", "Submitted"),
        ("not_submitted", "Not Submitted"),
    )

    is_submitted = forms.ChoiceField(
        label="Submission Status",
        required=False,
        choices=SUBMITTED_CHOICES,
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")

        if start_date and end_date:
            # Make sure we're comparing date objects
            if isinstance(start_date, str):
                try:
                    # Try different format options
                    for fmt in ["%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y"]:
                        try:
                            start_date = datetime.strptime(start_date, fmt).date()
                            break
                        except ValueError:
                            continue
                except Exception:
                    raise forms.ValidationError("Invalid start date format.")

            if isinstance(end_date, str):
                try:
                    # Try different format options
                    for fmt in ["%Y-%m-%d", "%d-%m-%Y", "%m/%d/%Y", "%d/%m/%Y"]:
                        try:
                            end_date = datetime.strptime(end_date, fmt).date()
                            break
                        except ValueError:
                            continue
                except Exception:
                    raise forms.ValidationError("Invalid end date format.")

            if start_date > end_date:
                raise forms.ValidationError(
                    {
                        "start_date": "Start date cannot be after end date.",
                        "end_date": "End date cannot be before start date.",
                    }
                )

        return cleaned_data
