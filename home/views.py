import calendar
from datetime import date, timedelta

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from turnos.models import Turno


@login_required
def home(request):

    # Obtener el mes seleccionado
    mes_parametro = request.GET.get("mes")

    try:
        if mes_parametro:
            anio, mes = map(int, mes_parametro.split("-"))
            fecha_seleccionada = date(anio, mes, 1)

            if not 1 <= mes <= 12 or anio < 1900 or anio > 9999:
                raise ValueError

        else:
            fecha_seleccionada = date.today()

    except (ValueError, TypeError):
        fecha_seleccionada = date.today()

    anio = fecha_seleccionada.year
    mes = fecha_seleccionada.month

    # Primer y último día del mes
    primer_dia = date(anio, mes, 1)

    if mes == 12:
        ultimo_dia = date(anio, 12, 31)
    else:
        ultimo_dia = date(anio, mes + 1, 1) - timedelta(days=1)

    # Consultar los turnos del mes
    turnos = (
        Turno.objects.filter(fecha__range=(primer_dia, ultimo_dia))
        .select_related(
            "cliente", "reparacion__vehiculo__cliente", "reparacion__vehiculo__modelo"
        )
        .order_by("fecha", "hora")
    )

    # Organizar los turnos por fecha
    turnos_por_fecha = {}

    for turno in turnos:

        cliente = turno.cliente or turno.reparacion.vehiculo.cliente

        turno.nombre_cliente = str(cliente) if cliente else "Cliente sin asignar"

        turnos_por_fecha.setdefault(turno.fecha, []).append(turno)

    # Construir las semanas del calendario
    calendario = calendar.Calendar(firstweekday=0)

    semanas = []

    for semana in calendario.monthdatescalendar(anio, mes):

        dias = []

        for fecha in semana:

            dias.append(
                {
                    "fecha": fecha,
                    "es_mes_actual": fecha.month == mes,
                    "es_hoy": fecha == date.today(),
                    "turnos": turnos_por_fecha.get(fecha, []),
                }
            )

        semanas.append(dias)

    # Calcular mes anterior
    mes_anterior = (primer_dia - timedelta(days=1)).strftime("%Y-%m")

    # Calcular mes siguiente
    mes_siguiente = (ultimo_dia + timedelta(days=1)).strftime("%Y-%m")

    # Nombre del mes en español
    nombres_meses = [
        "Enero",
        "Febrero",
        "Marzo",
        "Abril",
        "Mayo",
        "Junio",
        "Julio",
        "Agosto",
        "Septiembre",
        "Octubre",
        "Noviembre",
        "Diciembre",
    ]

    mes_titulo = f"{nombres_meses[mes - 1]} {anio}"

    contexto = {
        "semanas": semanas,
        "mes_titulo": mes_titulo,
        "mes_anterior": mes_anterior,
        "mes_siguiente": mes_siguiente,
        "mes_actual": date.today().strftime("%Y-%m"),
        "cantidad_turnos": turnos.count(),
        "turnos_hoy": turnos_por_fecha.get(date.today(), []),
        "fecha_hoy": date.today(),
        "dias_semana": [
            "Lunes",
            "Martes",
            "Miércoles",
            "Jueves",
            "Viernes",
            "Sábado",
            "Domingo",
        ],
    }

    return render(request, "home/home.html", contexto)
