# TiendaDB — Sistema de Inventario y Ventas

Proyectos 2 y 3 · CC3088 Bases de Datos 1 · Ciclo 1, 2026  
Universidad del Valle de Guatemala · Marcela Ordoñez 24993

> **Rama `proyecto-3`**: extiende el Proyecto 2 con roles en el DBMS, stored procedures y ORM (Flask-SQLAlchemy).

## Stack

| Capa | Tecnología |
|------|-----------|
| Base de datos | PostgreSQL 15 |
| Backend | Python 3.11 + Flask + Flask-SQLAlchemy (ORM) + psycopg2 |
| Frontend | Jinja2 + Bootstrap 5 |
| Infraestructura | Docker + Docker Compose |

---

## Levantar el proyecto desde cero

### Requisitos
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado y corriendo

### Pasos

```bash
# 1. Clonar o descomprimir el repositorio
cd tienda-proyecto2

# 2. Copiar variables de entorno
cp .env.example .env

# 3. Levantar todo con un solo comando
docker compose up --build
```

La aplicación queda disponible en: **http://localhost:5000**

### Credenciales de la app (un usuario por cada rol)

| Usuario | Contraseña | Rol app | Rol DBMS | Acceso |
|---------|-----------|---------|---------|--------|
| admin | admin123 | admin | rol_admin | Acceso total |
| gerente1 | gerente123 | gerente | rol_gerente | Reportes, editar productos/clientes, anular ventas |
| vendedor1 | vendedor123 | vendedor | rol_vendedor | Crear ventas, gestionar clientes |
| cajero1 | cajero123 | cajero | rol_cajero | Ver ventas y clientes |
| bodeguero1 | bodeguero123 | bodeguero | rol_bodeguero | Ver y ajustar stock de productos |

### Credenciales de la base de datos

| Parámetro | Valor |
|-----------|-------|
| Usuario | `proy3` |
| Contraseña | `secret` |
| Base de datos | `tienda_db` |
| Puerto | `5432` |

---

## Proyecto 3 — Nuevas funcionalidades

### Esquema de roles (5 roles en el DBMS)

Definidos en `db/03_roles.sql` con `CREATE ROLE`, `GRANT` y `REVOKE`.

| Rol DBMS | Rol app | Tablas accesibles | Operaciones permitidas |
|---------|--------|-------------------|----------------------|
| `rol_admin` | admin | Todas | SELECT, INSERT, UPDATE, DELETE, EXECUTE |
| `rol_gerente` | gerente | Todas | SELECT todas; INSERT/UPDATE en ventas, detalle_ventas, productos, clientes |
| `rol_vendedor` | vendedor | categorias, proveedores, empleados, productos, clientes, ventas, detalle_ventas | SELECT; INSERT en ventas/detalle_ventas; INSERT/UPDATE en clientes; UPDATE stock en productos |
| `rol_cajero` | cajero | ventas, detalle_ventas, clientes, productos, empleados | SELECT; UPDATE estado en ventas |
| `rol_bodeguero` | bodeguero | productos, categorias, proveedores | SELECT; UPDATE stock y activo en productos |

### Stored Procedures (5, definidos en `db/04_procedures.sql`)

| Nombre | Tipo | Descripción | Invocado desde |
|--------|------|-------------|---------------|
| `sp_registrar_venta` | PROCEDURE | Registra venta con detalle y descuenta stock. Transacción con COMMIT/ROLLBACK explícito. Parámetros INOUT. | `venta_nueva()` |
| `sp_anular_venta` | PROCEDURE | Anula venta y restaura stock. Transacción con COMMIT/ROLLBACK. Parámetros INOUT. | `venta_anular()` |
| `sp_actualizar_stock` | FUNCTION | Agrega o resta stock con validación. Parámetros de entrada/salida. Manejo de excepciones. | `producto_stock()` |
| `sp_crear_producto` | FUNCTION | Inserta producto con validaciones. Retorna id y mensaje. | `producto_nuevo()` |
| `sp_crear_cliente` | FUNCTION | Inserta cliente con validaciones. Retorna id y mensaje. | `cliente_nuevo()` |

### ORM (Flask-SQLAlchemy)

Modelos definidos en `backend/app.py`: `Categoria`, `Proveedor`, `Empleado`, `Usuario`, `Cliente`, `Producto`, `Venta`, `DetalleVenta`.

Usado en al menos 3 operaciones CRUD:
- **Clientes**: `Cliente.query` (READ), `db.session.commit()` (UPDATE), `db.session.delete()` (DELETE)
- **Productos**: `Producto.query.join()` (READ), `db.session.commit()` (UPDATE activo)
- **Usuarios**: `db.session.execute(text(...))` con mappings (READ para login)

