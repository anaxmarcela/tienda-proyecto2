import os
import csv
import io
import time
import psycopg2
import psycopg2.extras
from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify, Response)
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'dev_secret_key')

DB_CONFIG = {
    'host':     os.environ.get('DB_HOST', 'localhost'),
    'port':     os.environ.get('DB_PORT', '5432'),
    'dbname':   os.environ.get('DB_NAME', 'tienda_db'),
    'user':     os.environ.get('DB_USER', 'proy2'),
    'password': os.environ.get('DB_PASSWORD', 'secret'),
}


def get_db():
    conn = psycopg2.connect(**DB_CONFIG)
    return conn


def wait_for_db(retries=15, delay=2):
    for i in range(retries):
        try:
            conn = get_db()
            conn.close()
            print('Base de datos lista.')
            return
        except psycopg2.OperationalError:
            print(f'Esperando la base de datos... intento {i+1}/{retries}')
            time.sleep(delay)
    raise RuntimeError('No se pudo conectar a la base de datos.')


def seed_default_users():
    users = [
        ('admin',     'admin123',    'admin',   1),
        ('vendedor1', 'vendedor123', 'vendedor', 2),
        ('vendedor2', 'vendedor123', 'vendedor', 3),
    ]
    try:
        conn = get_db()
        conn.autocommit = True
        cur = conn.cursor()
        for username, password, rol, emp_id in users:
            cur.execute('SELECT id FROM usuarios WHERE username = %s', (username,))
            if not cur.fetchone():
                phash = generate_password_hash(password)
                cur.execute(
                    'INSERT INTO usuarios (username, password_hash, id_empleado, rol) VALUES (%s,%s,%s,%s)',
                    (username, phash, emp_id, rol)
                )
        cur.close()
        conn.close()
    except Exception as e:
        print(f'Error al crear usuarios por defecto: {e}')


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        try:
            conn = get_db()
            cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cur.execute('SELECT * FROM usuarios WHERE username = %s AND activo = TRUE', (username,))
            user = cur.fetchone()
            cur.close()
            conn.close()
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


@app.route('/')
@login_required
def index():
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute('SELECT COUNT(*) AS total FROM productos WHERE activo = TRUE')
    total_productos = cur.fetchone()['total']

    cur.execute('SELECT COUNT(*) AS total FROM clientes')
    total_clientes = cur.fetchone()['total']

    cur.execute("SELECT COUNT(*) AS total FROM ventas WHERE estado = 'completada'")
    total_ventas = cur.fetchone()['total']

    cur.execute("SELECT COALESCE(SUM(total), 0) AS total FROM ventas WHERE estado = 'completada'")
    total_ingresos = cur.fetchone()['total']

    cur.execute('SELECT * FROM vista_ventas_detalle ORDER BY fecha DESC LIMIT 5')
    ultimas_ventas = cur.fetchall()

    cur.execute('SELECT nombre, stock FROM productos WHERE activo = TRUE AND stock < 10 ORDER BY stock ASC')
    stock_bajo = cur.fetchall()

    cur.close()
    conn.close()
    return render_template('index.html',
                           total_productos=total_productos,
                           total_clientes=total_clientes,
                           total_ventas=total_ventas,
                           total_ingresos=total_ingresos,
                           ultimas_ventas=ultimas_ventas,
                           stock_bajo=stock_bajo)


@app.route('/productos')
@login_required
def productos():
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute('''
        SELECT p.*, c.nombre AS categoria, pr.nombre AS proveedor
        FROM productos p
        JOIN categorias c  ON p.id_categoria = c.id
        JOIN proveedores pr ON p.id_proveedor = pr.id
        ORDER BY p.id
    ''')
    prods = cur.fetchall()
    cur.execute('SELECT id, nombre FROM categorias ORDER BY nombre')
    cats = cur.fetchall()
    cur.execute('SELECT id, nombre FROM proveedores WHERE activo = TRUE ORDER BY nombre')
    provs = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('productos.html', productos=prods, categorias=cats, proveedores=provs)


