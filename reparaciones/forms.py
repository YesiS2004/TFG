from django import forms

from .models import Reparacion
from vehiculos.models import Vehiculo


class ReparacionForm(forms.ModelForm):

    cliente_id = forms.IntegerField(required=True, widget=forms.HiddenInput())

    vehiculo = forms.ModelChoiceField(
        queryset=Vehiculo.objects.none(),
        required=True,
        label="Vehículo",
        widget=forms.HiddenInput(),
    )

    servicios_data = forms.CharField(required=False, widget=forms.HiddenInput())

    repuestos_data = forms.CharField(required=False, widget=forms.HiddenInput())

    class Meta:
        model = Reparacion
        fields = [
            "cliente_id",
            "vehiculo",
            "descripcion",
            "estado",
        ]

        labels = {
            "descripcion": "Descripción / observaciones",
            "estado": "Estado",
        }

        widgets = {
            "descripcion": forms.Textarea(
                attrs={
                    "class": "campo-formulario",
                    "placeholder": "Ingrese la descripción u observaciones del trabajo",
                    "rows": 4,
                }
            ),
            "estado": forms.Select(attrs={"class": "campo-formulario"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.is_bound:
            cliente_id = self.data.get("cliente_id")
            if cliente_id:
                self.fields["vehiculo"].queryset = Vehiculo.objects.filter(
                    cliente_id=cliente_id
                ).select_related("cliente", "modelo__marca")

        elif self.instance.pk:
            vehiculo = self.instance.vehiculo
            self.fields["cliente_id"].initial = vehiculo.cliente_id
            self.fields["vehiculo"].queryset = Vehiculo.objects.filter(
                cliente_id=vehiculo.cliente_id
            ).select_related("cliente", "modelo__marca")
