import json
from io import BytesIO
from xml.sax.saxutils import escape

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from clientes.models import Cliente
from vehiculos.models import Vehiculo
from servicios.models import Servicio
from repuestos.models import Repuesto
from reparaciones.models import (
    Reparacion,
    ReparacionRepuesto,
    ReparacionServicio,
)

from .forms import PresupuestoForm
from .models import Presupuesto, DetallePresupuesto

from django.views.decorators.http import require_GET, require_POST

from clientes.forms import ClienteForm
from vehiculos.forms import VehiculoForm
from caracteristicas_vehiculos.models import Modelo, Color


def leer_carrito(request):
    """Lee los elementos enviados desde el carrito."""

    try:
        servicios = json.loads(request.POST.get("servicios_data", "[]"))
        repuestos = json.loads(request.POST.get("repuestos_data", "[]"))

        if not isinstance(servicios, list) or not isinstance(repuestos, list):
            raise ValueError

        return servicios, repuestos

    except (json.JSONDecodeError, TypeError, ValueError):
        raise ValueError("Los datos del carrito no son válidos.")


def datos_formulario(form, presupuesto=None):
    """Prepara los elementos disponibles y el carrito inicial."""

    if form.is_bound:
        reparacion_id = form.data.get("reparacion")
    else:
        reparacion_id = form.initial.get("reparacion")

        if not reparacion_id and presupuesto:
            reparacion_id = presupuesto.reparacion_id

    reparacion = (
        Reparacion.objects.select_related(
            "vehiculo__cliente",
            "vehiculo__modelo",
        )
        .filter(pk=reparacion_id)
        .first()
        if reparacion_id
        else None
    )

    servicios_disponibles = []
    repuestos_disponibles = []

    carrito_inicial_servicios = []
    carrito_inicial_repuestos = []

    if reparacion:
        servicios_disponibles = [
            {
                "id": item.id_reparacion_servicio,
                "nombre": item.servicio.nombre,
                "costo": item.servicio.costo,
            }
            for item in reparacion.servicios_realizados.select_related("servicio")
        ]

        repuestos_disponibles = [
            {
                "id": item.id_reparacion_repuesto,
                "nombre": item.repuesto.nombre_pieza,
                "costo": item.repuesto.costo,
                "stock": item.cantidad,
            }
            for item in reparacion.repuestos_utilizados.select_related("repuesto")
        ]

    else:
        servicios_disponibles = [
            {
                "id": servicio.pk,
                "nombre": servicio.nombre,
                "costo": servicio.costo,
            }
            for servicio in Servicio.objects.all().order_by("nombre")
        ]

        repuestos_disponibles = [
            {
                "id": repuesto.pk,
                "nombre": repuesto.nombre_pieza,
                "costo": repuesto.costo,
                "stock": repuesto.cantidad,
            }
            for repuesto in Repuesto.objects.all().order_by("nombre_pieza")
        ]

    if form.is_bound:
        try:
            carrito_inicial_servicios = json.loads(
                form.data.get("servicios_data") or "[]"
            )
            carrito_inicial_repuestos = json.loads(
                form.data.get("repuestos_data") or "[]"
            )
        except (json.JSONDecodeError, TypeError):
            pass

    elif presupuesto:
        detalles = presupuesto.detalles.all()

        for detalle in detalles:
            if detalle.reparacion_servicio_id:
                carrito_inicial_servicios.append(
                    {
                        "id": detalle.reparacion_servicio_id,
                    }
                )
            elif detalle.servicio_id:
                carrito_inicial_servicios.append(
                    {
                        "id": detalle.servicio_id,
                    }
                )

            if detalle.reparacion_repuesto_id:
                carrito_inicial_repuestos.append(
                    {
                        "id": detalle.reparacion_repuesto_id,
                        "cantidad": detalle.cantidad,
                    }
                )
            elif detalle.repuesto_id:
                carrito_inicial_repuestos.append(
                    {
                        "id": detalle.repuesto_id,
                        "cantidad": detalle.cantidad,
                    }
                )

    return {
        "servicios_disponibles": servicios_disponibles,
        "repuestos_disponibles": repuestos_disponibles,
        "carrito_inicial_servicios": carrito_inicial_servicios,
        "carrito_inicial_repuestos": carrito_inicial_repuestos,
        "modelos_disponibles": Modelo.objects.all(),
        "colores_disponibles": Color.objects.all(),
    }


