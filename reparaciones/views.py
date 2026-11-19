import json

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.db import transaction
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .models import Reparacion, ReparacionRepuesto, ReparacionServicio
from .forms import ReparacionForm

from repuestos.models import Repuesto
from servicios.models import Servicio

from clientes.models import Cliente
from clientes.forms import ClienteForm

from vehiculos.models import Vehiculo
from vehiculos.forms import VehiculoForm

from caracteristicas_vehiculos.models import Modelo, Color

from presupuestos.models import Presupuesto, DetallePresupuesto

from django.contrib.auth.decorators import login_required, permission_required


@login_required
@permission_required("reparaciones.view_reparacion", raise_exception=True)
def lista_reparaciones(request):
    busqueda = request.GET.get("q", "").strip()
    estado = request.GET.get("estado", "").strip()

    reparaciones = (
        Reparacion.objects.select_related(
            "vehiculo__cliente", "vehiculo__modelo__marca", "vehiculo__color"
        )
        .prefetch_related(
            "repuestos_utilizados__repuesto", "servicios_realizados__servicio"
        )
        .all()
    )

    if busqueda:
        reparaciones = reparaciones.filter(
            Q(vehiculo__cliente__nombre__icontains=busqueda)
            | Q(vehiculo__cliente__apellido__icontains=busqueda)
            | Q(vehiculo__matricula__icontains=busqueda)
            | Q(vehiculo__modelo__nombre_modelo__icontains=busqueda)
            | Q(vehiculo__modelo__marca__nombre_marca__icontains=busqueda)
        )

    if estado:
        reparaciones = reparaciones.filter(estado=estado)

    paginador = Paginator(reparaciones, 10)
    pagina = paginador.get_page(request.GET.get("page"))

    return render(
        request,
        "reparaciones/lista_reparaciones.html",
        {
            "pagina": pagina,
            "busqueda": busqueda,
            "estado_seleccionado": estado,
            "estados": Reparacion.ESTADOS,
        },
    )


def leer_carrito(formulario):
    try:
        servicios = json.loads(formulario.cleaned_data.get("servicios_data") or "[]")
        repuestos = json.loads(formulario.cleaned_data.get("repuestos_data") or "[]")
    except (json.JSONDecodeError, TypeError):
        raise ValueError("Los datos del carrito no son válidos.")

    if not isinstance(servicios, list) or not isinstance(repuestos, list):
        raise ValueError("Los datos del carrito no son válidos.")

    try:
        servicios_ids = [int(item) for item in servicios]

        repuestos_cantidades = {}

        for item in repuestos:
            identificador = int(item["id"])
            cantidad = int(item["cantidad"])

            if cantidad < 1:
                raise ValueError("Las cantidades deben ser mayores que cero.")

            if identificador in repuestos_cantidades:
                raise ValueError("Hay repuestos duplicados en el carrito.")

            repuestos_cantidades[identificador] = cantidad

    except (ValueError, TypeError, KeyError):
        raise ValueError("Revisá los servicios y repuestos seleccionados.")

    if len(servicios_ids) != len(set(servicios_ids)):
        raise ValueError("Hay servicios duplicados en el carrito.")

    return servicios_ids, repuestos_cantidades


def sincronizar_presupuesto(reparacion, presupuesto=None):
    """
    Crea o actualiza automáticamente el presupuesto de una reparación.
    Conserva la mano de obra y las observaciones existentes.
    """

    servicios = list(reparacion.servicios_realizados.select_related("servicio"))

    repuestos = list(reparacion.repuestos_utilizados.select_related("repuesto"))

    # Si todavía no hay elementos y tampoco existe presupuesto,
    # no se crea uno vacío.
    if not servicios and not repuestos and not presupuesto:
        return

    # Si tiene elementos y todavía no existe presupuesto,
    # se crea automáticamente.
    if not presupuesto:
        presupuesto = Presupuesto.objects.create(
            reparacion=reparacion,
            cliente=reparacion.vehiculo.cliente,
            vehiculo=reparacion.vehiculo,
            mano_obra=0,
            total=0,
        )
    else:
        presupuesto.cliente = reparacion.vehiculo.cliente
        presupuesto.vehiculo = reparacion.vehiculo

    total_detalles = 0

    # Registrar los servicios de la reparación.
    for relacion in servicios:
        precio = relacion.servicio.costo

        DetallePresupuesto.objects.create(
            presupuesto=presupuesto,
            reparacion_servicio=relacion,
            cantidad=1,
            precio_unitario=precio,
            subtotal=precio,
        )

        total_detalles += precio

    # Registrar los repuestos de la reparación.
    for relacion in repuestos:
        precio = relacion.repuesto.costo
        subtotal = precio * relacion.cantidad

        DetallePresupuesto.objects.create(
            presupuesto=presupuesto,
            reparacion_repuesto=relacion,
            cantidad=relacion.cantidad,
            precio_unitario=precio,
            subtotal=subtotal,
        )

        total_detalles += subtotal

    presupuesto.total = total_detalles + presupuesto.mano_obra

    presupuesto.save(update_fields=["cliente", "vehiculo", "total"])


