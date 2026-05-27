import os
import csv
import io
import json
import time
from functools import wraps

import psycopg2
import psycopg2.extras
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify, Response)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev_secret_key')

DB_HOST     = os.environ.get('DB_HOST', 'localhost')
DB_PORT     = os.environ.get('DB_PORT', '5432')
DB_NAME     = os.environ.get('DB_NAME', 'tienda_db')
DB_USER     = os.environ.get('DB_USER', 'proy3')
DB_PASSWORD = os.environ.get('DB_PASSWORD', 'secret')

app.config['SQLALCHEMY_DATABASE_URI'] = (
    f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


# ─── Modelos ORM ────────────────────────────────────────────────────────────

class Categoria(db.Model):
    __tablename__ = 'categorias'
    id          = db.Column(db.Integer, primary_key=True)
    nombre      = db.Column(db.String(100), nullable=False)
    descripcion = db.Column(db.Text)

class Proveedor(db.Model):
    __tablename__ = 'proveedores'
    id        = db.Column(db.Integer, primary_key=True)
    nombre    = db.Column(db.String(150), nullable=False)
    telefono  = db.Column(db.String(20))
    email     = db.Column(db.String(150))
    direccion = db.Column(db.Text)
    activo    = db.Column(db.Boolean, nullable=False, default=True)

class Empleado(db.Model):
    __tablename__    = 'empleados'
    id               = db.Column(db.Integer, primary_key=True)
    nombre           = db.Column(db.String(100), nullable=False)
    apellido         = db.Column(db.String(100), nullable=False)
    email            = db.Column(db.String(150), unique=True, nullable=False)
    telefono         = db.Column(db.String(20))
    cargo            = db.Column(db.String(100), nullable=False)
    fecha_contrato   = db.Column(db.Date, nullable=False)

class Usuario(db.Model):
    __tablename__   = 'usuarios'
    id              = db.Column(db.Integer, primary_key=True)
    username        = db.Column(db.String(50), unique=True, nullable=False)
    password_hash   = db.Column(db.String(255), nullable=False)
    id_empleado     = db.Column(db.Integer, db.ForeignKey('empleados.id', ondelete='SET NULL'))
    rol             = db.Column(db.String(20), nullable=False, default='vendedor')
    activo          = db.Column(db.Boolean, nullable=False, default=True)

class Cliente(db.Model):
    __tablename__   = 'clientes'
    id              = db.Column(db.Integer, primary_key=True)
    nombre          = db.Column(db.String(100), nullable=False)
    apellido        = db.Column(db.String(100), nullable=False)
    email           = db.Column(db.String(150), unique=True)
    telefono        = db.Column(db.String(20))
    direccion       = db.Column(db.Text)
    fecha_registro  = db.Column(db.Date, nullable=False, server_default=db.func.current_date())

class Producto(db.Model):
    __tablename__  = 'productos'
    id             = db.Column(db.Integer, primary_key=True)
    nombre         = db.Column(db.String(150), nullable=False)
    descripcion    = db.Column(db.Text)
    precio         = db.Column(db.Numeric(10, 2), nullable=False)
    stock          = db.Column(db.Integer, nullable=False, default=0)
    id_categoria   = db.Column(db.Integer, db.ForeignKey('categorias.id'), nullable=False)
    id_proveedor   = db.Column(db.Integer, db.ForeignKey('proveedores.id'), nullable=False)
    activo         = db.Column(db.Boolean, nullable=False, default=True)
    categoria      = db.relationship('Categoria', backref='productos')
    proveedor      = db.relationship('Proveedor', backref='productos')

class Venta(db.Model):
    __tablename__  = 'ventas'
    id             = db.Column(db.Integer, primary_key=True)
    fecha          = db.Column(db.DateTime, nullable=False, server_default=db.func.now())
    id_cliente     = db.Column(db.Integer, db.ForeignKey('clientes.id'), nullable=False)
    id_empleado    = db.Column(db.Integer, db.ForeignKey('empleados.id'), nullable=False)
    total          = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    estado         = db.Column(db.String(20), nullable=False, default='completada')

class DetalleVenta(db.Model):
    __tablename__    = 'detalle_ventas'
    id               = db.Column(db.Integer, primary_key=True)
    id_venta         = db.Column(db.Integer, db.ForeignKey('ventas.id'), nullable=False)
    id_producto      = db.Column(db.Integer, db.ForeignKey('productos.id'), nullable=False)
    cantidad         = db.Column(db.Integer, nullable=False)
    precio_unitario  = db.Column(db.Numeric(10, 2), nullable=False)
    subtotal         = db.Column(db.Numeric(10, 2), nullable=False)


# ─── Helpers de conexión psycopg2 (para PROCEDUREs con COMMIT/ROLLBACK) ─────

def get_raw_conn():
    conn = psycopg2.connect(
        host=DB_HOST, port=DB_PORT, dbname=DB_NAME,
        user=DB_USER, password=DB_PASSWORD
    )
    return conn


# ─── Inicio y seed ───────────────────────────────────────────────────────────

def wait_for_db(retries=15, delay=2):
    for i in range(retries):
        try:
            with app.app_context():
                db.session.execute(text('SELECT 1'))
            print('Base de datos lista.')
            return
        except Exception:
            print(f'Esperando la base de datos... intento {i+1}/{retries}')
            time.sleep(delay)
    raise RuntimeError('No se pudo conectar a la base de datos.')


def seed_default_users():
    users = [
        ('admin',      'admin123',     'admin',      1),
        ('gerente1',   'gerente123',   'gerente',    2),
        ('vendedor1',  'vendedor123',  'vendedor',   3),
        ('cajero1',    'cajero123',    'cajero',     4),
        ('bodeguero1', 'bodeguero123', 'bodeguero',  5),
    ]
    try:
        with app.app_context():
            for username, password, rol, emp_id in users:
                exists = db.session.execute(
                    text('SELECT id FROM usuarios WHERE username = :u'), {'u': username}
                ).fetchone()
                if not exists:
                    phash = generate_password_hash(password)
                    db.session.execute(
                        text('INSERT INTO usuarios (username, password_hash, id_empleado, rol) '
                             'VALUES (:u, :ph, :e, :r)'),
                        {'u': username, 'ph': phash, 'e': emp_id, 'r': rol}
                    )
            db.session.commit()
    except Exception as e:
        print(f'Error al crear usuarios por defecto: {e}')


# ─── Decoradores de autenticación y roles ────────────────────────────────────

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


def roles_required(*roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if 'user_id' not in session:
                return redirect(url_for('login'))
            if session.get('rol') not in roles:
                flash('No tienes permiso para acceder a esta sección.', 'warning')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return decorated
    return decorator


# ─── Autenticación ──────────────────────────────────────────────────────────

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        try:
            user = db.session.execute(
                text('SELECT * FROM usuarios WHERE username = :u AND activo = TRUE'),
                {'u': username}
            ).mappings().fetchone()
        except Exception as e:
            flash(f'Error de conexión: {e}', 'danger')
            return render_template('login.html')

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['rol'] = user['rol']
            return redirect(url_for('index'))
        flash('Usuario o contraseña incorrectos.', 'danger')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))


