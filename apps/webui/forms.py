"""Forms for server-rendered wiki page actions."""

from django import forms


class EditPageForm(forms.Form):
    """Validate the main-slot text and optimistic revision marker."""

    main = forms.CharField(
        label="Page content",
        required=False,
        strip=False,
        widget=forms.Textarea(attrs={"rows": 24, "cols": 90}),
    )
    base_revid = forms.IntegerField(min_value=0, widget=forms.HiddenInput)
    comment = forms.CharField(label="Edit summary", required=False, max_length=500)


class UploadFileForm(forms.Form):
    """Upload one file and optionally choose its File-namespace title."""

    file = forms.FileField(label="File")
    title = forms.CharField(label="File name", required=False, max_length=255)
    comment = forms.CharField(label="Comment", required=False, max_length=500)
