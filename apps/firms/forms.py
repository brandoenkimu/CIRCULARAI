from django import forms
from apps.accounts.models import AREAS, normalise_phone
from apps.marketplace.models import Material
from .models import Firm, Product


class FirmForm(forms.ModelForm):
    area = forms.ChoiceField(choices=[(a, a) for a in AREAS])
    materials = forms.ModelMultipleChoiceField(
        Material.objects.exclude(slug='general'),
        required=False,
        widget=forms.CheckboxSelectMultiple,
    )

    class Meta:
        model = Firm
        fields = ['name', 'area', 'phone', 'radius_km', 'about', 'materials', 'lat', 'lon']
        widgets = {'lat': forms.HiddenInput(), 'lon': forms.HiddenInput()}

    def clean_radius_km(self):
        r = self.cleaned_data['radius_km']
        if not 2 <= r <= 300:
            raise forms.ValidationError('Choose a service radius between 2 and 300 km.')
        return r

    def clean_phone(self):
        p = self.cleaned_data.get('phone', '')
        if p and not normalise_phone(p):
            raise forms.ValidationError('Enter a valid Kenyan phone number.')
        return normalise_phone(p) if p else ''

    def clean(self):
        d = super().clean()
        la, lo = d.get('lat'), d.get('lon')
        if la is None or lo is None:
            self.add_error(None, 'Place your firm on the map so nearby members can find you.')
        elif not (-5 <= la <= 6 and 33 <= lo <= 43):
            self.add_error(None, 'Location must be inside Kenya.')
        return d


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ['name', 'about', 'price', 'stock', 'weight_kg', 'made_from', 'photo', 'active']

    def clean_price(self):
        v = self.cleaned_data['price']
        if v < 1:
            raise forms.ValidationError('Price must be at least KES 1.')
        return v