# ─── Dashboard ───────────────────────────────────────────────────────────────

@app.route('/')
@login_required
def index():
    total_productos = db.session.execute(
        text('SELECT COUNT(*) FROM productos WHERE activo = TRUE')
    ).scalar()
    total_clientes = db.session.execute(
        text('SELECT COUNT(*) FROM clientes')
    ).scalar()
    total_ventas = db.session.execute(
        text("SELECT COUNT(*) FROM ventas WHERE estado = 'completada'")
    ).scalar()
    total_ingresos = db.session.execute(
        text("SELECT COALESCE(SUM(total), 0) FROM ventas WHERE estado = 'completada'")
    ).scalar()
    ultimas_ventas = db.session.execute(
        text('SELECT * FROM vista_ventas_detalle ORDER BY fecha DESC LIMIT 5')
    ).mappings().fetchall()
    stock_bajo = db.session.execute(
        text('SELECT nombre, stock FROM productos WHERE activo = TRUE AND stock < 10 ORDER BY stock ASC')
    ).mappings().fetchall()

    return render_template('index.html',
                           total_productos=total_productos,
                           total_clientes=total_clientes,
                           total_ventas=total_ventas,
                           total_ingresos=total_ingresos,
                           ultimas_ventas=ultimas_ventas,
                           stock_bajo=stock_bajo)


