-- PROYECTO 3
-- Seguridad: 5 roles con permisos granulares
-- Marcela Ordoñez 24993

DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rol_admin')     THEN CREATE ROLE rol_admin;     END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rol_gerente')   THEN CREATE ROLE rol_gerente;   END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rol_vendedor')  THEN CREATE ROLE rol_vendedor;  END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rol_cajero')    THEN CREATE ROLE rol_cajero;    END IF;
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'rol_bodeguero') THEN CREATE ROLE rol_bodeguero; END IF;
END $$;

GRANT CONNECT ON DATABASE tienda_db TO rol_admin, rol_gerente, rol_vendedor, rol_cajero, rol_bodeguero;
GRANT USAGE  ON SCHEMA public TO rol_admin, rol_gerente, rol_vendedor, rol_cajero, rol_bodeguero;

-- rol_admin: acceso total
GRANT ALL PRIVILEGES ON ALL TABLES    IN SCHEMA public TO rol_admin;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA public TO rol_admin;
GRANT EXECUTE        ON ALL FUNCTIONS IN SCHEMA public TO rol_admin;

-- rol_gerente: lectura completa + escritura en ventas, productos, clientes
GRANT SELECT ON ALL TABLES IN SCHEMA public TO rol_gerente;
GRANT INSERT, UPDATE ON ventas, detalle_ventas, productos, clientes TO rol_gerente;
GRANT USAGE  ON ALL SEQUENCES IN SCHEMA public TO rol_gerente;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO rol_gerente;

-- rol_vendedor: puede vender y registrar clientes
GRANT SELECT ON categorias, proveedores, empleados, productos, clientes, usuarios TO rol_vendedor;
GRANT INSERT, SELECT ON ventas, detalle_ventas TO rol_vendedor;
GRANT INSERT, UPDATE ON clientes TO rol_vendedor;
GRANT UPDATE (stock) ON productos TO rol_vendedor;
GRANT USAGE ON SEQUENCE ventas_id_seq, detalle_ventas_id_seq, clientes_id_seq TO rol_vendedor;
GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA public TO rol_vendedor;

-- rol_cajero: solo puede ver ventas y actualizar estado
GRANT SELECT ON ventas, detalle_ventas, clientes, productos, empleados TO rol_cajero;
GRANT UPDATE (estado) ON ventas TO rol_cajero;

-- rol_bodeguero: gestiona inventario de productos
GRANT SELECT ON productos, categorias, proveedores TO rol_bodeguero;
GRANT UPDATE (stock, activo) ON productos TO rol_bodeguero;

-- Otorgar todos los roles al usuario de la aplicación (proy3)
GRANT rol_admin     TO proy3 WITH ADMIN OPTION;
GRANT rol_gerente   TO proy3;
GRANT rol_vendedor  TO proy3;
GRANT rol_cajero    TO proy3;
GRANT rol_bodeguero TO proy3;
