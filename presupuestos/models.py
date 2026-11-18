from django.db import models
from django.db.models import Q

from clientes.models import Cliente
from vehiculos.models import Vehiculo
from reparaciones.models import (
    Reparacion,
    ReparacionRepuesto,
    ReparacionServicio,
)
from repuestos.models import Repuesto
from servicios.models import Servicio


class Presupuesto(models.Model):
    id_presupuesto = models.AutoField(primary_key=True)

    reparacion = models.ForeignKey(
        Reparacion,
        on_delete=models.PROTECT,
        db_column="id_reparacion",
        related_name="presupuestos",
        null=True,
        blank=True,
    )

    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.PROTECT,
        db_column="id_cliente",
        related_name="presupuestos",
        null=True,
        blank=True,
    )

    vehiculo = models.ForeignKey(
        Vehiculo,
        on_delete=models.PROTECT,
        db_column="id_vehiculo",
        related_name="presupuestos",
        null=True,
        blank=True,
    )

    mano_obra = models.PositiveIntegerField(default=0)
    observacion = models.TextField(null=True, blank=True)
    total = models.PositiveIntegerField(default=0)
    fecha_creacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "presupuestos"
        ordering = ["-id_presupuesto"]
        verbose_name = "Presupuesto"
        verbose_name_plural = "Presupuestos"

    def __str__(self):
        return f"Presupuesto {self.id_presupuesto}"

    @property
    def total_formateado(self):
        return f"{self.total:,}".replace(",", ".")


class DetallePresupuesto(models.Model):
    id_detalle_presupuesto = models.AutoField(primary_key=True)

    presupuesto = models.ForeignKey(
        Presupuesto,
        on_delete=models.CASCADE,
        db_column="id_presupuesto",
        related_name="detalles",
    )

    reparacion_servicio = models.ForeignKey(
        ReparacionServicio,
        on_delete=models.PROTECT,
        db_column="id_reparacion_servicio",
        null=True,
        blank=True,
        related_name="detalles_presupuesto",
    )

    reparacion_repuesto = models.ForeignKey(
        ReparacionRepuesto,
        on_delete=models.PROTECT,
        db_column="id_reparacion_repuesto",
        null=True,
        blank=True,
        related_name="detalles_presupuesto",
    )

    servicio = models.ForeignKey(
        Servicio,
        on_delete=models.PROTECT,
        db_column="id_servicio",
        null=True,
        blank=True,
        related_name="detalles_presupuesto",
    )

    repuesto = models.ForeignKey(
        Repuesto,
        on_delete=models.PROTECT,
        db_column="id_repuesto",
        null=True,
        blank=True,
        related_name="detalles_presupuesto",
    )

    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.PositiveIntegerField(default=0)
    subtotal = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "detalle_presupuesto"
        verbose_name = "Detalle de presupuesto"
        verbose_name_plural = "Detalles de presupuesto"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(
                        reparacion_servicio__isnull=False,
                        reparacion_repuesto__isnull=True,
                        servicio__isnull=True,
                        repuesto__isnull=True,
                    )
                    | Q(
                        reparacion_servicio__isnull=True,
                        reparacion_repuesto__isnull=False,
                        servicio__isnull=True,
                        repuesto__isnull=True,
                    )
                    | Q(
                        reparacion_servicio__isnull=True,
                        reparacion_repuesto__isnull=True,
                        servicio__isnull=False,
                        repuesto__isnull=True,
                    )
                    | Q(
                        reparacion_servicio__isnull=True,
                        reparacion_repuesto__isnull=True,
                        servicio__isnull=True,
                        repuesto__isnull=False,
                    )
                ),
                name="detalle_presupuesto_un_solo_elemento",
            )
        ]

    def __str__(self):
        return f"Detalle del presupuesto {self.presupuesto_id}"

    @property
    def subtotal_formateado(self):
        return f"{self.subtotal:,}".replace(",", ".")