@app.route('/productos/nuevo', methods=['POST'])
@login_required
def producto_nuevo():
    nombre = request.form.get('nombre', '').strip()
    descripcion = request.form.get('descripcion', '').strip()
    precio = request.form.get('precio', '0')
    stock = request.form.get('stock', '0')
    id_categoria = request.form.get('id_categoria')
    id_proveedor = request.form.get('id_proveedor')
    try:
        conn = get_db()
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute(
            'INSERT INTO productos (nombre, descripcion, precio, stock, id_categoria, id_proveedor) VALUES (%s,%s,%s,%s,%s,%s)',
            (nombre, descripcion, float(precio), int(stock), int(id_categoria), int(id_proveedor))
        )
        cur.close()
        conn.close()
        flash('Producto creado correctamente.', 'success')
    except Exception as e:
        flash(f'Error al crear producto: {e}', 'danger')
    return redirect(url_for('productos'))


@app.route('/productos/<int:pid>/editar', methods=['POST'])
@login_required
def producto_editar(pid):
    nombre = request.form.get('nombre', '').strip()
    descripcion = request.form.get('descripcion', '').strip()
    precio = request.form.get('precio', '0')
    stock = request.form.get('stock', '0')
    id_categoria = request.form.get('id_categoria')
    id_proveedor = request.form.get('id_proveedor')
    try:
        conn = get_db()
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute('''
            UPDATE productos SET nombre=%s, descripcion=%s, precio=%s, stock=%s,
            id_categoria=%s, id_proveedor=%s WHERE id=%s
        ''', (nombre, descripcion, float(precio), int(stock), int(id_categoria), int(id_proveedor), pid))
        cur.close()
        conn.close()
        flash('Producto actualizado.', 'success')
    except Exception as e:
        flash(f'Error al editar: {e}', 'danger')
    return redirect(url_for('productos'))


@app.route('/productos/<int:pid>/eliminar', methods=['POST'])
@login_required
def producto_eliminar(pid):
    try:
        conn = get_db()
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute('UPDATE productos SET activo = FALSE WHERE id = %s', (pid,))
        cur.close()
        conn.close()
        flash('Producto desactivado.', 'success')
    except Exception as e:
        flash(f'Error al desactivar: {e}', 'danger')
    return redirect(url_for('productos'))


@app.route('/clientes')
@login_required
def clientes():
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute('SELECT * FROM clientes ORDER BY id')
    lista = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('clientes.html', clientes=lista)


@app.route('/clientes/nuevo', methods=['POST'])
@login_required
def cliente_nuevo():
    nombre = request.form.get('nombre', '').strip()
    apellido = request.form.get('apellido', '').strip()
    email = request.form.get('email', '').strip() or None
    telefono = request.form.get('telefono', '').strip() or None
    direccion = request.form.get('direccion', '').strip() or None
    try:
        conn = get_db()
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute(
            'INSERT INTO clientes (nombre, apellido, email, telefono, direccion) VALUES (%s,%s,%s,%s,%s)',
            (nombre, apellido, email, telefono, direccion)
        )
        cur.close()
        conn.close()
        flash('Cliente registrado.', 'success')
    except Exception as e:
        flash(f'Error al registrar cliente: {e}', 'danger')
    return redirect(url_for('clientes'))


@app.route('/clientes/<int:cid>/editar', methods=['POST'])
@login_required
def cliente_editar(cid):
    nombre = request.form.get('nombre', '').strip()
    apellido = request.form.get('apellido', '').strip()
    email = request.form.get('email', '').strip() or None
    telefono = request.form.get('telefono', '').strip() or None
    direccion = request.form.get('direccion', '').strip() or None
    try:
        conn = get_db()
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute('''
            UPDATE clientes SET nombre=%s, apellido=%s, email=%s, telefono=%s, direccion=%s
            WHERE id=%s
        ''', (nombre, apellido, email, telefono, direccion, cid))
        cur.close()
        conn.close()
        flash('Cliente actualizado.', 'success')
    except Exception as e:
        flash(f'Error al actualizar: {e}', 'danger')
    return redirect(url_for('clientes'))


@app.route('/clientes/<int:cid>/eliminar', methods=['POST'])
@login_required
def cliente_eliminar(cid):
    try:
        conn = get_db()
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute('DELETE FROM clientes WHERE id = %s', (cid,))
        cur.close()
        conn.close()
        flash('Cliente eliminado.', 'success')
    except Exception as e:
        flash(f'No se puede eliminar: {e}', 'danger')
    return redirect(url_for('clientes'))