---

## Diseño de la base de datos

### Diagrama ER (entidades y relaciones)

Eñ diagrama ER se encuentra en el archivo **`DiagramaER.pdf`** incluido en la entrega.

---

### Modelo relacional

```
categorias(id PK, nombre NN, descripcion)

proveedores(id PK, nombre NN, telefono, email, direccion, activo NN)

empleados(id PK, nombre NN, apellido NN, email UNIQUE NN,
          telefono, cargo NN, fecha_contrato NN)

usuarios(id PK, username UNIQUE NN, password_hash NN,
         id_empleado FK→empleados, rol NN, activo NN)

clientes(id PK, nombre NN, apellido NN, email UNIQUE,
         telefono, direccion, fecha_registro NN)

productos(id PK, nombre NN, descripcion, precio NN≥0, stock NN≥0,
          id_categoria FK→categorias NN, id_proveedor FK→proveedores NN,
          activo NN)

ventas(id PK, fecha NN, id_cliente FK→clientes NN,
       id_empleado FK→empleados NN, total NN≥0, estado NN)

detalle_ventas(id PK, id_venta FK→ventas NN, id_producto FK→productos NN,
               cantidad NN>0, precio_unitario NN≥0, subtotal NN≥0)
```

### Normalización e índices

La justificación completa de normalización y la justificación de los 6 índices se encuentra en el archivo **`Normalizacion.docx`** incluido en la entrega.

---

## Funcionalidades implementadas

### I. Diseño de base de datos (40 pts)
- Diagrama ER documentado en este README
- Modelo relacional en notación estándar
- Normalización hasta 3FN justificada (ver `Normalizacion.docx`)
- DDL completo en `db/01_schema.sql` con PRIMARY KEY, FOREIGN KEY, NOT NULL y CHECK
- Datos de prueba en `db/02_seed.sql` con ≥25 registros por tabla
- 6 índices definidos con `CREATE INDEX` y justificación documentada en `Normalizacion.docx`

### II. SQL — todas las consultas se ejecutan desde la UI (50 pts)

| Característica | Dónde se ve |
|---------------|-------------|
| JOIN 1 — productos + categorias + proveedores | Página Productos |
| JOIN 2 — productos + categorias (nueva venta) | Página Nueva Venta |
| JOIN 3 — detalle_ventas + productos | Página Detalle de Venta |
| VIEW `vista_ventas_detalle` (JOIN triple) | Páginas Ventas y Dashboard |
| Subquery en WHERE — stock < AVG(stock) | Reportes › Stock bajo promedio |
| Subquery EXISTS — clientes con ventas | Reportes › Clientes activos |
| GROUP BY + HAVING + SUM/AVG/MAX | Reportes › Ventas por cliente |
| GROUP BY + SUM (JOIN triple) | Reportes › Más vendidos |
| CTE (WITH ventas_mensuales AS …) | Reportes › Ventas mensuales |
| Transacción BEGIN/COMMIT/ROLLBACK | Nueva Venta (backend app.py) |

### III. Aplicación web (35 pts)
- CRUD completo de **Productos** (crear, listar, editar, desactivar)
- CRUD completo de **Clientes** (crear, listar, editar, eliminar)
- Reportes con datos reales en la UI (5 reportes con tabs)
- Mensajes de error y validación visibles al usuario
- README con instrucciones funcionales

### IV. Avanzado (15 pts)
- Autenticación con login/logout y sesión Flask
- Exportar reporte de ventas mensuales a **CSV** desde la UI

---

## Estructura del repositorio

```
tienda-proyecto2/
├── docker-compose.yml
├── .env                    ← credenciales (no subir a git)
├── .env.example            ← plantilla de variables
├── .gitignore
├── README.md
├── Normalizacion.docx      ← normalización 3FN e índices
├── db/
│   ├── 01_schema.sql       ← DDL: tablas, índices, VIEW
│   └── 02_seed.sql         ← datos de prueba (≥25 por tabla)
└── backend/
    ├── Dockerfile
    ├── requirements.txt
    ├── app.py              ← Flask + SQL explícito
    └── templates/
        ├── base.html
        ├── login.html
        ├── index.html
        ├── productos.html
        ├── clientes.html
        ├── ventas.html
        ├── venta_nueva.html
        ├── venta_detalle.html
        └── reportes.html
```

---

## Detener el proyecto

```bash
docker compose down          # detiene contenedores
docker compose down -v       # detiene y borra el volumen de datos
```