# ─── Productos (ORM para listado, editar y desactivar; SP para crear) ────────

@app.route('/productos')
@login_required
def productos():
    prods = (Producto.query
             .join(Categoria, Producto.id_categoria == Categoria.id)
             .join(Proveedor, Producto.id_proveedor == Proveedor.id)
             .order_by(Producto.id).all())
    cats  = Categoria.query.order_by(Categoria.nombre).all()
    provs = Proveedor.query.filter_by(activo=True).order_by(Proveedor.nombre).all()
    return render_template('productos.html', productos=prods, categorias=cats, proveedores=provs)


@app.route('/productos/nuevo', methods=['POST'])
@roles_required('admin', 'gerente')
def producto_nuevo():
    nombre       = request.form.get('nombre', '').strip()
    descripcion  = request.form.get('descripcion', '').strip()
    precio       = request.form.get('precio', '0')
    stock        = request.form.get('stock', '0')
    id_categoria = request.form.get('id_categoria')
    id_proveedor = request.form.get('id_proveedor')
    try:
        row = db.session.execute(
            text('SELECT * FROM sp_crear_producto(:n, :d, :p, :s, :cat, :prov)'),
            {'n': nombre, 'd': descripcion or None, 'p': float(precio),
             's': int(stock), 'cat': int(id_categoria), 'prov': int(id_proveedor)}
        ).fetchone()
        db.session.commit()
        if row.nuevo_id > 0:
            flash(row.mensaje, 'success')
        else:
            flash(row.mensaje, 'danger')
    except Exception as e:
        db.session.rollback()
        flash(f'Error al crear producto: {e}', 'danger')
    return redirect(url_for('productos'))


@app.route('/productos/<int:pid>/editar', methods=['POST'])
@roles_required('admin', 'gerente')
def producto_editar(pid):
    producto = db.session.get(Producto, pid)
    if not producto:
        flash('Producto no encontrado.', 'warning')
        return redirect(url_for('productos'))
    try:
        producto.nombre       = request.form.get('nombre', '').strip()
        producto.descripcion  = request.form.get('descripcion', '').strip() or None
        producto.precio       = float(request.form.get('precio', '0'))
        producto.stock        = int(request.form.get('stock', '0'))
        producto.id_categoria = int(request.form.get('id_categoria'))
        producto.id_proveedor = int(request.form.get('id_proveedor'))
        db.session.commit()
        flash('Producto actualizado.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error al editar: {e}', 'danger')
    return redirect(url_for('productos'))


@app.route('/productos/<int:pid>/eliminar', methods=['POST'])
@roles_required('admin')
def producto_eliminar(pid):
    producto = db.session.get(Producto, pid)
    if not producto:
        flash('Producto no encontrado.', 'warning')
        return redirect(url_for('productos'))
    try:
        producto.activo = False
        db.session.commit()
        flash('Producto desactivado.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error al desactivar: {e}', 'danger')
    return redirect(url_for('productos'))


