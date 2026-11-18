from django import forms
from django.db import models

from .models import Turno
from vehiculos.models import Vehiculo
from reparaciones.models import Reparacion


class ReparacionChoiceField(forms.ModelChoiceField):

    def label_from_instance(self, obj):
        vehiculo = obj.vehiculo

        return (
            f"{vehiculo.cliente} - "
            f"{vehiculo.matricula} - "
            f"{vehiculo.modelo} - "
            f"Reparación {obj.id_reparacion}"
        )


class TurnoForm(forms.ModelForm):

    cliente_id = forms.IntegerField(required=True, widget=forms.HiddenInput())

    vehiculo = forms.ModelChoiceField(
        queryset=Vehiculo.objects.none(),
        required=True,
        label="Vehículo",
        widget=forms.HiddenInput(),
    )

    reparacion = ReparacionChoiceField(
        queryset=Reparacion.objects.none(),
        label="Reparación (opcional)",
        required=False,
        widget=forms.Select(attrs={"class": "campo-formulario"}),
    )

    class Meta:
        model = Turno
        fields = [
            "cliente_id",
            "vehiculo",
            "reparacion",
            "fecha",
            "hora",
            "comentarios",
        ]

        labels = {
            "fecha": "Fecha del turno",
            "hora": "Hora del turno",
            "comentarios": "Comentarios",
        }

        widgets = {
            "fecha": forms.DateInput(
                attrs={"class": "campo-formulario", "type": "date"}
            ),
            "hora": forms.TimeInput(
                attrs={"class": "campo-formulario", "type": "time"}
            ),
            "comentarios": forms.Textarea(
                attrs={
                    "class": "campo-formulario",
                    "placeholder": "Ingrese algún comentario (opcional)",
                    "rows": 3,
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        reparaciones = Reparacion.objects.select_related(
            "vehiculo__cliente", "vehiculo__modelo__marca"
        )

        if self.instance.pk:
            reparaciones = reparaciones.filter(
                models.Q(turno__isnull=True) | models.Q(turno=self.instance)
            )
        else:
            reparaciones = reparaciones.filter(turno__isnull=True)

        if self.is_bound:
            cliente_id = self.data.get("cliente_id")
            vehiculo_id = self.data.get("vehiculo")

            if cliente_id:
                self.fields["vehiculo"].queryset = Vehiculo.objects.filter(
                    cliente_id=cliente_id
                ).select_related("cliente", "modelo__marca")

            if cliente_id and vehiculo_id:
                reparaciones = reparaciones.filter(
                    vehiculo_id=vehiculo_id, vehiculo__cliente_id=cliente_id
                )

        elif self.instance.pk:
            self.fields["cliente_id"].initial = self.instance.cliente_id

            self.fields["vehiculo"].queryset = Vehiculo.objects.filter(
                cliente_id=self.instance.cliente_id
            ).select_related("cliente", "modelo__marca")

            reparaciones = reparaciones.filter(vehiculo_id=self.instance.vehiculo_id)

        else:
            vehiculo_id = self.initial.get("vehiculo")
            cliente_id = self.initial.get("cliente_id")

            if cliente_id:
                self.fields["vehiculo"].queryset = Vehiculo.objects.filter(
                    cliente_id=cliente_id
                ).select_related("cliente", "modelo__marca")

            if vehiculo_id:
                reparaciones = reparaciones.filter(vehiculo_id=vehiculo_id)

        self.fields["reparacion"].queryset = reparaciones

    def clean(self):
        cleaned_data = super().clean()

        cliente_id = cleaned_data.get("cliente_id")
        vehiculo = cleaned_data.get("vehiculo")
        reparacion = cleaned_data.get("reparacion")

        if cliente_id and vehiculo:
            if vehiculo.cliente_id != cliente_id:
                self.add_error(
                    "vehiculo", "El vehículo no pertenece al cliente seleccionado."
                )

        if reparacion and vehiculo:
            if reparacion.vehiculo_id != vehiculo.pk:
                self.add_error(
                    "reparacion",
                    "La reparación seleccionada no corresponde al vehículo.",
                )

        return cleaned_data

    def save(self, commit=True):
        turno = super().save(commit=False)
        turno.cliente_id = self.cleaned_data["cliente_id"]

        if commit:
            turno.save()
            self.save_m2m()

        return turno
