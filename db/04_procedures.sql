-- PROYECTO 3
-- Stored Procedures y Functions
-- Marcela Ordoñez 24993

-- Procedure 1: sp_registrar_venta
-- Registra una venta completa con detalle y descuenta stock.
-- Usa transacción con COMMIT / ROLLBACK.
-- Parámetros INOUT: p_venta_id, p_mensaje
CREATE OR REPLACE PROCEDURE sp_registrar_venta(
    IN     p_id_cliente  INTEGER,
    IN     p_id_empleado INTEGER,
    IN     p_items       JSONB,
    INOUT  p_venta_id    INTEGER DEFAULT -1,
    INOUT  p_mensaje     TEXT    DEFAULT ''
)
LANGUAGE plpgsql AS $$
DECLARE
    v_item        JSONB;
    v_producto_id INTEGER;
    v_cantidad    INTEGER;
    v_precio      NUMERIC(10,2);
    v_stock       INTEGER;
    v_subtotal    NUMERIC(10,2);
    v_total       NUMERIC(10,2) := 0;
BEGIN
    INSERT INTO ventas (id_cliente, id_empleado, total)
    VALUES (p_id_cliente, p_id_empleado, 0)
    RETURNING id INTO p_venta_id;

    FOR v_item IN SELECT * FROM jsonb_array_elements(p_items) LOOP
        v_producto_id := (v_item->>'id_producto')::INTEGER;
        v_cantidad    := (v_item->>'cantidad')::INTEGER;

        SELECT precio, stock INTO v_precio, v_stock
        FROM productos WHERE id = v_producto_id FOR UPDATE;

        IF NOT FOUND THEN
            RAISE EXCEPTION 'Producto ID % no encontrado', v_producto_id;
        END IF;

        IF v_stock < v_cantidad THEN
            RAISE EXCEPTION 'Stock insuficiente para producto ID %. Disponible: %, solicitado: %',
                v_producto_id, v_stock, v_cantidad;
        END IF;

        v_subtotal := v_precio * v_cantidad;
        v_total    := v_total + v_subtotal;

        INSERT INTO detalle_ventas (id_venta, id_producto, cantidad, precio_unitario, subtotal)
        VALUES (p_venta_id, v_producto_id, v_cantidad, v_precio, v_subtotal);

        UPDATE productos SET stock = stock - v_cantidad WHERE id = v_producto_id;
    END LOOP;

    UPDATE ventas SET total = v_total WHERE id = p_venta_id;
    p_mensaje := 'Venta #' || p_venta_id || ' registrada. Total: Q' || v_total;
    COMMIT;

EXCEPTION WHEN OTHERS THEN
    ROLLBACK;
    p_venta_id := -1;
    p_mensaje  := 'Error: ' || SQLERRM;
END;
$$;

-- PRocedure 2: sp_anular_venta
-- Anula una venta y restaura el stock de cada producto.
-- Usa transacción con COMMIT / ROLLBACK.
-- Parámetros INOUT: p_exito, p_mensaje
CREATE OR REPLACE PROCEDURE sp_anular_venta(
    IN    p_venta_id INTEGER,
    INOUT p_exito    BOOLEAN DEFAULT FALSE,
    INOUT p_mensaje  TEXT    DEFAULT ''
)
LANGUAGE plpgsql AS $$
DECLARE
    v_estado  VARCHAR(20);
    v_detalle RECORD;
BEGIN
    SELECT estado INTO v_estado FROM ventas WHERE id = p_venta_id FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Venta ID % no encontrada', p_venta_id;
    END IF;

    IF v_estado = 'anulada' THEN
        RAISE EXCEPTION 'La venta #% ya está anulada', p_venta_id;
    END IF;

    FOR v_detalle IN
        SELECT id_producto, cantidad FROM detalle_ventas WHERE id_venta = p_venta_id
    LOOP
        UPDATE productos SET stock = stock + v_detalle.cantidad
        WHERE id = v_detalle.id_producto;
    END LOOP;

    UPDATE ventas SET estado = 'anulada' WHERE id = p_venta_id;

    p_exito   := TRUE;
    p_mensaje := 'Venta #' || p_venta_id || ' anulada. Stock restaurado.';
    COMMIT;

EXCEPTION WHEN OTHERS THEN
    ROLLBACK;
    p_exito   := FALSE;
    p_mensaje := 'Error: ' || SQLERRM;
END;
$$;

-- Function 3: sp_actualizar_stock
-- Agrega o resta stock de un producto con validación.
-- Parámetros de entrada: p_id_producto, p_cantidad, p_operacion
-- Retorna: exito, mensaje
CREATE OR REPLACE FUNCTION sp_actualizar_stock(
    p_id_producto INTEGER,
    p_cantidad    INTEGER,
    p_operacion   VARCHAR(10)
)
RETURNS TABLE(exito BOOLEAN, mensaje TEXT)
LANGUAGE plpgsql AS $$
DECLARE
    v_stock_actual INTEGER;
    v_nuevo_stock  INTEGER;