@app.route('/ventas')
@login_required
def ventas():
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute('SELECT * FROM vista_ventas_detalle ORDER BY fecha DESC')
    lista = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('ventas.html', ventas=lista)


@app.route('/ventas/nueva', methods=['GET', 'POST'])
@login_required
def venta_nueva():
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    if request.method == 'POST':
        id_cliente = request.form.get('id_cliente')
        id_empleado = request.form.get('id_empleado')
        productos_ids = request.form.getlist('producto_id[]')
        cantidades = request.form.getlist('cantidad[]')

        if not productos_ids or not id_cliente or not id_empleado:
            flash('Completa todos los campos.', 'warning')
            cur.execute('SELECT id, nombre FROM clientes ORDER BY nombre')
            clientes = cur.fetchall()
            cur.execute('SELECT id, nombre, apellido FROM empleados ORDER BY nombre')
            empleados = cur.fetchall()
            cur.execute('''
                SELECT p.id, p.nombre, p.precio, p.stock, c.nombre AS categoria
                FROM productos p
                JOIN categorias c ON p.id_categoria = c.id
                WHERE p.activo = TRUE AND p.stock > 0
                ORDER BY p.nombre
            ''')
            prods = cur.fetchall()
            cur.close()
            conn.close()
            return render_template('venta_nueva.html', clientes=clientes, empleados=empleados, productos=prods)

        conn.autocommit = True
        try:
            cur.execute('BEGIN')
            cur.execute(
                'INSERT INTO ventas (id_cliente, id_empleado, total) VALUES (%s, %s, 0) RETURNING id',
                (int(id_cliente), int(id_empleado))
            )
            venta_id = cur.fetchone()['id']
            total = 0
            for pid, qty in zip(productos_ids, cantidades):
                pid = int(pid)
                qty = int(qty)
                cur.execute('SELECT precio, stock FROM productos WHERE id = %s FOR UPDATE', (pid,))
                prod = cur.fetchone()
                if prod['stock'] < qty:
                    raise Exception(f'Stock insuficiente para producto ID {pid}')
                subtotal = float(prod['precio']) * qty
                total += subtotal
                cur.execute(
                    'INSERT INTO detalle_ventas (id_venta, id_producto, cantidad, precio_unitario, subtotal) VALUES (%s,%s,%s,%s,%s)',
                    (venta_id, pid, qty, float(prod['precio']), subtotal)
                )
                cur.execute('UPDATE productos SET stock = stock - %s WHERE id = %s', (qty, pid))
            cur.execute('UPDATE ventas SET total = %s WHERE id = %s', (total, venta_id))
            cur.execute('COMMIT')
            flash('Venta registrada correctamente.', 'success')
            cur.close()
            conn.close()
            return redirect(url_for('venta_detalle', vid=venta_id))
        except Exception as e:
            cur.execute('ROLLBACK')
            flash(f'Error — transacción revertida: {e}', 'danger')
            cur.close()
            conn.close()
            return redirect(url_for('venta_nueva'))

    cur.execute('SELECT id, nombre, apellido FROM clientes ORDER BY nombre')
    clientes = cur.fetchall()
    cur.execute('SELECT id, nombre, apellido FROM empleados ORDER BY nombre')
    empleados = cur.fetchall()
    cur.execute('''
        SELECT p.id, p.nombre, p.precio, p.stock, c.nombre AS categoria
        FROM productos p
        JOIN categorias c ON p.id_categoria = c.id
        WHERE p.activo = TRUE AND p.stock > 0
        ORDER BY p.nombre
    ''')
    prods = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('venta_nueva.html', clientes=clientes, empleados=empleados, productos=prods)


@app.route('/ventas/<int:vid>')
@login_required
def venta_detalle(vid):
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute('SELECT * FROM vista_ventas_detalle WHERE venta_id = %s', (vid,))
    venta = cur.fetchone()
    if not venta:
        flash('Venta no encontrada.', 'warning')
        cur.close()
        conn.close()
        return redirect(url_for('ventas'))
    cur.execute('''
        SELECT dv.cantidad, dv.precio_unitario, dv.subtotal, p.nombre
        FROM detalle_ventas dv
        JOIN productos p ON dv.id_producto = p.id
        WHERE dv.id_venta = %s
    ''', (vid,))
    detalle = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('venta_detalle.html', venta=venta, detalle=detalle)