def guardar_detalles(presupuesto, reparacion, servicios_data, repuestos_data):
    """Valida y guarda los elementos del presupuesto."""

    if not servicios_data and not repuestos_data:
        raise ValueError("Agregá al menos un servicio o un repuesto al presupuesto.")

    servicios_ids = []
    repuestos_cantidades = {}

    for identificador in servicios_data:
        if (
            not isinstance(identificador, int)
            or isinstance(identificador, bool)
            or identificador <= 0
        ):
            raise ValueError("Hay un servicio inválido en el carrito.")

        if identificador in servicios_ids:
            raise ValueError("No se permiten servicios duplicados.")

        servicios_ids.append(identificador)

    for item in repuestos_data:
        if not isinstance(item, dict):
            raise ValueError("Hay un repuesto inválido en el carrito.")

        identificador = item.get("id")
        cantidad = item.get("cantidad")

        if (
            not isinstance(identificador, int)
            or isinstance(identificador, bool)
            or identificador <= 0
            or not isinstance(cantidad, int)
            or isinstance(cantidad, bool)
            or cantidad < 1
        ):
            raise ValueError("La cantidad o el repuesto no son válidos.")

        if identificador in repuestos_cantidades:
            raise ValueError("No se permiten repuestos duplicados.")

        repuestos_cantidades[identificador] = cantidad

    total_detalles = 0

    if reparacion:
        servicios = ReparacionServicio.objects.filter(
            reparacion=reparacion,
            id_reparacion_servicio__in=servicios_ids,
        ).select_related("servicio")

        repuestos = ReparacionRepuesto.objects.filter(
            reparacion=reparacion,
            id_reparacion_repuesto__in=repuestos_cantidades.keys(),
        ).select_related("repuesto")

        if servicios.count() != len(servicios_ids):
            raise ValueError("Hay servicios que no pertenecen a esta reparación.")

        if repuestos.count() != len(repuestos_cantidades):
            raise ValueError("Hay repuestos que no pertenecen a esta reparación.")

        for item in servicios:
            precio = item.servicio.costo

            DetallePresupuesto.objects.create(
                presupuesto=presupuesto,
                reparacion_servicio=item,
                cantidad=1,
                precio_unitario=precio,
                subtotal=precio,
            )

            total_detalles += precio

        for item in repuestos:
            cantidad = repuestos_cantidades[item.id_reparacion_repuesto]

            if cantidad > item.cantidad:
                raise ValueError(
                    f"La cantidad de {item.repuesto.nombre_pieza} "
                    "no puede superar las unidades de la reparación."
                )

            precio = item.repuesto.costo
            subtotal = precio * cantidad

            DetallePresupuesto.objects.create(
                presupuesto=presupuesto,
                reparacion_repuesto=item,
                cantidad=cantidad,
                precio_unitario=precio,
                subtotal=subtotal,
            )

            total_detalles += subtotal

    else:
        servicios = Servicio.objects.filter(pk__in=servicios_ids)
        repuestos = Repuesto.objects.filter(pk__in=repuestos_cantidades.keys())

        if servicios.count() != len(servicios_ids):
            raise ValueError("Hay servicios que ya no están disponibles.")

        if repuestos.count() != len(repuestos_cantidades):
            raise ValueError("Hay repuestos que ya no están disponibles.")

        for servicio in servicios:
            precio = servicio.costo

            DetallePresupuesto.objects.create(
                presupuesto=presupuesto,
                servicio=servicio,
                cantidad=1,
                precio_unitario=precio,
                subtotal=precio,
            )

            total_detalles += precio

        for repuesto in repuestos:
            cantidad = repuestos_cantidades[repuesto.pk]

            if cantidad > repuesto.cantidad:
                raise ValueError(
                    f"No hay suficientes unidades de {repuesto.nombre_pieza}. "
                    f"Disponibles: {repuesto.cantidad}."
                )

            precio = repuesto.costo
            subtotal = precio * cantidad

            DetallePresupuesto.objects.create(
                presupuesto=presupuesto,
                repuesto=repuesto,
                cantidad=cantidad,
                precio_unitario=precio,
                subtotal=subtotal,
            )

            total_detalles += subtotal

    presupuesto.total = total_detalles + presupuesto.mano_obra
    presupuesto.save(update_fields=["total"])


