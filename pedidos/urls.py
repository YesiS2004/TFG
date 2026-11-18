from django.urls import path
from . import views

urlpatterns = [
    path("", views.lista_pedidos, name="lista_pedidos"),
    path("registrar/", views.registrar_pedido, name="registrar_pedido"),
    path("editar/<int:pk>/", views.editar_pedido, name="editar_pedido"),
    path("eliminar/<int:pk>/", views.eliminar_pedido, name="eliminar_pedido"),
    path(
        "avanzar-estado/<int:pk>/",
        views.avanzar_estado_pedido,
        name="avanzar_estado_pedido",
    ),
    path(
        "actualizar-estado/<int:pk>/",
        views.actualizar_estado_pedido,
        name="actualizar_estado_pedido",
    ),
]
