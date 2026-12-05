from django import forms

from .models import SiteBanner


class SiteBannerForm(forms.ModelForm):
    class Meta:
        model = SiteBanner
        fields = ["message", "banner_type"]
        labels = {"banner_type": "Banner style"}