@login_required
@permission_required("clientes.view_cliente", raise_exception=True)
def buscar_clientes(request):
    """Busca clientes por nombre, apellido o documento."""

    termino = request.GET.get("q", "").strip()

    clientes = Cliente.objects.all()

    if termino:
        clientes = clientes.filter(
            Q(nombre__icontains=termino)
            | Q(apellido__icontains=termino)
            | Q(documento__icontains=termino)
        )

    resultados = [
        {
            "id": cliente.pk,
            "nombre": str(cliente),
            "documento": cliente.documento,
        }
        for cliente in clientes.order_by("nombre", "apellido")[:20]
    ]

    return JsonResponse({"resultados": resultados})


@login_required
@permission_required("vehiculos.view_vehiculo", raise_exception=True)
def buscar_vehiculos(request):
    """Busca vehículos de un cliente por matrícula o modelo."""

    cliente_id = request.GET.get("cliente")
    termino = request.GET.get("q", "").strip()

    vehiculos = Vehiculo.objects.select_related(
        "cliente",
        "modelo",
    )

    if cliente_id:
        vehiculos = vehiculos.filter(cliente_id=cliente_id)
    else:
        return JsonResponse({"resultados": []})

    resultados = []

    for vehiculo in vehiculos.order_by("matricula"):
        nombre_modelo = str(vehiculo.modelo)
        texto = f"{vehiculo.matricula} {nombre_modelo}"

        if termino and termino.lower() not in texto.lower():
            continue

        resultados.append(
            {
                "id": vehiculo.pk,
                "nombre": f"{vehiculo.matricula} - {nombre_modelo}",
            }
        )

        if len(resultados) >= 20:
            break

    return JsonResponse({"resultados": resultados})


@login_required
@permission_required("presupuestos.view_presupuesto", raise_exception=True)
def lista_presupuestos(request):
    presupuestos = Presupuesto.objects.select_related(
        "reparacion__vehiculo__cliente",
        "reparacion__vehiculo__modelo",
        "cliente",
        "vehiculo__modelo",
    ).all()

    return render(
        request,
        "presupuestos/lista_presupuestos.html",
        {"presupuestos": presupuestos},
    )


@login_required
@permission_required("presupuestos.add_presupuesto", raise_exception=True)
def registrar_presupuesto(request):
    if request.method == "POST":
        form = PresupuestoForm(request.POST)

        if form.is_valid():
            try:
                servicios_data, repuestos_data = leer_carrito(request)

                with transaction.atomic():
                    presupuesto = form.save(commit=False)

                    if presupuesto.reparacion:
                        presupuesto.cliente = presupuesto.reparacion.vehiculo.cliente
                        presupuesto.vehiculo = presupuesto.reparacion.vehiculo

                        if Presupuesto.objects.filter(
                            reparacion=presupuesto.reparacion
                        ).exists():
                            raise ValueError(
                                "Esta reparación ya tiene un presupuesto registrado."
                            )

                    presupuesto.total = 0
                    presupuesto.save()

                    guardar_detalles(
                        presupuesto,
                        presupuesto.reparacion,
                        servicios_data,
                        repuestos_data,
                    )

                messages.success(
                    request,
                    "Presupuesto registrado con éxito.",
                )
                return redirect("lista_presupuestos")

            except ValueError as error:
                messages.error(request, str(error))

    else:
        reparacion_id = request.GET.get("reparacion")

        form = PresupuestoForm(
            initial={"reparacion": reparacion_id} if reparacion_id else None
        )

    contexto = {
        "form": form,
        **datos_formulario(form),
    }

    return render(
        request,
        "presupuestos/registrar_presupuesto.html",
        contexto,
    )


