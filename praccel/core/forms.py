from captcha.fields import ReCaptchaField
from django import forms


class ContactForm(forms.Form):
    name = forms.CharField(
        max_length=30,
        widget=forms.TextInput(
            attrs={
                "class": "form-control valid",
                "name": "name",
                "id": "name",
                "type": "text",
                "onfocus": 'this.placeholder = ""',
                "onblur": 'this.placeholder = "Enter your name"',
                "placeholder": "Enter your name",
            }
        ),
    )
    email = forms.EmailField(
        required=False,
        widget=forms.EmailInput(
            attrs={
                "class": "form-control valid",
                "name": "email",
                "id": "email",
                "type": "email",
                "onfocus": 'this.placeholder = ""',
                "onblur": 'this.placeholder = "Enter email address"',
                "placeholder": "Email",
            }
        ),
    )
    mobile = forms.CharField(
        required=False,
        max_length=50,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "name": "subject",
                "id": "subject",
                "type": "text",
                "onfocus": 'this.placeholder = ""',
                "onblur": 'this.placeholder = "Mobile"',
                "placeholder": "Mobile",
            }
        ),
    )
    content = forms.CharField(
        required=True,
        widget=forms.Textarea(
            attrs={
                "class": "form-control w-100",
                "name": "message",
                "id": "message",
                "cols": "30",
                "rows": "9",
                "onfocus": 'this.placeholder = ""',
                "onblur": 'this.placeholder = "Enter Message"',
                "placeholder": "Enter Message",
            }
        ),
    )
    captcha = ReCaptchaField()