def guardar_reparacion(formulario, reparacion=None):

    servicios_ids, repuestos_cantidades = leer_carrito(formulario)

    with transaction.atomic():

        presupuesto = None

        # Si estamos editando una reparación, buscamos su presupuesto.
        if reparacion and reparacion.pk:

            presupuesto = (
                Presupuesto.objects.select_for_update()
                .filter(reparacion=reparacion)
                .first()
            )

            # Primero eliminamos los detalles anteriores del presupuesto.
            # Esto es necesario porque las relaciones usan on_delete=PROTECT.
            if presupuesto:
                presupuesto.detalles.all().delete()

            # Devolver al stock los repuestos anteriores.
            relaciones_anteriores = list(
                ReparacionRepuesto.objects.filter(reparacion=reparacion)
            )

            for relacion in relaciones_anteriores:
                repuesto = Repuesto.objects.select_for_update().get(
                    pk=relacion.repuesto_id
                )

                repuesto.cantidad += relacion.cantidad
                repuesto.save(update_fields=["cantidad"])

        # Verificar que los servicios existan.
        servicios = list(Servicio.objects.filter(pk__in=servicios_ids))

        if len(servicios) != len(servicios_ids):
            raise ValueError("Uno o más servicios seleccionados ya no existen.")

        # Bloquear y verificar los repuestos seleccionados.
        repuestos = {
            repuesto.pk: repuesto
            for repuesto in Repuesto.objects.select_for_update().filter(
                pk__in=repuestos_cantidades.keys()
            )
        }

        if len(repuestos) != len(repuestos_cantidades):
            raise ValueError("Uno o más repuestos seleccionados ya no existen.")

        for identificador, cantidad in repuestos_cantidades.items():

            repuesto = repuestos[identificador]

            if cantidad > repuesto.cantidad:
                raise ValueError(
                    f"Stock insuficiente para {repuesto.nombre_pieza}. "
                    f"Disponible: {repuesto.cantidad}."
                )

        # Guardar la reparación.
        reparacion = formulario.save(commit=False)
        reparacion.save()

        # Reemplazar los repuestos asociados.
        ReparacionRepuesto.objects.filter(reparacion=reparacion).delete()

        for identificador, cantidad in repuestos_cantidades.items():

            repuesto = repuestos[identificador]

            ReparacionRepuesto.objects.create(
                reparacion=reparacion,
                repuesto=repuesto,
                cantidad=cantidad,
            )

            repuesto.cantidad -= cantidad
            repuesto.save(update_fields=["cantidad"])

        # Reemplazar los servicios asociados.
        ReparacionServicio.objects.filter(reparacion=reparacion).delete()

        for servicio in servicios:
            ReparacionServicio.objects.create(
                reparacion=reparacion,
                servicio=servicio,
            )

        # Crear o actualizar el presupuesto automáticamente.
        sincronizar_presupuesto(reparacion, presupuesto)

        return reparacion


