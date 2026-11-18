from django.urls import path
from . import views

urlpatterns = [
    path("", views.lista_reparaciones, name="lista_reparaciones"),
    path("registrar/", views.registrar_reparacion, name="registrar_reparacion"),
    path("editar/<int:pk>/", views.editar_reparacion, name="editar_reparacion"),
    path("eliminar/<int:pk>/", views.eliminar_reparacion, name="eliminar_reparacion"),
    path("ingresar/<int:pk>/", views.ingresar_reparacion, name="ingresar_reparacion"),
    path("buscar-cliente/", views.buscar_cliente, name="buscar_cliente_reparacion"),
    path("buscar-vehiculo/", views.buscar_vehiculo, name="buscar_vehiculo_reparacion"),
    path(
        "crear-cliente-rapido/",
        views.crear_cliente_rapido,
        name="crear_cliente_rapido_reparacion",
    ),
    path(
        "crear-vehiculo-rapido/",
        views.crear_vehiculo_rapido,
        name="crear_vehiculo_rapido_reparacion",
    ),
]
