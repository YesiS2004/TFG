# TFG
**Trabajo Final de Grado**

## Descripción del proyecto
Prototipo funcional de un sistema informático web orientado a la gestión interna de talleres mecánicos de Colonias Unidas.

El sistema permite centralizar la información de clientes, vehículos, turnos, reparaciones, repuestos, servicios, proveedores, pedidos y presupuestos.

## Objetivo del proyecto
Diseñar y desarrollar un sistema de gestión de clientes, turnos y repuestos para talleres mecánicos de Colonias Unidas.

## Entorno de programación y tecnologías
- **Lenguaje de programación:** Python (v. 3.14.7)
- **Framework:** Django (v. 6.1.1)
- **Frontend:** HTML, CSS y JavaScript
- **Base de datos:** PostgreSQL
- **IDE:** Visual Studio Code
- **Gestor de bases de datos:** DBeaver

## Funcionalidades principales
- Gestión de clientes.
- Registro y administración de vehículos.
- Gestión de turnos.
- Registro y seguimiento de reparaciones.
- Administración de repuestos y servicios.
- Gestión de proveedores.
- Registro y seguimiento de pedidos de repuestos.
- Elaboración, cálculo e impresión de presupuestos en PDF.
- Control de acceso mediante usuarios, roles y permisos.

## Roles de usuario
El sistema contempla tres roles con distintos niveles de acceso:

- **Encargado:** administración general del sistema.
- **Secretaria:** registro, consulta y modificación de información, sin permisos para eliminar registros.
- **Mecánico:** consulta de turnos, registro y modificación de reparaciones y consulta e impresión de presupuestos.

## Instalación y ejecución

### 1. Clonar el repositorio
```bash
git clone https://github.com/YesiS2004/TFG.git
cd TFG
```

### 2. Crear y activar el entorno virtual
```bash
python -m venv venv
venv\Scripts\activate
```

### 3. Instalar las dependencias
```bash
python -m pip install -r requirements.txt
```

### 4. Configurar la base de datos
Crear una base de datos en PostgreSQL y configurar los datos de conexión en el archivo de configuración del proyecto (`settings.py`).

### 5. Aplicar las migraciones
```bash
python manage.py migrate
```

### 6. Ejecutar el servidor
```bash
python manage.py runserver
```

El sistema estará disponible en:
http://127.0.0.1:8000/

## Requisitos
- Python 3.14.7
- PostgreSQL
- Git
- Entorno virtual de Python

## Estado del proyecto
Proyecto de Trabajo Final de Grado. Prototipo funcional en desarrollo.