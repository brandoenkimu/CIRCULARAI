from django import forms
from .models import Listing, Material
from apps.accounts.models import AREAS


class ListingForm(forms.ModelForm):
    area = forms.ChoiceField(choices=[(a, a) for a in AREAS])

    class Meta:
        model = Listing
        fields = ['material', 'kg', 'quality', 'area', 'lat', 'lon', 'note', 'photo']
        widgets = {
            'lat': forms.HiddenInput(),
            'lon': forms.HiddenInput(),
            'quality': forms.NumberInput(
                attrs={'type': 'range', 'min': 0.3, 'max': 1, 'step': 0.05}
            ),
        }

    def clean_kg(self):
        kg = self.cleaned_data['kg']
        if kg <= 0 or kg > 50000:
            raise forms.ValidationError('Enter a weight between 0.1 and 50,000 kg.')
        return kg

    def clean_photo(self):
        f = self.cleaned_data.get('photo')
        if f and f.size > 5 * 1024 * 1024:
            raise forms.ValidationError('Photo must be under 5 MB.')
        return f
