from django.urls import path
from . import views

urlpatterns = [
    path("", views.lista_presupuestos, name="lista_presupuestos"),
    path("registrar/", views.registrar_presupuesto, name="registrar_presupuesto"),
    path("editar/<int:pk>/", views.editar_presupuesto, name="editar_presupuesto"),
    path("eliminar/<int:pk>/", views.eliminar_presupuesto, name="eliminar_presupuesto"),
    path("imprimir/<int:pk>/", views.imprimir_presupuesto, name="imprimir_presupuesto"),
    path("pdf/<int:pk>/", views.pdf_presupuesto, name="pdf_presupuesto"),
    # Búsqueda y registro rápido de clientes y vehículos
    path(
        "buscar-cliente/",
        views.buscar_cliente_presupuesto,
        name="buscar_cliente_presupuesto",
    ),
    path(
        "buscar-vehiculo/",
        views.buscar_vehiculo_presupuesto,
        name="buscar_vehiculo_presupuesto",
    ),
    path(
        "crear-cliente-rapido/",
        views.crear_cliente_rapido_presupuesto,
        name="crear_cliente_rapido_presupuesto",
    ),
    path(
        "crear-vehiculo-rapido/",
        views.crear_vehiculo_rapido_presupuesto,
        name="crear_vehiculo_rapido_presupuesto",
    ),
]