BEGIN
    SELECT stock INTO v_stock_actual FROM productos WHERE id = p_id_producto;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, ('Producto ID ' || p_id_producto || ' no encontrado.')::TEXT;
        RETURN;
    END IF;

    IF p_cantidad <= 0 THEN
        RETURN QUERY SELECT FALSE, 'La cantidad debe ser mayor a cero.'::TEXT;
        RETURN;
    END IF;

    IF p_operacion = 'restar' THEN
        IF v_stock_actual < p_cantidad THEN
            RETURN QUERY SELECT FALSE,
                ('Stock insuficiente. Disponible: ' || v_stock_actual || ' unidades.')::TEXT;
            RETURN;
        END IF;
        v_nuevo_stock := v_stock_actual - p_cantidad;
    ELSIF p_operacion = 'agregar' THEN
        v_nuevo_stock := v_stock_actual + p_cantidad;
    ELSE
        RETURN QUERY SELECT FALSE, 'Operación no válida. Use ''agregar'' o ''restar''.'::TEXT;
        RETURN;
    END IF;

    UPDATE productos SET stock = v_nuevo_stock WHERE id = p_id_producto;
    RETURN QUERY SELECT TRUE,
        ('Stock actualizado correctamente a ' || v_nuevo_stock || ' unidades.')::TEXT;

EXCEPTION WHEN OTHERS THEN
    RETURN QUERY SELECT FALSE, ('Error inesperado: ' || SQLERRM)::TEXT;
END;
$$;

-- Function 4: sp_crear_producto
-- Inserta un nuevo producto con validaciones.
-- Retorna: nuevo_id, mensaje 
CREATE OR REPLACE FUNCTION sp_crear_producto(
    p_nombre       VARCHAR(150),
    p_descripcion  TEXT,
    p_precio       NUMERIC(10,2),
    p_stock        INTEGER,
    p_id_categoria INTEGER,
    p_id_proveedor INTEGER
)
RETURNS TABLE(nuevo_id INTEGER, mensaje TEXT)
LANGUAGE plpgsql AS $$
DECLARE
    v_id INTEGER;
BEGIN
    IF p_precio < 0 THEN
        RAISE EXCEPTION 'El precio no puede ser negativo';
    END IF;
    IF p_stock < 0 THEN
        RAISE EXCEPTION 'El stock no puede ser negativo';
    END IF;
    IF trim(p_nombre) = '' THEN
        RAISE EXCEPTION 'El nombre del producto es requerido';
    END IF;

    INSERT INTO productos (nombre, descripcion, precio, stock, id_categoria, id_proveedor)
    VALUES (trim(p_nombre), p_descripcion, p_precio, p_stock, p_id_categoria, p_id_proveedor)
    RETURNING id INTO v_id;

    RETURN QUERY SELECT v_id,
        ('Producto "' || p_nombre || '" creado con ID ' || v_id)::TEXT;

EXCEPTION WHEN OTHERS THEN
    RETURN QUERY SELECT -1::INTEGER, ('Error: ' || SQLERRM)::TEXT;
END;
$$;

-- Function 5: sp_crear_cliente
-- Inserta un nuevo cliente con validaciones.
-- Retorna: nuevo_id, mensaje 
CREATE OR REPLACE FUNCTION sp_crear_cliente(
    p_nombre    VARCHAR(100),
    p_apellido  VARCHAR(100),
    p_email     VARCHAR(150),
    p_telefono  VARCHAR(20),
    p_direccion TEXT
)
RETURNS TABLE(nuevo_id INTEGER, mensaje TEXT)
LANGUAGE plpgsql AS $$
DECLARE
    v_id INTEGER;
BEGIN
    IF p_nombre IS NULL OR trim(p_nombre) = '' THEN
        RAISE EXCEPTION 'El nombre del cliente es requerido';
    END IF;
    IF p_apellido IS NULL OR trim(p_apellido) = '' THEN
        RAISE EXCEPTION 'El apellido del cliente es requerido';
    END IF;

    INSERT INTO clientes (nombre, apellido, email, telefono, direccion)
    VALUES (
        trim(p_nombre),
        trim(p_apellido),
        NULLIF(trim(p_email), ''),
        NULLIF(trim(p_telefono), ''),
        NULLIF(trim(p_direccion), '')
    )
    RETURNING id INTO v_id;

    RETURN QUERY SELECT v_id,
        ('Cliente "' || p_nombre || ' ' || p_apellido || '" registrado con ID ' || v_id)::TEXT;

EXCEPTION WHEN OTHERS THEN
    RETURN QUERY SELECT -1::INTEGER, ('Error: ' || SQLERRM)::TEXT;
END;
$$;
