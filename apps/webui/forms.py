"""Forms for server-rendered wiki page actions."""

from django import forms
from django.utils.translation import gettext_lazy as _


class EditPageForm(forms.Form):
    """Validate the main-slot text and optimistic revision marker."""

    main = forms.CharField(
        label=_("Page content"),
        required=False,
        strip=False,
        widget=forms.Textarea(
            attrs={
                "rows": 24,
                "class": "textarea textarea--source",
                "spellcheck": "true",
                "autocomplete": "off",
            }
        ),
    )
    base_revid = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    comment = forms.CharField(
        label=_("Edit summary"),
        required=False,
        max_length=500,
        widget=forms.TextInput(
            attrs={
                "class": "input",
                "placeholder": _("What did you change?"),
                "maxlength": 500,
            }
        ),
    )


class UploadFileForm(forms.Form):
    """Upload one file and optionally choose its File-namespace title."""

    file = forms.FileField(
        label=_("File"),
        widget=forms.ClearableFileInput(attrs={"class": "input"}),
    )
    title = forms.CharField(
        label=_("File name"),
        required=False,
        max_length=255,
        widget=forms.TextInput(attrs={"class": "input"}),
    )
    comment = forms.CharField(
        label=_("Comment"),
        required=False,
        max_length=500,
        widget=forms.TextInput(attrs={"class": "input"}),
    )


class LoginForm(forms.Form):
    """Collect the credentials for the browser sign-in page."""

    username = forms.CharField(
        label=_("Username"),
        max_length=150,
        widget=forms.TextInput(attrs={"class": "input", "autocomplete": "username"}),
    )
    password = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "current-password"}),
    )
    next = forms.CharField(required=False, widget=forms.HiddenInput)


class RegisterForm(forms.Form):
    """Collect the fields needed to create an account."""

    username = forms.CharField(
        label=_("Username"),
        max_length=150,
        widget=forms.TextInput(attrs={"class": "input", "autocomplete": "username"}),
    )
    email = forms.EmailField(
        label=_("Email (optional)"),
        required=False,
        widget=forms.EmailInput(attrs={"class": "input", "autocomplete": "email"}),
    )
    password = forms.CharField(
        label=_("Password"),
        strip=False,
        widget=forms.PasswordInput(attrs={"class": "input", "autocomplete": "new-password"}),
    )