def datos_formulario(reparacion=None, formulario=None):

    servicios_disponibles = [
        {
            "id": servicio.pk,
            "nombre": servicio.nombre,
            "costo": servicio.costo,
        }
        for servicio in Servicio.objects.all().order_by("nombre")
    ]

    cantidades_anteriores = {}

    if reparacion and reparacion.pk:
        cantidades_anteriores = {
            relacion.repuesto_id: relacion.cantidad
            for relacion in reparacion.repuestos_utilizados.all()
        }

    repuestos_disponibles = [
        {
            "id": repuesto.pk,
            "nombre": repuesto.nombre_pieza,
            "costo": repuesto.costo,
            "stock": repuesto.cantidad + cantidades_anteriores.get(repuesto.pk, 0),
        }
        for repuesto in Repuesto.objects.all().order_by("nombre_pieza")
    ]

    carrito_servicios = []
    carrito_repuestos = []

    if formulario and formulario.is_bound:

        try:
            carrito_servicios = json.loads(
                formulario.data.get("servicios_data") or "[]"
            )
            carrito_repuestos = json.loads(
                formulario.data.get("repuestos_data") or "[]"
            )
        except (json.JSONDecodeError, TypeError):
            pass

    elif reparacion and reparacion.pk:

        carrito_servicios = [
            {
                "id": relacion.servicio_id,
                "nombre": relacion.servicio.nombre,
                "costo": relacion.servicio.costo,
            }
            for relacion in reparacion.servicios_realizados.select_related("servicio")
        ]

        carrito_repuestos = [
            {
                "id": relacion.repuesto_id,
                "nombre": relacion.repuesto.nombre_pieza,
                "costo": relacion.repuesto.costo,
                "cantidad": relacion.cantidad,
            }
            for relacion in reparacion.repuestos_utilizados.select_related("repuesto")
        ]

    return {
        "servicios_disponibles": servicios_disponibles,
        "repuestos_disponibles": repuestos_disponibles,
        "carrito_servicios": carrito_servicios,
        "carrito_repuestos": carrito_repuestos,
        "modelos_disponibles": Modelo.objects.all(),
        "colores_disponibles": Color.objects.all(),
    }


@login_required
@permission_required("reparaciones.add_reparacion", raise_exception=True)
def registrar_reparacion(request):

    if request.method == "POST":
        formulario = ReparacionForm(request.POST)

        if formulario.is_valid():
            try:
                guardar_reparacion(formulario)

                messages.success(request, "Reparación registrada con éxito.")

                return redirect("lista_reparaciones")

            except ValueError as error:
                formulario.add_error(None, str(error))

    else:
        formulario = ReparacionForm()

    contexto = datos_formulario(formulario=formulario)

    return render(
        request,
        "reparaciones/registrar_reparacion.html",
        {
            "formulario": formulario,
            **contexto,
        },
    )


@login_required
@permission_required("reparaciones.change_reparacion", raise_exception=True)
def editar_reparacion(request, pk):

    reparacion = get_object_or_404(Reparacion, pk=pk)

    if request.method == "POST":
        formulario = ReparacionForm(request.POST, instance=reparacion)

        if formulario.is_valid():
            try:
                guardar_reparacion(formulario, reparacion)

                messages.success(request, "Modificación exitosa.")

                return redirect("lista_reparaciones")

            except ValueError as error:
                formulario.add_error(None, str(error))

    else:
        formulario = ReparacionForm(instance=reparacion)

    contexto = datos_formulario(
        reparacion=reparacion,
        formulario=formulario if request.method == "POST" else None,
    )

    return render(
        request,
        "reparaciones/registrar_reparacion.html",
        {
            "formulario": formulario,
            "reparacion": reparacion,
            **contexto,
        },
    )


@login_required
@permission_required("reparaciones.delete_reparacion", raise_exception=True)
@require_POST
def eliminar_reparacion(request, pk):

    reparacion = get_object_or_404(Reparacion, pk=pk)

    if request.method == "POST":

        # No permitir eliminar una reparación que tenga presupuesto,
        # para conservar el historial del presupuesto.
        if Presupuesto.objects.filter(reparacion=reparacion).exists():
            messages.error(
                request,
                "No se puede eliminar esta reparación porque tiene un "
                "presupuesto asociado. Primero debés eliminar el presupuesto.",
            )

            return redirect("lista_reparaciones")

        with transaction.atomic():

            relaciones = list(ReparacionRepuesto.objects.filter(reparacion=reparacion))

            for relacion in relaciones:
                repuesto = Repuesto.objects.select_for_update().get(
                    pk=relacion.repuesto_id
                )

                repuesto.cantidad += relacion.cantidad
                repuesto.save(update_fields=["cantidad"])

            reparacion.delete()

        messages.success(request, "Reparación eliminada con éxito.")

    return redirect("lista_reparaciones")