@app.route('/productos/<int:pid>/stock', methods=['POST'])
@roles_required('admin', 'gerente', 'bodeguero')
def producto_stock(pid):
    cantidad   = request.form.get('cantidad', '0')
    operacion  = request.form.get('operacion', 'agregar')
    try:
        row = db.session.execute(
            text('SELECT * FROM sp_actualizar_stock(:pid, :qty, :op)'),
            {'pid': pid, 'qty': int(cantidad), 'op': operacion}
        ).fetchone()
        db.session.commit()
        flash(row.mensaje, 'success' if row.exito else 'danger')
    except Exception as e:
        db.session.rollback()
        flash(f'Error: {e}', 'danger')
    return redirect(url_for('productos'))


# ─── Clientes (ORM para todo; SP para crear) ─────────────────────────────────

@app.route('/clientes')
@roles_required('admin', 'gerente', 'vendedor', 'cajero')
def clientes():
    lista = Cliente.query.order_by(Cliente.id).all()
    return render_template('clientes.html', clientes=lista)


@app.route('/clientes/nuevo', methods=['POST'])
@roles_required('admin', 'gerente', 'vendedor')
def cliente_nuevo():
    nombre    = request.form.get('nombre', '').strip()
    apellido  = request.form.get('apellido', '').strip()
    email     = request.form.get('email', '').strip()
    telefono  = request.form.get('telefono', '').strip()
    direccion = request.form.get('direccion', '').strip()
    try:
        row = db.session.execute(
            text('SELECT * FROM sp_crear_cliente(:n, :a, :e, :t, :d)'),
            {'n': nombre, 'a': apellido, 'e': email, 't': telefono, 'd': direccion}
        ).fetchone()
        db.session.commit()
        if row.nuevo_id > 0:
            flash(row.mensaje, 'success')
        else:
            flash(row.mensaje, 'danger')
    except Exception as e:
        db.session.rollback()
        flash(f'Error al registrar cliente: {e}', 'danger')
    return redirect(url_for('clientes'))


@app.route('/clientes/<int:cid>/editar', methods=['POST'])
@roles_required('admin', 'gerente', 'vendedor')
def cliente_editar(cid):
    cliente = db.session.get(Cliente, cid)
    if not cliente:
        flash('Cliente no encontrado.', 'warning')
        return redirect(url_for('clientes'))
    try:
        cliente.nombre    = request.form.get('nombre', '').strip()
        cliente.apellido  = request.form.get('apellido', '').strip()
        cliente.email     = request.form.get('email', '').strip() or None
        cliente.telefono  = request.form.get('telefono', '').strip() or None
        cliente.direccion = request.form.get('direccion', '').strip() or None
        db.session.commit()
        flash('Cliente actualizado.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error al actualizar: {e}', 'danger')
    return redirect(url_for('clientes'))


