import json

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q

from .models import Pedido, DetallePedido
from .forms import PedidoForm
from repuestos.models import Repuesto
from django.utils import timezone
from django.views.decorators.http import require_POST

from django.contrib.auth.decorators import login_required, permission_required


@login_required
@permission_required("pedidos.view_pedido", raise_exception=True)
def lista_pedidos(request):
    busqueda = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "").strip()

    pedidos = (
        Pedido.objects.select_related("proveedor")
        .prefetch_related("detalles__repuesto")
        .all()
    )

    if busqueda:
        pedidos = pedidos.filter(
            Q(proveedor__nombre__icontains=busqueda)
            | Q(proveedor__apellido__icontains=busqueda)
            | Q(detalles__repuesto__nombre_pieza__icontains=busqueda)
        ).distinct()

    if estado:
        pedidos = pedidos.filter(estado=estado)

    paginador = Paginator(pedidos, 10)
    pagina = paginador.get_page(request.GET.get("page"))

    return render(
        request,
        "pedidos/lista_pedidos.html",
        {
            "pagina": pagina,
            "busqueda": busqueda,
            "estado_seleccionado": estado,
            "estados": Pedido.ESTADOS,
        },
    )


def leer_carrito(formulario):
    try:
        repuestos = json.loads(formulario.cleaned_data.get("repuestos_data") or "[]")
    except (json.JSONDecodeError, TypeError):
        raise ValueError("Los datos del carrito no son válidos.")

    if not isinstance(repuestos, list):
        raise ValueError("Los datos del carrito no son válidos.")

    cantidades = {}

    try:
        for item in repuestos:
            identificador = int(item["id"])
            cantidad = int(item["cantidad"])

            if cantidad < 1:
                raise ValueError()

            if identificador in cantidades:
                raise ValueError()

            cantidades[identificador] = cantidad

    except (ValueError, TypeError, KeyError):
        raise ValueError("Revisa los repuestos y las cantidades seleccionadas.")

    return cantidades


def guardar_pedido(formulario, pedido=None):
    cantidades = leer_carrito(formulario)

    with transaction.atomic():

        # Si el pedido anterior estaba recibido,
        # primero revertimos las cantidades de su inventario.
        if pedido and pedido.estado == "Recibido":

            detalles_anteriores = list(DetallePedido.objects.filter(pedido=pedido))

            for detalle in detalles_anteriores:
                repuesto = Repuesto.objects.select_for_update().get(
                    pk=detalle.repuesto_id
                )

                if repuesto.cantidad < detalle.cantidad:
                    raise ValueError(
                        f"No se puede modificar el pedido porque el stock "
                        f"de {repuesto.nombre_pieza} ya fue utilizado."
                    )

                repuesto.cantidad -= detalle.cantidad
                repuesto.save(update_fields=["cantidad"])

        # Buscar y bloquear los repuestos seleccionados.
        repuestos = {
            repuesto.pk: repuesto
            for repuesto in Repuesto.objects.select_for_update().filter(
                pk__in=cantidades.keys()
            )
        }

        if len(repuestos) != len(cantidades):
            raise ValueError("Uno o más repuestos seleccionados ya no existen.")

        # Guardar el pedido.
        pedido = formulario.save(commit=False)
        pedido.save()

        # Reemplazar los detalles anteriores.
        DetallePedido.objects.filter(pedido=pedido).delete()

        for identificador, cantidad in cantidades.items():

            repuesto = repuestos[identificador]

            DetallePedido.objects.create(
                pedido=pedido, repuesto=repuesto, cantidad=cantidad
            )

            # Sumar al inventario solamente si el pedido
            # se encuentra en estado Recibido.
            if pedido.estado == "Recibido":
                repuesto.cantidad += cantidad
                repuesto.save(update_fields=["cantidad"])

        return pedido


def datos_formulario(pedido=None, formulario=None):

    repuestos_disponibles = [
        {"id": r.pk, "nombre": r.nombre_pieza, "stock": r.cantidad}
        for r in Repuesto.objects.all().order_by("nombre_pieza")
    ]

    carrito_repuestos = []

    if formulario and formulario.is_bound:
        try:
            carrito_repuestos = json.loads(
                formulario.data.get("repuestos_data") or "[]"
            )
        except (json.JSONDecodeError, TypeError):
            pass

    elif pedido and pedido.pk:
        carrito_repuestos = [
            {
                "id": d.repuesto_id,
                "nombre": d.repuesto.nombre_pieza,
                "cantidad": d.cantidad,
            }
            for d in pedido.detalles.select_related("repuesto")
        ]

    return {
        "repuestos_disponibles": repuestos_disponibles,
        "carrito_repuestos": carrito_repuestos,
    }


@login_required
@permission_required("pedidos.add_pedido", raise_exception=True)
def registrar_pedido(request):

    if request.method == "POST":

        formulario = PedidoForm(request.POST)

        if formulario.is_valid():

            try:
                guardar_pedido(formulario)

                messages.success(request, "Pedido registrado con éxito.")

                return redirect("lista_pedidos")

            except ValueError as error:
                formulario.add_error(None, str(error))

    else:
        formulario = PedidoForm()

    contexto = datos_formulario(formulario=formulario)

    return render(
        request,
        "pedidos/registrar_pedido.html",
        {
            "formulario": formulario,
            **contexto,
        },
    )