@app.route('/reportes')
@login_required
def reportes():
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

    cur.execute('''
        SELECT c.nombre, c.apellido,
               COUNT(v.id) AS num_ventas,
               SUM(v.total) AS total_compras,
               AVG(v.total) AS promedio_venta,
               MAX(v.total) AS venta_maxima
        FROM clientes c
        JOIN ventas v ON c.id = v.id_cliente
        GROUP BY c.id, c.nombre, c.apellido
        HAVING COUNT(v.id) > 0
        ORDER BY total_compras DESC
    ''')
    ventas_cliente = cur.fetchall()

    cur.execute('''
        SELECT p.nombre, c.nombre AS categoria,
               SUM(dv.cantidad) AS total_vendido,
               SUM(dv.subtotal) AS ingresos_total
        FROM detalle_ventas dv
        JOIN productos p ON dv.id_producto = p.id
        JOIN categorias c ON p.id_categoria = c.id
        GROUP BY p.id, p.nombre, c.nombre
        ORDER BY total_vendido DESC
        LIMIT 15
    ''')
    mas_vendidos = cur.fetchall()

    cur.execute('''
        SELECT nombre, stock, precio
        FROM productos
        WHERE activo = TRUE
          AND stock < (SELECT AVG(stock) FROM productos WHERE activo = TRUE)
        ORDER BY stock ASC
    ''')
    stock_bajo = cur.fetchall()

    cur.execute('''
        SELECT c.id, c.nombre, c.apellido, c.email, c.telefono
        FROM clientes c
        WHERE EXISTS (
            SELECT 1 FROM ventas v WHERE v.id_cliente = c.id
        )
        ORDER BY c.nombre
    ''')
    clientes_activos = cur.fetchall()

    cur.execute('''
        WITH ventas_mensuales AS (
            SELECT DATE_TRUNC('month', fecha) AS mes,
                   COUNT(*) AS num_ventas,
                   SUM(total) AS total_mes,
                   AVG(total) AS promedio_mes
            FROM ventas
            WHERE estado = 'completada'
            GROUP BY DATE_TRUNC('month', fecha)
        )
        SELECT mes, num_ventas, total_mes, promedio_mes
        FROM ventas_mensuales
        ORDER BY mes DESC
    ''')
    ventas_mensuales = cur.fetchall()

    cur.close()
    conn.close()
    return render_template('reportes.html',
                           ventas_cliente=ventas_cliente,
                           mas_vendidos=mas_vendidos,
                           stock_bajo=stock_bajo,
                           clientes_activos=clientes_activos,
                           ventas_mensuales=ventas_mensuales)


@app.route('/reportes/exportar-csv')
@login_required
def exportar_csv():
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute('''
        WITH ventas_mensuales AS (
            SELECT DATE_TRUNC('month', fecha) AS mes,
                   COUNT(*) AS num_ventas,
                   SUM(total) AS total_mes,
                   AVG(total) AS promedio_mes
            FROM ventas
            WHERE estado = 'completada'
            GROUP BY DATE_TRUNC('month', fecha)
        )
        SELECT mes, num_ventas, total_mes, promedio_mes
        FROM ventas_mensuales
        ORDER BY mes DESC
    ''')
    rows = cur.fetchall()
    cur.close()
    conn.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Mes', 'Num. Ventas', 'Total (Q)', 'Promedio (Q)'])
    for r in rows:
        writer.writerow([
            r['mes'].strftime('%Y-%m') if r['mes'] else '',
            r['num_ventas'],
            f"{r['total_mes']:.2f}",
            f"{r['promedio_mes']:.2f}"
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
    conn = get_db()
    cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
    cur.execute('SELECT id, nombre, precio, stock FROM productos WHERE id = %s', (pid,))
    prod = cur.fetchone()
    cur.close()
    conn.close()
    if prod:
        return jsonify({'id': prod['id'], 'nombre': prod['nombre'],
                        'precio': float(prod['precio']), 'stock': prod['stock']})
    return jsonify({'error': 'not found'}), 404


if __name__ == '__main__':
    wait_for_db()
    seed_default_users()
    app.run(host='0.0.0.0', port=5000, debug=True)