@login_required
@permission_required("presupuestos.change_presupuesto", raise_exception=True)
def editar_presupuesto(request, pk):
    presupuesto = get_object_or_404(Presupuesto, pk=pk)

    if request.method == "POST":
        form = PresupuestoForm(request.POST, instance=presupuesto)

        if form.is_valid():
            try:
                servicios_data, repuestos_data = leer_carrito(request)

                with transaction.atomic():
                    presupuesto = form.save(commit=False)

                    if presupuesto.reparacion:
                        presupuesto.cliente = presupuesto.reparacion.vehiculo.cliente
                        presupuesto.vehiculo = presupuesto.reparacion.vehiculo

                        duplicado = (
                            Presupuesto.objects.filter(
                                reparacion=presupuesto.reparacion
                            )
                            .exclude(pk=presupuesto.pk)
                            .exists()
                        )

                        if duplicado:
                            raise ValueError(
                                "Esta reparación ya tiene otro presupuesto registrado."
                            )

                    presupuesto.save()
                    presupuesto.detalles.all().delete()

                    guardar_detalles(
                        presupuesto,
                        presupuesto.reparacion,
                        servicios_data,
                        repuestos_data,
                    )

                messages.success(request, "Modificación exitosa.")
                return redirect("lista_presupuestos")

            except ValueError as error:
                messages.error(request, str(error))

    else:
        reparacion_id = request.GET.get(
            "reparacion",
            presupuesto.reparacion_id,
        )

        if reparacion_id and not Reparacion.objects.filter(pk=reparacion_id).exists():
            reparacion_id = presupuesto.reparacion_id

        form = PresupuestoForm(
            instance=presupuesto,
            initial={"reparacion": reparacion_id},
        )

    contexto = {
        "form": form,
        "presupuesto": presupuesto,
        **datos_formulario(form, presupuesto),
    }

    return render(
        request,
        "presupuestos/registrar_presupuesto.html",
        contexto,
    )


@login_required
@permission_required("presupuestos.delete_presupuesto", raise_exception=True)
@require_POST
def eliminar_presupuesto(request, pk):
    presupuesto = get_object_or_404(Presupuesto, pk=pk)

    if request.method == "POST":
        presupuesto.delete()
        messages.success(request, "Presupuesto eliminado con éxito.")

    return redirect("lista_presupuestos")


def obtener_cliente_vehiculo(presupuesto):
    """Obtiene cliente y vehículo tanto para presupuestos asociados como independientes."""

    if presupuesto.reparacion_id:
        return (
            presupuesto.reparacion.vehiculo.cliente,
            presupuesto.reparacion.vehiculo,
        )

    return presupuesto.cliente, presupuesto.vehiculo


def descripcion_detalle(detalle):
    if detalle.reparacion_servicio_id:
        return detalle.reparacion_servicio.servicio.nombre

    if detalle.reparacion_repuesto_id:
        return detalle.reparacion_repuesto.repuesto.nombre_pieza

    if detalle.servicio_id:
        return detalle.servicio.nombre

    if detalle.repuesto_id:
        return detalle.repuesto.nombre_pieza

    return "Elemento"


@login_required
@permission_required("presupuestos.view_presupuesto", raise_exception=True)
def imprimir_presupuesto(request, pk):
    presupuesto = get_object_or_404(
        Presupuesto.objects.select_related(
            "reparacion__vehiculo__cliente",
            "reparacion__vehiculo__modelo",
            "cliente",
            "vehiculo__modelo",
        ).prefetch_related(
            "detalles__reparacion_servicio__servicio",
            "detalles__reparacion_repuesto__repuesto",
            "detalles__servicio",
            "detalles__repuesto",
        ),
        pk=pk,
    )

    return render(
        request,
        "presupuestos/imprimir_presupuesto.html",
        {"presupuesto": presupuesto},
    )


