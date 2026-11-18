from django import forms

from clientes.models import Cliente
from vehiculos.models import Vehiculo
from reparaciones.models import Reparacion
from .models import Presupuesto


class PresupuestoForm(forms.ModelForm):

    reparacion = forms.ModelChoiceField(
        queryset=Reparacion.objects.select_related(
            "vehiculo__cliente",
            "vehiculo__modelo",
        ).order_by("-id_reparacion"),
        required=False,
        empty_label="Sin reparación asociada",
        widget=forms.Select(
            attrs={
                "class": "campo-formulario",
                "id": "id_reparacion",
            }
        ),
        label="Reparación",
    )

    cliente = forms.ModelChoiceField(
        queryset=Cliente.objects.all(),
        required=False,
        widget=forms.HiddenInput(attrs={"id": "id_cliente"}),
        label="Cliente",
    )

    vehiculo = forms.ModelChoiceField(
        queryset=Vehiculo.objects.select_related(
            "cliente",
            "modelo",
        ).all(),
        required=False,
        widget=forms.HiddenInput(attrs={"id": "id_vehiculo"}),
        label="Vehículo",
    )

    mano_obra = forms.IntegerField(
        min_value=0,
        initial=0,
        widget=forms.NumberInput(
            attrs={
                "class": "campo-formulario",
                "placeholder": "Mano de obra / costos adicionales",
                "id": "id_mano_obra",
            }
        ),
        label="Mano de obra / costos adicionales",
    )

    observacion = forms.CharField(
        required=False,
        widget=forms.Textarea(
            attrs={
                "class": "campo-formulario",
                "rows": 3,
                "placeholder": "Observaciones adicionales...",
            }
        ),
        label="Observaciones",
    )

    class Meta:
        model = Presupuesto
        fields = [
            "reparacion",
            "cliente",
            "vehiculo",
            "mano_obra",
            "observacion",
        ]

    def clean(self):
        cleaned_data = super().clean()

        reparacion = cleaned_data.get("reparacion")
        cliente = cleaned_data.get("cliente")
        vehiculo = cleaned_data.get("vehiculo")

        if reparacion:
            cleaned_data["cliente"] = reparacion.vehiculo.cliente
            cleaned_data["vehiculo"] = reparacion.vehiculo

        else:
            if not cliente:
                self.add_error(
                    "cliente",
                    "Seleccioná un cliente.",
                )

            if not vehiculo:
                self.add_error(
                    "vehiculo",
                    "Seleccioná un vehículo.",
                )

            elif cliente and vehiculo.cliente_id != cliente.pk:
                self.add_error(
                    "vehiculo",
                    "El vehículo seleccionado no pertenece al cliente.",
                )

        return cleaned_data
