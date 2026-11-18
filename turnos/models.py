from django.db import models
from clientes.models import Cliente
from vehiculos.models import Vehiculo
from reparaciones.models import Reparacion


class Turno(models.Model):

    id_turno = models.AutoField(primary_key=True)

    cliente = models.ForeignKey(
        Cliente,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_cliente",
        related_name="turnos",
    )

    vehiculo = models.ForeignKey(
        Vehiculo,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_vehiculo",
        related_name="turnos",
    )

    reparacion = models.OneToOneField(
        Reparacion,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        db_column="id_reparacion",
        related_name="turno",
    )

    fecha = models.DateField()
    hora = models.TimeField()
    comentarios = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "turnos"
        ordering = ["fecha", "hora"]
        verbose_name = "Turno"
        verbose_name_plural = "Turnos"
        constraints = [
            models.UniqueConstraint(
                fields=["fecha", "hora"], name="turno_fecha_hora_unicos"
            )
        ]

    def __str__(self):
        return f"Turno {self.id_turno} - {self.fecha} {self.hora}"