@login_required
@permission_required("pedidos.change_pedido", raise_exception=True)
def editar_pedido(request, pk):

    pedido = get_object_or_404(Pedido, pk=pk)

    if request.method == "POST":

        formulario = PedidoForm(request.POST, instance=pedido)

        if formulario.is_valid():

            try:
                guardar_pedido(formulario, pedido)

                messages.success(request, "Modificación exitosa.")

                return redirect("lista_pedidos")

            except ValueError as error:
                formulario.add_error(None, str(error))

    else:
        formulario = PedidoForm(instance=pedido)

    contexto = datos_formulario(
        pedido=pedido, formulario=formulario if request.method == "POST" else None
    )

    return render(
        request,
        "pedidos/registrar_pedido.html",
        {
            "formulario": formulario,
            "pedido": pedido,
            **contexto,
        },
    )


@login_required
@permission_required("pedidos.delete_pedido", raise_exception=True)
@require_POST
def eliminar_pedido(request, pk):

    pedido = get_object_or_404(Pedido, pk=pk)

    if request.method == "POST":

        try:
            with transaction.atomic():

                # Si el pedido fue recibido, revertir su stock.
                if pedido.estado == "Recibido":

                    detalles = list(DetallePedido.objects.filter(pedido=pedido))

                    for detalle in detalles:

                        repuesto = Repuesto.objects.select_for_update().get(
                            pk=detalle.repuesto_id
                        )

                        if repuesto.cantidad < detalle.cantidad:
                            raise ValueError(
                                f"No se puede eliminar el pedido porque "
                                f"el stock de {repuesto.nombre_pieza} "
                                f"ya fue utilizado."
                            )

                        repuesto.cantidad -= detalle.cantidad
                        repuesto.save(update_fields=["cantidad"])

                pedido.delete()

            messages.success(request, "Pedido eliminado con éxito.")

        except ValueError as error:
            messages.error(request, str(error))

    return redirect("lista_pedidos")


def cambiar_estado_pedido(pedido_id, nuevo_estado):

    with transaction.atomic():

        pedido = Pedido.objects.select_for_update().get(pk=pedido_id)

        estados_validos = dict(Pedido.ESTADOS)

        if nuevo_estado not in estados_validos:
            raise ValueError("El estado seleccionado no es válido.")

        estado_anterior = pedido.estado

        if estado_anterior == nuevo_estado:
            return pedido

        # Si el pedido estaba recibido y se cambia a otro estado,
        # descontar del inventario los repuestos que se habían agregado.
        if estado_anterior == "Recibido" and nuevo_estado != "Recibido":

            detalles = list(pedido.detalles.select_related("repuesto"))

            for detalle in detalles:

                repuesto = Repuesto.objects.select_for_update().get(
                    pk=detalle.repuesto_id
                )

                if repuesto.cantidad < detalle.cantidad:
                    raise ValueError(
                        f"No se puede cambiar el estado porque el stock "
                        f"de {repuesto.nombre_pieza} ya fue utilizado."
                    )

                repuesto.cantidad -= detalle.cantidad
                repuesto.save(update_fields=["cantidad"])

        # Si el pedido pasa a recibido, agregar los repuestos al inventario.
        elif estado_anterior != "Recibido" and nuevo_estado == "Recibido":

            detalles = list(pedido.detalles.select_related("repuesto"))

            for detalle in detalles:

                repuesto = Repuesto.objects.select_for_update().get(
                    pk=detalle.repuesto_id
                )

                repuesto.cantidad += detalle.cantidad
                repuesto.save(update_fields=["cantidad"])

        pedido.estado = nuevo_estado

        if nuevo_estado == "Recibido":
            pedido.fecha_recibido = timezone.localdate()
        else:
            pedido.fecha_recibido = None

        pedido.save(update_fields=["estado", "fecha_recibido"])

        return pedido


@login_required
@permission_required("pedidos.change_pedido", raise_exception=True)
@require_POST
def avanzar_estado_pedido(request, pk):

    pedido = get_object_or_404(Pedido, pk=pk)

    siguiente_estado = {
        "Pedido realizado": "En camino",
        "En camino": "Recibido",
        # Compatibilidad con pedidos registrados anteriormente.
        "Pendiente": "En camino",
        "Enviado": "Recibido",
    }

    nuevo_estado = siguiente_estado.get(pedido.estado)

    if not nuevo_estado:
        messages.error(request, "Este pedido no puede avanzar de estado.")
        return redirect("lista_pedidos")

    try:
        cambiar_estado_pedido(pedido.pk, nuevo_estado)

        messages.success(request, f"El pedido ahora está: {nuevo_estado}.")

    except ValueError as error:
        messages.error(request, str(error))

    return redirect("lista_pedidos")


@login_required
@permission_required("pedidos.change_pedido", raise_exception=True)
@require_POST
def actualizar_estado_pedido(request, pk):

    pedido = get_object_or_404(Pedido, pk=pk)
    nuevo_estado = request.POST.get("estado", "").strip()

    try:
        cambiar_estado_pedido(pedido.pk, nuevo_estado)

        messages.success(request, "El estado del pedido se actualizó correctamente.")

    except ValueError as error:
        messages.error(request, str(error))

    return redirect("lista_pedidos")
