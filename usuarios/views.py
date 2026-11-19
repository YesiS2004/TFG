from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.models import User
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from .forms import UsuarioForm


def iniciar_sesion(request):
    if request.user.is_authenticated:
        return redirect("home")

    if request.method == "POST":
        usuario = request.POST.get("usuario")
        contraseña = request.POST.get("contraseña")

        usuario_autenticado = authenticate(
            request,
            username=usuario,
            password=contraseña,
        )

        if usuario_autenticado is not None:
            login(request, usuario_autenticado)
            return redirect("home")

        return render(
            request,
            "usuarios/login.html",
            {"error": "Usuario o contraseña incorrectos."},
        )

    return render(request, "usuarios/login.html")


@login_required
@require_POST
def cerrar_sesion(request):
    logout(request)
    return redirect("login")


@login_required
@permission_required("auth.view_user", raise_exception=True)
def lista_usuarios(request):
    usuarios = User.objects.prefetch_related("groups").order_by(
        "first_name",
        "last_name",
        "username",
    )

    return render(
        request,
        "usuarios/lista_usuarios.html",
        {"usuarios": usuarios},
    )


@login_required
@permission_required("auth.add_user", raise_exception=True)
def registrar_usuario(request):
    if request.method == "POST":
        form = UsuarioForm(request.POST)

        if form.is_valid():
            form.save()
            messages.success(request, "Usuario registrado con éxito.")
            return redirect("lista_usuarios")

    else:
        form = UsuarioForm()

    return render(
        request,
        "usuarios/formulario_usuario.html",
        {"form": form},
    )


@login_required
@permission_required("auth.change_user", raise_exception=True)
def editar_usuario(request, pk):
    usuario = get_object_or_404(User, pk=pk)

    if request.method == "POST":
        form = UsuarioForm(request.POST, instance=usuario)

        if form.is_valid():
            form.save()
            messages.success(request, "Usuario modificado con éxito.")
            return redirect("lista_usuarios")

    else:
        form = UsuarioForm(instance=usuario)

    return render(
        request,
        "usuarios/formulario_usuario.html",
        {
            "form": form,
            "usuario": usuario,
        },
    )