@app.route('/clientes/<int:cid>/eliminar', methods=['POST'])
@roles_required('admin')
def cliente_eliminar(cid):
    cliente = db.session.get(Cliente, cid)
    if not cliente:
        flash('Cliente no encontrado.', 'warning')
        return redirect(url_for('clientes'))
    try:
        db.session.delete(cliente)
        db.session.commit()
        flash('Cliente eliminado.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'No se puede eliminar: {e}', 'danger')
    return redirect(url_for('clientes'))


# ─── Ventas ──────────────────────────────────────────────────────────────────

@app.route('/ventas')
@roles_required('admin', 'gerente', 'vendedor', 'cajero')
def ventas():
    lista = db.session.execute(
        text('SELECT * FROM vista_ventas_detalle ORDER BY fecha DESC')
    ).mappings().fetchall()
    return render_template('ventas.html', ventas=lista)


@app.route('/ventas/nueva', methods=['GET', 'POST'])
@roles_required('admin', 'gerente', 'vendedor')
def venta_nueva():
    if request.method == 'POST':
        id_cliente   = request.form.get('id_cliente')
        id_empleado  = request.form.get('id_empleado')
        productos_ids = request.form.getlist('producto_id[]')
        cantidades    = request.form.getlist('cantidad[]')

        if not productos_ids or not id_cliente or not id_empleado:
            flash('Completa todos los campos.', 'warning')
            return redirect(url_for('venta_nueva'))

        items = [{'id_producto': int(p), 'cantidad': int(q)}
                 for p, q in zip(productos_ids, cantidades)]

        conn = get_raw_conn()
        conn.autocommit = True
        try:
            cur = conn.cursor()
            cur.execute(
                "CALL sp_registrar_venta(%s, %s, %s::jsonb, 0::integer, ''::text)",
                (int(id_cliente), int(id_empleado), json.dumps(items))
            )
            row = cur.fetchone()
            venta_id, mensaje = row[0], row[1]
            cur.close()
        except Exception as e:
            flash(f'Error — transacción revertida: {e}', 'danger')
            conn.close()
            return redirect(url_for('venta_nueva'))
        finally:
            conn.close()

        if venta_id > 0:
            flash(mensaje, 'success')
            return redirect(url_for('venta_detalle', vid=venta_id))
        else:
            flash(mensaje, 'danger')
            return redirect(url_for('venta_nueva'))

    clientes_list = db.session.execute(
        text('SELECT id, nombre, apellido FROM clientes ORDER BY nombre')
    ).mappings().fetchall()
    empleados_list = db.session.execute(
        text('SELECT id, nombre, apellido FROM empleados ORDER BY nombre')
    ).mappings().fetchall()
    prods_list = db.session.execute(
        text('''
            SELECT p.id, p.nombre, p.precio, p.stock, c.nombre AS categoria
            FROM productos p
            JOIN categorias c ON p.id_categoria = c.id
            WHERE p.activo = TRUE AND p.stock > 0
            ORDER BY p.nombre
        ''')
    ).mappings().fetchall()
    return render_template('venta_nueva.html',
                           clientes=clientes_list,
                           empleados=empleados_list,
                           productos=prods_list)


@app.route('/ventas/<int:vid>')
@roles_required('admin', 'gerente', 'vendedor', 'cajero')
def venta_detalle(vid):
    venta = db.session.execute(
        text('SELECT * FROM vista_ventas_detalle WHERE venta_id = :vid'), {'vid': vid}
    ).mappings().fetchone()
    if not venta:
        flash('Venta no encontrada.', 'warning')
        return redirect(url_for('ventas'))
    detalle = db.session.execute(
        text('''
            SELECT dv.cantidad, dv.precio_unitario, dv.subtotal, p.nombre
            FROM detalle_ventas dv
            JOIN productos p ON dv.id_producto = p.id
            WHERE dv.id_venta = :vid
        '''), {'vid': vid}
    ).mappings().fetchall()
    return render_template('venta_detalle.html', venta=venta, detalle=detalle)


@app.route('/ventas/<int:vid>/anular', methods=['POST'])
@roles_required('admin', 'gerente')
def venta_anular(vid):
    conn = get_raw_conn()
    conn.autocommit = True
    try:
        cur = conn.cursor()
        cur.execute(
            "CALL sp_anular_venta(%s, FALSE::boolean, ''::text)",
            (vid,)
        )
        row = cur.fetchone()
        exito, mensaje = row[0], row[1]
        cur.close()
        flash(mensaje, 'success' if exito else 'danger')
    except Exception as e:
        flash(f'Error: {e}', 'danger')
    finally:
        conn.close()
    return redirect(url_for('venta_detalle', vid=vid))


# ─── Reportes ────────────────────────────────────────────────────────────────

@app.route('/reportes')
@roles_required('admin', 'gerente')
def reportes():
    ventas_cliente = db.session.execute(text('''
        SELECT c.nombre, c.apellido,
               COUNT(v.id)   AS num_ventas,
               SUM(v.total)  AS total_compras,
               AVG(v.total)  AS promedio_venta,
               MAX(v.total)  AS venta_maxima
        FROM clientes c
        JOIN ventas v ON c.id = v.id_cliente
        GROUP BY c.id, c.nombre, c.apellido
        HAVING COUNT(v.id) > 0
        ORDER BY total_compras DESC
    ''')).mappings().fetchall()

    mas_vendidos = db.session.execute(text('''
        SELECT p.nombre, c.nombre AS categoria,
               SUM(dv.cantidad) AS total_vendido,
               SUM(dv.subtotal) AS ingresos_total
        FROM detalle_ventas dv
        JOIN productos p  ON dv.id_producto = p.id
        JOIN categorias c ON p.id_categoria = c.id
        GROUP BY p.id, p.nombre, c.nombre
        ORDER BY total_vendido DESC
        LIMIT 15
    ''')).mappings().fetchall()

    stock_bajo = db.session.execute(text('''
        SELECT nombre, stock, precio FROM productos
        WHERE activo = TRUE
          AND stock < (SELECT AVG(stock) FROM productos WHERE activo = TRUE)
        ORDER BY stock ASC
    ''')).mappings().fetchall()

    clientes_activos = db.session.execute(text('''
        SELECT c.id, c.nombre, c.apellido, c.email, c.telefono
        FROM clientes c
        WHERE EXISTS (SELECT 1 FROM ventas v WHERE v.id_cliente = c.id)
        ORDER BY c.nombre
    ''')).mappings().fetchall()

    ventas_mensuales = db.session.execute(text('''
        WITH ventas_mensuales AS (
            SELECT DATE_TRUNC(\'month\', fecha) AS mes,
                   COUNT(*)    AS num_ventas,
                   SUM(total)  AS total_mes,
                   AVG(total)  AS promedio_mes
            FROM ventas WHERE estado = \'completada\'
            GROUP BY DATE_TRUNC(\'month\', fecha)
        )
        SELECT mes, num_ventas, total_mes, promedio_mes
        FROM ventas_mensuales ORDER BY mes DESC
    ''')).mappings().fetchall()

    return render_template('reportes.html',
                           ventas_cliente=ventas_cliente,
                           mas_vendidos=mas_vendidos,
                           stock_bajo=stock_bajo,
                           clientes_activos=clientes_activos,
                           ventas_mensuales=ventas_mensuales)


@app.route('/reportes/exportar-csv')
@roles_required('admin', 'gerente')
def exportar_csv():
    rows = db.session.execute(text('''
        WITH ventas_mensuales AS (
            SELECT DATE_TRUNC(\'month\', fecha) AS mes,
                   COUNT(*)    AS num_ventas,
                   SUM(total)  AS total_mes,
                   AVG(total)  AS promedio_mes
            FROM ventas WHERE estado = \'completada\'
            GROUP BY DATE_TRUNC(\'month\', fecha)
        )
        SELECT mes, num_ventas, total_mes, promedio_mes
        FROM ventas_mensuales ORDER BY mes DESC
    ''')).mappings().fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Mes', 'Num. Ventas', 'Total (Q)', 'Promedio (Q)'])
    for r in rows:
        writer.writerow([
            r['mes'].strftime('%Y-%m') if r['mes'] else '',
            r['num_ventas'],
            f"{r['total_mes']:.2f}",
            f"{r['promedio_mes']:.2f}",
        ])
    output.seek(0)
    return Response(
        output.getvalue(),
        mimetype='text/csv',
        headers={'Content-Disposition': 'attachment; filename=ventas_mensuales.csv'}
    )


@app.route('/api/producto/<int:pid>')
@login_required
def api_producto(pid):
    prod = db.session.get(Producto, pid)
    if prod:
        return jsonify({'id': prod.id, 'nombre': prod.nombre,
                        'precio': float(prod.precio), 'stock': prod.stock})
    return jsonify({'error': 'not found'}), 404


if __name__ == '__main__':
    wait_for_db()
    seed_default_users()
    app.run(host='0.0.0.0', port=5000, debug=True)