@login_required
@permission_required("reparaciones.change_reparacion", raise_exception=True)
@require_POST
def ingresar_reparacion(request, pk):

    reparacion = get_object_or_404(Reparacion, pk=pk)

    if reparacion.estado != "Pendiente":
        messages.warning(
            request, "La reparación ya no se encuentra en estado Pendiente."
        )

        return redirect("lista_reparaciones")

    if not hasattr(reparacion, "turno"):
        messages.error(
            request,
            "No se puede ingresar la reparación porque todavía no tiene "
            "un turno asignado.",
        )

        return redirect("lista_reparaciones")

    reparacion.estado = "Ingresado"
    reparacion.save(update_fields=["estado"])

    messages.success(request, "La reparación fue ingresada correctamente.")

    return redirect("lista_reparaciones")


@login_required
@permission_required("vehiculos.view_vehiculo", raise_exception=True)
@require_GET
def buscar_cliente(request):

    documento = request.GET.get("documento", "").strip()

    if not documento:
        return JsonResponse(
            {"encontrado": False, "mensaje": "Ingrese un número de documento."},
            status=400,
        )

    cliente = Cliente.objects.filter(documento__iexact=documento).first()

    if not cliente:
        return JsonResponse(
            {
                "encontrado": False,
                "mensaje": "No se encontró ningún cliente con ese documento.",
            },
            status=404,
        )

    return JsonResponse(
        {
            "encontrado": True,
            "id": cliente.pk,
            "nombre": str(cliente),
            "documento": cliente.documento,
        }
    )


@login_required
@permission_required("clientes.view_cliente", raise_exception=True)
@require_GET
def buscar_vehiculo(request):

    matricula = request.GET.get("matricula", "").strip().upper()
    cliente_id = request.GET.get("cliente_id", "").strip()

    if not matricula or not cliente_id:
        return JsonResponse(
            {
                "encontrado": False,
                "mensaje": "Seleccione un cliente e ingrese la matrícula.",
            },
            status=400,
        )

    vehiculo = (
        Vehiculo.objects.filter(
            matricula__iexact=matricula,
            cliente_id=cliente_id,
        )
        .select_related("modelo__marca")
        .first()
    )

    if not vehiculo:
        return JsonResponse(
            {
                "encontrado": False,
                "mensaje": "No se encontró ese vehículo para el cliente seleccionado.",
            },
            status=404,
        )

    return JsonResponse(
        {
            "encontrado": True,
            "id": vehiculo.pk,
            "matricula": vehiculo.matricula,
            "modelo": str(vehiculo.modelo),
        }
    )


@login_required
@permission_required("clientes.add_cliente", raise_exception=True)
@require_POST
def crear_cliente_rapido(request):

    formulario = ClienteForm(request.POST)

    if formulario.is_valid():
        cliente = formulario.save()

        return JsonResponse(
            {
                "guardado": True,
                "id": cliente.pk,
                "nombre": str(cliente),
                "documento": cliente.documento,
            }
        )

    errores = {
        campo: [str(error) for error in lista]
        for campo, lista in formulario.errors.items()
    }

    return JsonResponse(
        {
            "guardado": False,
            "errores": errores,
        },
        status=400,
    )


@login_required
@permission_required("vehiculos.add_vehiculo", raise_exception=True)
@require_POST
def crear_vehiculo_rapido(request):

    cliente_id = request.POST.get("cliente", "").strip()

    try:
        cliente = Cliente.objects.get(pk=cliente_id)

    except (Cliente.DoesNotExist, ValueError, TypeError):
        return JsonResponse(
            {
                "guardado": False,
                "errores": {"cliente": ["El cliente seleccionado no es válido."]},
            },
            status=400,
        )

    datos = request.POST.copy()
    datos["cliente"] = cliente.pk

    formulario = VehiculoForm(datos)

    if formulario.is_valid():
        vehiculo = formulario.save()

        return JsonResponse(
            {
                "guardado": True,
                "id": vehiculo.pk,
                "matricula": vehiculo.matricula,
                "modelo": str(vehiculo.modelo),
                "cliente_id": vehiculo.cliente_id,
            }
        )

    errores = {
        campo: [str(error) for error in lista]
        for campo, lista in formulario.errors.items()
    }

    return JsonResponse(
        {
            "guardado": False,
            "errores": errores,
        },
        status=400,
    )
