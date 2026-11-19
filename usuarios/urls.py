from django.urls import path
from . import views

urlpatterns = [
    path("", views.iniciar_sesion, name="login"),
    path("logout/", views.cerrar_sesion, name="logout"),
    path("usuarios/", views.lista_usuarios, name="lista_usuarios"),
    path("usuarios/registrar/", views.registrar_usuario, name="registrar_usuario"),
    path("usuarios/editar/<int:pk>/", views.editar_usuario, name="editar_usuario"),
]
