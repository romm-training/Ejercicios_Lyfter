# Ejercicio Extra de Authorization

API con Flask y SQLAlchemy para usuarios y contactos, con autenticación JWT (RS256), refresh tokens con rotación e historial de inicios de sesión.

## Requisitos

- Python 3.11 o superior
- PostgreSQL
- OpenSSL

## Cómo correr la aplicación

1. **Crear la base de datos vacía** en PostgreSQL, por ejemplo `EjercicioExtraDeAuthorization`.

2. **Crear el entorno virtual e instalar dependencias** (PowerShell, desde la raíz del proyecto):
   ```powershell
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements.txt
   ```

3. **Generar el par de llaves RS256** (están en `.gitignore`, no vienen en el repositorio):
   ```powershell
   mkdir infrastructure\keys
   openssl genrsa -out infrastructure\keys\private.pem 2048
   openssl rsa -in infrastructure\keys\private.pem -pubout -out infrastructure\keys\public.pem
   ```

4. **Crear el `.env`** copiando `.env.example` y ajustando `DATABASE_URL` con su usuario, contraseña y base de datos:
   ```
   DATABASE_URL=postgresql+psycopg2://USUARIO:CLAVE@localhost:5432/EjercicioExtraDeAuthorization
   JWT_PRIVATE_KEY_PATH=infrastructure\keys\private.pem
   JWT_PUBLIC_KEY_PATH=infrastructure\keys\public.pem
   ACCESS_TOKEN_EXPIRES_MINUTES=15
   REFRESH_TOKEN_EXPIRES_DAYS=7
   ```

5. **Crear las tablas** con las migraciones de Alembic (tablas iniciales y `login_history`):
   ```powershell
   alembic upgrade head
   ```
   Crea las tablas `user`, `contact`, `refresh_token` y `login_history`.

6. **Levantar el servidor:**
   ```powershell
   python app.py
   ```
   Queda en `http://127.0.0.1:5000`. Los endpoints cuelgan de `/api/v1`.

## Prueba rápida

1. Crear usuario: `POST /api/v1/users` con `{"username": "usuario1", "password": "clave12345"}`. El usuario debe tener al menos 5 caracteres y la contraseña al menos 8.
2. Iniciar sesión: `POST /api/v1/login` con los mismos datos. Devuelve `access_token` y `refresh_token`.
3. Usar el access token en las rutas protegidas: `Authorization: Bearer <access_token>`.
4. Renovar o cerrar sesión: `POST /api/v1/refresh` y `POST /api/v1/logout` con `{"refresh_token": "..."}`.

## Rutas de administrador

Los usuarios nuevos se crean con rol `user`. Las rutas de admin son listar o ver usuarios, borrar usuarios y contactos, y `/login-history/<id>`. Para probarlas hay que promover un usuario a mano:

```sql
UPDATE "user" SET role = 'admin' WHERE username = 'usuario1';
```

Después hay que volver a iniciar sesión, porque el rol va dentro del token.

## Notas

- `/health` no está disponible: está definida después de `app.run` en `app.py`, por lo que no se registra.
- Si `alembic upgrade head` falla por conexión, revisar `DATABASE_URL` en el `.env`.