@login_required
@permission_required("presupuestos.view_presupuesto", raise_exception=True)
def pdf_presupuesto(request, pk):
    presupuesto = get_object_or_404(
        Presupuesto.objects.select_related(
            "reparacion__vehiculo__cliente",
            "reparacion__vehiculo__modelo",
            "cliente",
            "vehiculo__modelo",
        ).prefetch_related(
            "detalles__reparacion_servicio__servicio",
            "detalles__reparacion_repuesto__repuesto",
            "detalles__servicio",
            "detalles__repuesto",
        ),
        pk=pk,
    )

    cliente, vehiculo = obtener_cliente_vehiculo(presupuesto)

    if not cliente or not vehiculo:
        messages.error(
            request,
            "El presupuesto no tiene un cliente y vehículo asociados.",
        )
        return redirect("lista_presupuestos")

    buffer = BytesIO()

    documento = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
    )

    estilos = getSampleStyleSheet()

    titulo = ParagraphStyle(
        "Titulo",
        parent=estilos["Title"],
        textColor=colors.HexColor("#17365D"),
        alignment=TA_CENTER,
        fontSize=20,
        spaceAfter=10,
    )

    subtitulo = ParagraphStyle(
        "Subtitulo",
        parent=estilos["Heading2"],
        textColor=colors.HexColor("#17365D"),
        fontSize=12,
        spaceBefore=15,
        spaceAfter=8,
    )

    elementos = []

    elementos.append(Paragraph("PRESUPUESTO", titulo))

    elementos.append(
        Paragraph(
            f"Presupuesto N.º {presupuesto.id_presupuesto}",
            estilos["Normal"],
        )
    )

    elementos.append(
        Paragraph(
            f'Fecha: {presupuesto.fecha_creacion.strftime("%d/%m/%Y")}',
            estilos["Normal"],
        )
    )

    elementos.append(Spacer(1, 10))
    elementos.append(Paragraph("Datos del cliente", subtitulo))

    elementos.append(
        Paragraph(
            f"Nombre: {escape(str(cliente))}<br/>"
            f"Documento: {escape(str(cliente.documento))}<br/>"
            f"Teléfono: {escape(str(cliente.telefono))}",
            estilos["Normal"],
        )
    )

    elementos.append(Paragraph("Datos del vehículo", subtitulo))

    elementos.append(
        Paragraph(
            f"Vehículo: {escape(str(vehiculo.modelo))}<br/>"
            f"Matrícula (chapa): {escape(str(vehiculo.matricula))}",
            estilos["Normal"],
        )
    )

    elementos.append(Paragraph("Detalle del presupuesto", subtitulo))

    datos = [["Descripción", "Cantidad", "Precio unitario", "Subtotal"]]

    for detalle in presupuesto.detalles.all():
        datos.append(
            [
                escape(descripcion_detalle(detalle)),
                str(detalle.cantidad),
                f"G. {detalle.precio_unitario:,}".replace(",", "."),
                f"G. {detalle.subtotal:,}".replace(",", "."),
            ]
        )

    datos.append(
        [
            "Mano de obra / costos adicionales",
            "",
            "",
            f"G. {presupuesto.mano_obra:,}".replace(",", "."),
        ]
    )

    tabla = Table(
        datos,
        colWidths=[75 * mm, 20 * mm, 35 * mm, 35 * mm],
        repeatRows=1,
    )

    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#17365D")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )

    elementos.append(tabla)
    elementos.append(Spacer(1, 20))

    total = f"G. {presupuesto.total:,}".replace(",", ".")

    elementos.append(
        Paragraph(
            f"<b>TOTAL: {total}</b>",
            ParagraphStyle(
                "Total",
                parent=estilos["Normal"],
                fontSize=15,
                textColor=colors.HexColor("#17365D"),
                alignment=TA_RIGHT,
            ),
        )
    )

    if presupuesto.observacion:
        elementos.append(Paragraph("Observaciones", subtitulo))
        elementos.append(
            Paragraph(
                escape(presupuesto.observacion).replace("\n", "<br/>"),
                estilos["Normal"],
            )
        )

    documento.build(elementos)

    buffer.seek(0)

    respuesta = HttpResponse(
        buffer.getvalue(),
        content_type="application/pdf",
    )

    respuesta["Content-Disposition"] = (
        f'attachment; filename="presupuesto_{presupuesto.id_presupuesto}.pdf"'
    )

    return respuesta


@login_required
@permission_required("clientes.view_cliente", raise_exception=True)
@require_GET
def buscar_cliente_presupuesto(request):
    documento = request.GET.get("documento", "").strip()

    if not documento:
        return JsonResponse(
            {
                "encontrado": False,
                "mensaje": "Ingrese un número de documento.",
            },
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
@permission_required("vehiculos.view_vehiculo", raise_exception=True)
@require_GET
def buscar_vehiculo_presupuesto(request):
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
def crear_cliente_rapido_presupuesto(request):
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
def crear_vehiculo_rapido_presupuesto(request):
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
