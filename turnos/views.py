from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .models import Turno
from .forms import TurnoForm
from reparaciones.models import Reparacion
from vehiculos.models import Vehiculo
from caracteristicas_vehiculos.models import Modelo, Color
from django.contrib.auth.decorators import login_required, permission_required
from django.views.decorators.http import require_POST


@login_required
@permission_required("turnos.view_turno", raise_exception=True)
def lista_turnos(request):
    busqueda = request.GET.get("q", "").strip()

    turnos = Turno.objects.select_related(
        "cliente",
        "vehiculo__modelo__marca",
        "reparacion",
    ).all()

    if busqueda:
        turnos = turnos.filter(
            Q(cliente__nombre__icontains=busqueda)
            | Q(cliente__apellido__icontains=busqueda)
            | Q(vehiculo__matricula__icontains=busqueda)
            | Q(vehiculo__modelo__nombre_modelo__icontains=busqueda)
        )

    paginador = Paginator(turnos, 10)
    pagina = paginador.get_page(request.GET.get("page"))

    return render(
        request,
        "turnos/lista_turnos.html",
        {
            "pagina": pagina,
            "busqueda": busqueda,
        },
    )


@login_required
@permission_required("turnos.add_turno", raise_exception=True)
def registrar_turno(request):
    reparacion_id = request.GET.get("reparacion")
    reparacion_preseleccionada = None

    if reparacion_id:
        reparacion_preseleccionada = get_object_or_404(
            Reparacion.objects.select_related(
                "vehiculo__cliente",
                "vehiculo__modelo__marca",
            ),
            pk=reparacion_id,
        )

    if request.method == "POST":
        datos = request.POST.copy()

        # Conservar la reparación que originó el turno.
        if reparacion_preseleccionada:
            datos["reparacion"] = str(reparacion_preseleccionada.pk)
            datos["cliente_id"] = str(reparacion_preseleccionada.vehiculo.cliente_id)
            datos["vehiculo"] = str(reparacion_preseleccionada.vehiculo_id)
            datos["comentarios"] = reparacion_preseleccionada.descripcion or ""

        formulario = TurnoForm(datos)

        if formulario.is_valid():
            try:
                with transaction.atomic():
                    formulario.save()

                messages.success(request, "Turno registrado con éxito.")
                return redirect("lista_turnos")

            except IntegrityError:
                formulario.add_error(
                    None,
                    "Ya existe un turno registrado para esa fecha y hora.",
                )

    else:
        datos_iniciales = {}

        if reparacion_preseleccionada:
            datos_iniciales = {
                "reparacion": reparacion_preseleccionada.pk,
                "cliente_id": reparacion_preseleccionada.vehiculo.cliente_id,
                "vehiculo": reparacion_preseleccionada.vehiculo_id,
                "comentarios": reparacion_preseleccionada.descripcion or "",
            }

        formulario = TurnoForm(initial=datos_iniciales)

    return render(
        request,
        "turnos/registrar_turno.html",
        {
            "formulario": formulario,
            "reparacion_preseleccionada": reparacion_preseleccionada,
            "modelos_disponibles": Modelo.objects.select_related("marca").all(),
            "colores_disponibles": Color.objects.all(),
        },
    )


@login_required
@permission_required("turnos.change_turno", raise_exception=True)
def editar_turno(request, pk):
    turno = get_object_or_404(Turno, pk=pk)

    if request.method == "POST":
        formulario = TurnoForm(request.POST, instance=turno)

        if formulario.is_valid():
            try:
                with transaction.atomic():
                    formulario.save()

                messages.success(request, "Modificación exitosa.")
                return redirect("lista_turnos")

            except IntegrityError:
                formulario.add_error(
                    None,
                    "Ya existe un turno registrado para esa fecha y hora.",
                )

    else:
        formulario = TurnoForm(instance=turno)

    return render(
        request,
        "turnos/registrar_turno.html",
        {
            "formulario": formulario,
            "turno": turno,
            "modelos_disponibles": Modelo.objects.select_related("marca").all(),
            "colores_disponibles": Color.objects.all(),
        },
    )


@login_required
@permission_required("turnos.delete_turno", raise_exception=True)
@require_POST
def eliminar_turno(request, pk):
    turno = get_object_or_404(Turno, pk=pk)

    if request.method == "POST":
        turno.delete()
        messages.success(request, "Turno eliminado con éxito.")

    return redirect("lista_turnos")


@login_required
@permission_required("reparaciones.add_reparacion", raise_exception=True)
@require_POST
def crear_reparacion_desde_turno(request, pk):
    if request.method != "POST":
        return redirect("lista_turnos")

    with transaction.atomic():
        turno = get_object_or_404(
            Turno.objects.select_for_update(),
            pk=pk,
        )

        if turno.reparacion_id:
            messages.warning(
                request,
                "Este turno ya tiene una reparación vinculada.",
            )
            return redirect("lista_turnos")

        if not turno.vehiculo_id:
            messages.error(
                request,
                "No se puede crear una reparación porque el turno no tiene vehículo.",
            )
            return redirect("lista_turnos")

        reparacion = Reparacion.objects.create(
            vehiculo=turno.vehiculo,
            estado="Pendiente",
        )

        turno.reparacion = reparacion
        turno.save(update_fields=["reparacion"])

    messages.success(
        request,
        f"Reparación {reparacion.id_reparacion} creada correctamente.",
    )

    return redirect("lista_turnos")


@login_required
@permission_required("reparaciones.view_reparacion", raise_exception=True)
@require_GET
def buscar_reparaciones_vehiculo(request):
    cliente_id = request.GET.get("cliente_id", "").strip()
    vehiculo_id = request.GET.get("vehiculo_id", "").strip()
    turno_id = request.GET.get("turno_id", "").strip()

    if not cliente_id or not vehiculo_id:
        return JsonResponse(
            {"reparaciones": [], "mensaje": "Seleccione un cliente y un vehículo."},
            status=400,
        )

    vehiculo = Vehiculo.objects.filter(
        pk=vehiculo_id,
        cliente_id=cliente_id,
    ).first()

    if not vehiculo:
        return JsonResponse(
            {
                "reparaciones": [],
                "mensaje": "El vehículo no pertenece al cliente seleccionado.",
            },
            status=400,
        )

    reparaciones = (
        Reparacion.objects.filter(vehiculo_id=vehiculo_id)
        .filter(Q(turno__isnull=True) | Q(turno_id=turno_id or None))
        .order_by("-id_reparacion")
    )

    resultados = [
        {
            "id": reparacion.pk,
            "texto": (
                f"Reparación {reparacion.id_reparacion} - "
                f"{reparacion.get_estado_display()}"
            ),
        }
        for reparacion in reparaciones
    ]

    return JsonResponse({"reparaciones": resultados})
