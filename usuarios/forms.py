from django import forms
from django.contrib.auth.models import User, Group
from django.contrib.auth.password_validation import validate_password


class UsuarioForm(forms.ModelForm):

    contraseña = forms.CharField(
        label="Contraseña",
        required=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "campo-formulario",
                "placeholder": "Ingrese una contraseña",
            }
        ),
    )

    rol = forms.ModelChoiceField(
        queryset=Group.objects.filter(name__in=["Encargado", "Secretaria", "Mecanico"]),
        label="Rol",
        empty_label="Seleccionar rol",
        widget=forms.Select(attrs={"class": "campo-formulario"}),
    )

    class Meta:
        model = User
        fields = [
            "username",
            "first_name",
            "last_name",
            "email",
            "is_active",
        ]

        labels = {
            "username": "Nombre de usuario",
            "first_name": "Nombre",
            "last_name": "Apellido",
            "email": "Correo electrónico",
            "is_active": "Usuario activo",
        }

        widgets = {
            "username": forms.TextInput(attrs={"class": "campo-formulario"}),
            "first_name": forms.TextInput(attrs={"class": "campo-formulario"}),
            "last_name": forms.TextInput(attrs={"class": "campo-formulario"}),
            "email": forms.EmailInput(attrs={"class": "campo-formulario"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance.pk:
            grupo = self.instance.groups.filter(
                name__in=["Encargado", "Secretaria", "Mecanico"]
            ).first()

            if grupo:
                self.fields["rol"].initial = grupo
        else:
            self.fields["contraseña"].required = True

    def clean_contraseña(self):
        contraseña = self.cleaned_data.get("contraseña")

        if contraseña:
            validate_password(contraseña, self.instance)

        return contraseña

    def save(self, commit=True):
        usuario = super().save(commit=False)

        contraseña = self.cleaned_data.get("contraseña")

        if contraseña:
            usuario.set_password(contraseña)

        if commit:
            usuario.save()
            usuario.groups.set([self.cleaned_data["rol"]])

        return usuario
