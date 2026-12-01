# Guía paso a paso: API Flask en capas con autenticación y autorización JWT

Guía para construir desde cero un proyecto de este tipo: Flask + SQLAlchemy + Pydantic + JWT (RS256), con CRUD por capas, roles, refresh tokens con rotación y una feature de documentos con líneas de detalle. No contiene código de la solución: solo el orden correcto, las decisiones y las piezas técnicas necesarias.

**Cómo leer las "Referencias exactas":** cada sección incluye una tabla `Símbolo → módulo desde el que se importa`. Es lo que necesitas para escribir los `import` correctos sin buscar en la documentación. Cuando un símbolo es un método de un objeto (ej. `session.add`), la tabla indica de qué objeto sale. Requiere **Python 3.11 o superior** (por `enum.StrEnum`).

---

## Nombres de ejemplo de esta guía (reemplázalos por los de tu dominio)

La guía enseña una **estructura** que sirve para cualquier proyecto. Para poder dar pasos concretos usa cuatro entidades de ejemplo. Cada una representa un **papel**; en tu proyecto les pones el nombre que corresponda.

| Nombre en la guía | Papel que cumple | Ejemplo en otro dominio |
|---|---|---|
| `Actor` | La entidad que **inicia sesión** (tiene `username`, contraseña hasheada y `role`) | `User`, `Employee`, `Customer` |
| `Item` | Entidad **independiente** con CRUD simple (no depende de otra) | `Book`, `Course`, `Room` |
| `Document` | Entidad **cabecera** que pertenece a un `Actor` (relación 1-N) y contiene líneas | `Order`, `Reservation`, `Invoice` |
| `DocumentLine` | **Línea de detalle**: pertenece a un `Document` y apunta a un `Item` | `OrderLine`, `Enrollment` |

**Cómo adaptar la guía a tu proyecto:**
1. Decide qué entidad de tu dominio cumple cada papel (si no necesitas cabecera/línea, omite esas dos y quédate con las otras).
2. Mantén la misma convención en todos los nombres derivados: `Actor` → `actor_model.py`, `ActorDTO`, `ActorService`, `ActorRepository`, `actor_routes.py`, tabla `actor`, columna `actor_id`.
3. Cada vez que la guía diga `Item`, `Document` o `Actor`, escribe el nombre de **tu** entidad. Los nombres de las piezas técnicas (`UnitOfWork`, `JwtSigner`, `AuthenticationGuard`, `Base`...) no se cambian.
4. Para agregar una entidad nueva repite, en orden: modelo (sección 4), migración (4.1), DTOs (5), repositorio (8), servicio (9), rutas (11) y su línea en `app.py`.

---

## 0. Principios que guían toda la guía

- **S (Single Responsibility):** un archivo/clase = una razón para cambiar. Una entidad por archivo, nombrado `<entidad>_<capa>.py`.
- **O (Open/Closed):** agregar una entidad nueva = agregar archivos nuevos, no modificar los existentes (salvo la composición en `app.py` y el `UnitOfWork`).
- **L (Liskov):** cualquier implementación de un protocolo debe poder sustituir a otra sin que el servicio se entere (ej. cambiar Werkzeug por argon2).
- **I (Interface Segregation):** protocolos pequeños y específicos (firmar ≠ verificar; el verificador nunca ve la llave privada).
- **D (Dependency Inversion):** los servicios dependen de protocolos, nunca de Werkzeug, PyJWT ni Flask. Solo `app.py` conoce las clases concretas.
- Regla de dependencias (siempre hacia adentro): `routes → services → repositories → models`. Una capa nunca importa de una capa superior.
- Nunca confiar en el cliente: lo que el servidor puede calcular o decidir (rol, `actor_id`, totales, precios) jamás se acepta en el body.

---

## 1. Preparación del entorno

1. Crear el proyecto y un entorno virtual (`python -m venv .venv`) y activarlo (Windows: `.venv\Scripts\activate`).
2. Crear `.gitignore` **antes del primer commit** con: `.venv/`, `.env`, `__pycache__/`, `*.pem`, `keys/`, `infrastructure/keys/`.
3. Instalar dependencias (`pip install ...`) y congelarlas en `requirements.txt` (`pip freeze > requirements.txt`):

| Paquete (nombre en `pip`) | Se importa como | Para qué |
|---|---|---|
| `Flask` | `flask` | Framework web |
| `SQLAlchemy` (2.x) | `sqlalchemy`, `sqlalchemy.orm`, `sqlalchemy.exc` | ORM |
| `psycopg2-binary` | (no se importa; SQLAlchemy lo usa por la URL `postgresql+psycopg2://`) | Driver de PostgreSQL (o el driver de tu motor) |
| `alembic` | `alembic` (en `env.py` y migraciones) | Migraciones del esquema de la base de datos (sección 4.1) |
| `pydantic` (v2) | `pydantic` | Validación y serialización de DTOs |
| `PyJWT` | `jwt` (¡ojo: el paquete se instala como `PyJWT` pero se importa como `jwt`!) | Crear/verificar JWT |
| `cryptography` | (no se importa; PyJWT la usa internamente) | Requerida por PyJWT para RS256 |
| `python-dotenv` | `dotenv` | Cargar `.env` |
| `Werkzeug` | `werkzeug` | Viene con Flask; se usa `werkzeug.security` para hashear contraseñas |

   Librerías de la biblioteca estándar que se usan en el proyecto: `enum`, `typing`, `datetime`, `decimal`, `uuid`, `functools`, `pathlib`, `os`, `logging`, `collections.abc`.

4. Crear `.env` (nunca se commitea ni se imprime) con: `DATABASE_URL`, `JWT_PRIVATE_KEY_PATH`, `JWT_PUBLIC_KEY_PATH`, y opcionales `ACCESS_TOKEN_EXPIRES_MINUTES`, `REFRESH_TOKEN_EXPIRES_DAYS`.
5. Crear un `.env.example` (sin valores reales) y un `README.md` con los comandos de setup/ejecución.
6. Generar el par de llaves RS256 con `openssl` (RSA 3072), guardadas en `infrastructure/keys/`. Verificar con `git check-ignore -v` que están ignoradas.

   Crear la carpeta:

   ```
   mkdir -p infrastructure/keys
   ```

   Generar la llave privada (RSA 3072 bits, formato PEM):

   ```
   openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out infrastructure/keys/private.pem
   ```

   Derivar la llave pública a partir de la privada:

   ```
   openssl rsa -in infrastructure/keys/private.pem -pubout -out infrastructure/keys/public.pem
   ```

   Verificar que ambas son válidas (opcional):

   ```
   openssl rsa -in infrastructure/keys/private.pem -check -noout
   openssl rsa -pubin -in infrastructure/keys/public.pem -text -noout
   ```

   Verificar que están ignoradas por git:

   ```
   git check-ignore -v infrastructure/keys/private.pem infrastructure/keys/public.pem
   ```

   Notas:
   - En PowerShell, reemplazar `mkdir -p infrastructure/keys` por `New-Item -ItemType Directory -Force infrastructure/keys`; los comandos `openssl` son iguales (requiere OpenSSL instalado y en el `PATH`; Git for Windows incluye uno).
   - La llave privada firma los tokens; la pública solo los verifica. Nunca compartir ni commitear la privada.
   - Registrar las rutas en `.env` (`JWT_PRIVATE_KEY_PATH`, `JWT_PUBLIC_KEY_PATH`) relativas a `app.py`.
7. Crear la estructura de carpetas (cada una con `__init__.py`): `models/`, `dtos/`, `repositories/`, `services/`, `routes/`, `infrastructure/`, más `app.py`, `exceptions.py`, `roles.py`, `token_type.py` en la raíz.

   **¿Por qué `__init__.py` en cada carpeta?** Marca la carpeta como un *paquete* de Python, lo que permite importar sus módulos con rutas como `from services.actor_service import ActorService`. Además, el archivo se ejecuta la primera vez que se importa el paquete, por lo que sirve para inicializar cosas: en `models/__init__.py` se importan todos los modelos para que queden registrados en `Base.metadata` y Alembic los vea. Desde Python 3.3 las carpetas sin `__init__.py` funcionan como "paquetes namespace" implícitos, pero en proyectos como este se prefiere el archivo explícito: deja clara la estructura, evita comportamientos ambiguos con herramientas (pytest, linters, empaquetado) y da un lugar para esa inicialización. En la mayoría de carpetas puede quedar vacío.
8. **Crear un `app.py` mínimo y el `launch.json`, para poder ejecutar y depurar desde el primer día** (no esperes a tener todo el programa):

   **`app.py` mínimo — qué archivo y en qué orden:** crear el archivo `app.py` en la **raíz del proyecto** (junto a `.env`, `requirements.txt` y las carpetas). Dentro, de arriba hacia abajo, escribir exactamente en este orden (el orden importa):

   1. **Imports** (arriba del todo): `Flask` y `jsonify` desde `flask` (`from flask import Flask, jsonify`) y `load_dotenv` desde `dotenv` (`from dotenv import load_dotenv`).
   2. **Cargar el `.env`:** llamar `load_dotenv()` justo después de los imports y antes de usar cualquier variable de entorno.
   3. **Crear la aplicación:** una variable `app` con el valor `Flask(__name__)`. `__name__` le dice a Flask dónde está el proyecto; no lleva comillas.
   4. **Definir la ruta de prueba** (después de crear `app`, porque el decorador usa `app`): una función normal, por ejemplo `health`, sin parámetros, decorada con `@app.route("/health")` en la línea inmediatamente superior (por defecto responde a `GET`). La función devuelve `jsonify({"status": "ok"})`; `jsonify` convierte el diccionario en una respuesta JSON con el `Content-Type` correcto.
   5. **Arrancar el servidor:** al final del archivo, un bloque `if __name__ == "__main__":` y dentro `app.run()`. Este `if` evita que el servidor arranque si otro archivo importa `app.py` (por ejemplo los tests). Para depurar con `launch.json`, usar `app.run(debug=True, use_reloader=False)`.

   **Dónde vive este endpoint:** por ahora, directamente en `app.py`, porque es solo una prueba de humo (*smoke test*). Cuando llegues a la sección 11 las rutas reales irán en `routes/`; `/health` puede quedarse en `app.py` (es habitual en producción para que balanceadores y monitores verifiquen que el servicio vive) o borrarse.

   **Cómo probarlo:**
   1. Ejecutar con `F5` (necesitas el `launch.json` que se explica justo abajo; haz ese paso primero) o con `python app.py` desde la raíz con el `.venv` activo.
   2. En la terminal debe aparecer `Running on http://127.0.0.1:5000`.
   3. Abrir esa dirección con `/health` al final en el navegador, o en otra terminal ejecutar `curl http://127.0.0.1:5000/health`.
   4. Respuesta esperada: `{"status":"ok"}` con código 200.
   5. Detener el servidor con `Ctrl+C` en la terminal o el botón de stop de VS Code.

   | Síntoma | Causa probable |
   |---|---|
   | `404 Not Found` en `/health` | La función quedó definida **después** de `app.run()` o sin el decorador, o la URL está mal escrita |
   | `ModuleNotFoundError: No module named 'flask'` (o `dotenv`) | El `.venv` no está activo / no es el intérprete seleccionado, o falta `pip install` |
   | `Address already in use` | Ya hay otro proceso en el puerto 5000; cerrarlo o usar `app.run(port=5001)` |
   | El script termina sin quedarse escuchando | Falta el `app.run()` o está fuera del bloque `if __name__ == "__main__":` por error de indentación |
   | `TypeError: ... is not JSON serializable` | Se devolvió algo que no es un dict/lista/str/número dentro de `jsonify` |

   **`launch.json` (VS Code, extensión *Python* de Microsoft, que incluye *Python Debugger*):**
   1. Abrir en VS Code la carpeta del proyecto (`File → Open Folder`), la que contiene `app.py`.
   2. Seleccionar el intérprete del `.venv`: `Ctrl+Shift+P` → `Python: Select Interpreter` → elegir el que está dentro de `.venv`.
   3. Abrir el panel **Run and Debug** (`Ctrl+Shift+D`) y pulsar **create a launch.json file**.
   4. Elegir **Python Debugger** y luego **Python File**. VS Code crea `.vscode/launch.json` con una configuración base.
   5. Editar esa configuración con los valores de la tabla siguiente y guardar.
   6. Poner un punto de interrupción (clic a la izquierda del número de línea) y pulsar `F5`.

   | Campo | Valor | Para qué |
   |---|---|---|
   | `version` | `"0.2.0"` | Versión del formato (ya viene puesta) |
   | `configurations` | lista de objetos | Cada objeto es una forma de lanzar el programa |
   | `name` | texto libre, ej. `"Flask API"` | Nombre que aparece en el selector de Run and Debug |
   | `type` | `"debugpy"` | Depurador de Python (en versiones antiguas de la extensión era `"python"`) |
   | `request` | `"launch"` | Inicia el programa (la alternativa `"attach"` se conecta a uno ya corriendo) |
   | `program` | `"${workspaceFolder}/app.py"` | Archivo que se ejecuta; `${workspaceFolder}` es la carpeta abierta |
   | `cwd` | `"${workspaceFolder}"` | Directorio de trabajo; debe ser la raíz del proyecto para que resuelvan `import models`, `infrastructure.*`, etc. |
   | `envFile` | `"${workspaceFolder}/.env"` | Carga las variables del `.env` antes de arrancar |
   | `console` | `"integratedTerminal"` | Muestra la salida en la terminal de VS Code |
   | `justMyCode` | `true` | Evita entrar al código de librerías al depurar (poner `false` si quieres depurar dentro de Flask/SQLAlchemy) |

   **Notas:**
   - `.vscode/launch.json` es configuración personal del editor; decide si lo commiteas o lo agregas al `.gitignore`. No debe contener secretos (por eso se usa `envFile` en lugar de escribir valores).
   - Si abriste en VS Code una carpeta **padre** del proyecto, `${workspaceFolder}` apuntará a esa carpeta y fallarán `program`, `cwd` y `envFile`. Solución: abrir la carpeta correcta, o escribir en esos campos la ruta con la subcarpeta del proyecto.
   - Si usas `app.run(debug=True)`, el reloader de Flask crea un proceso hijo y los breakpoints pueden no activarse. Para depurar, usar `app.run(debug=True, use_reloader=False)` o `debug=False`.
   - Si el intérprete seleccionado no es el del `.venv`, aparecerá `ModuleNotFoundError` aunque hayas instalado los paquetes.

   **`app.py` crece por etapas** (cada sección termina con una ejecución real, con `F5`):

   | Al terminar la sección | Qué se agrega a `app.py` | Qué se comprueba al ejecutar |
   |---|---|---|
   | 1 | `load_dotenv()`, `Flask(__name__)`, `/health` | El servidor arranca y `/health` responde |
   | 3 | Leer `DATABASE_URL`, crear el engine y la session factory | Arranca sin error de conexión |
   | 4 y 4.1 | Nada nuevo en `app.py`: las tablas las crea Alembic con `alembic upgrade head` | Las tablas aparecen en la base (`\dt` en `psql`) |
   | 7 | `BASE_DIR`, `get_int_env`, `read_key`, hasher y los dos pares signer/verifier | Arranca sin errores de llaves ni de import |
   | 8 | Crear la `uow_factory` (con `functools.partial`) | Arranca sin errores de import |
   | 9 | Instanciar los cuatro servicios | Arranca sin errores de import |
   | 10 y 11 | `AuthenticationGuard`, `register_error_handlers` y `register_*_routes` | Probar los endpoints desde Postman/curl (sección 14) |

   La sección 12 es solo la versión final y ordenada de lo que ya fuiste agregando.

---

## 2. Piezas base (sin dependencias entre sí)

Se construyen primero porque todas las capas las usan.

**Referencias exactas**

| Símbolo | Se importa desde |
|---|---|
| `StrEnum` | `enum` |

1. **`roles.py`:** una clase que hereda de `StrEnum` con los roles (ej. `ADMIN = "admin"`, `USER = "user"`). Es la única fuente de verdad; nunca escribir strings de rol a mano en otro lado. Al ser `StrEnum`, el miembro se compara y serializa como su string.
2. **`token_type.py`:** `StrEnum` con `ACCESS` y `REFRESH` (valores `"access"` / `"refresh"`), usado en el claim `type` del JWT.
3. **`exceptions.py`:** jerarquía de excepciones de dominio (heredan de `Exception`, no necesitan imports). Una clase base `AppError` que lleve `message` y `status_code`. Derivar:
   - `NotFoundError` (404), `ConflictError` (409), y un error de validación propio si lo necesitas (400/422; ponle un nombre distinto a `pydantic.ValidationError` para no confundirlos).
   - `AuthenticationError` (401) → `InvalidCredentialsError` (login) e `InvalidTokenError` (token ausente/inválido).
   - `AuthorizationError` (403) (token válido, rol insuficiente).
   - `ConfigurationError` (para `.env` mal configurado).
   - Mensajes **genéricos a propósito** en autenticación (no revelar si falló el usuario o la contraseña).
   - Ojo con los nombres: PyJWT también tiene una `InvalidTokenError` (en `jwt`). Por eso en el adaptador JWT se importa el módulo (`import jwt`) y se accede como `jwt.PyJWTError`, para no mezclarla con la de dominio.

---

## 3. Capa de infraestructura de base de datos (`infrastructure/db.py`)

**Objetivo:** concentrar en un solo archivo todo lo que sabe de la conexión a la base de datos, para que el resto del proyecto solo vea `Base`, sesiones y el esquema. Este archivo es el único que importa `create_engine`.

**Qué contiene `db.py` (tres piezas):**

| Pieza | Tipo | Qué hace | Cuándo se escribe |
|---|---|---|---|
| `Base` | clase | Padre de todos los modelos; contiene `Base.metadata` | Sección 3 |
| `create_db_engine(database_url)` | función | Crea y devuelve el `engine` | Sección 3 |
| `create_session_factory(engine)` | función | Recibe el `engine` y devuelve el `sessionmaker` | Sección 3 |

**Referencias exactas**

| Símbolo | Se importa desde | Uso |
|---|---|---|
| `DeclarativeBase` | `sqlalchemy.orm` | Clase padre de `Base` |
| `sessionmaker` | `sqlalchemy.orm` | Fábrica de sesiones |
| `Session` | `sqlalchemy.orm` | Solo para anotar el tipo de retorno: `sessionmaker[Session]` |
| `create_engine` | `sqlalchemy` | Crea el engine (pool de conexiones) |
| `Engine` | `sqlalchemy` | Solo para anotar tipos (retorno de `create_db_engine`, parámetro de las otras funciones) |
| `text` | `sqlalchemy` | Solo en la prueba de conexión: `text("SELECT 1")` |
| `Base.metadata` | atributo de `Base` (viene de `DeclarativeBase`) | Catálogo de tablas; lo lee Alembic (sección 4.1) |

**Antes de escribir código (requisitos que la guía no puede omitir):**

1. **PostgreSQL instalado y corriendo**, y una **base de datos ya creada**. SQLAlchemy crea *tablas*, no la base de datos. Crearla una vez con `psql` (o pgAdmin): `CREATE DATABASE nombre_de_tu_base;`
2. **`DATABASE_URL` en `.env`** con el formato `postgresql+psycopg2://usuario:clave@localhost:5432/nombre_de_tu_base`. Si la clave tiene caracteres especiales (`@`, `/`, `:`, `#`), deben ir codificados en la URL (ej. `@` → `%40`).
3. **`psycopg2-binary` instalado** en el `.venv` activo (`pip list` para comprobarlo).
4. **Ejecutar siempre desde la raíz del proyecto** (la carpeta donde está `app.py`): los imports como `from infrastructure.db import Base` solo resuelven si la raíz está en `sys.path`, lo cual ocurre al correr `python app.py` desde ahí.
5. **`infrastructure/__init__.py` debe existir** (aunque esté vacío).

**Alcance de `db.py`:** contiene solo `Base`, `create_db_engine` y `create_session_factory`. **No tiene una función para crear tablas**: eso lo hace Alembic (sección 4.1), que lee `Base.metadata` desde fuera. Así `db.py` queda completo en esta sección y no depende de los modelos (sin dependencia circular). Al terminarla solo se puede probar la conexión; las tablas llegan en la sección 4.1.

**Paso a paso:**

1. **Definir `Base`:** una clase vacía llamada `Base` que hereda de `DeclarativeBase` (`from sqlalchemy.orm import DeclarativeBase`, SQLAlchemy 2.x). No lleva atributos ni métodos propios: hereda todo. Ver "Qué es `metadata`" más abajo.
   - **Cuerpo de la clase:** Python no permite una clase sin cuerpo, así que debajo de `class Base(DeclarativeBase):` escribe una sola línea con sangría de 4 espacios: `pass` (significa "no hay nada aquí").
   - **Dónde termina la clase:** la clase termina en esa línea `pass`. Todo lo que escribas después (los pasos 2 y 3) va **pegado al margen izquierdo, sin sangría**.

**Estructura del archivo (cómo debe quedar de forma):** tres bloques, uno debajo del otro, **todos al mismo nivel** (sin sangría):

| Bloque | Sangría de su primera línea | Qué lleva dentro (con sangría de 4 espacios) |
|---|---|---|
| `class Base(DeclarativeBase):` | Ninguna | Solo `pass` |
| `def create_db_engine(...)` | Ninguna | Su cuerpo (pasos 2) |
| `def create_session_factory(...)` | Ninguna | Su cuerpo (paso 3) |

Si una de las funciones queda con sangría debajo de `Base`, deja de ser una función del módulo y pasa a ser un método de la clase: el import `from infrastructure.db import create_db_engine` falla con `ImportError: cannot import name 'create_db_engine'`.
2. **Función `create_db_engine(database_url)`:**
   - Recibe la URL como `str` y devuelve el `engine`: `create_engine(database_url)`.
   - El `engine` representa el pool de conexiones: se crea **una sola vez** al arrancar y se comparte en toda la app. No abre ninguna conexión hasta que alguien la pide.
   - Opciones útiles de `create_engine`: `pool_pre_ping=True` (verifica la conexión antes de usarla y descarta las muertas), `echo=True` solo en desarrollo (imprime el SQL generado), `pool_size` / `max_overflow` si necesitas ajustar el pool.
3. **Función `create_session_factory(engine)`:**
   - Recibe el `engine` (el que devolvió `create_db_engine`) y devuelve `sessionmaker(bind=engine, expire_on_commit=False)`.
   - `bind=engine` conecta las sesiones con ese pool de conexiones.
   - Con `expire_on_commit=False` los objetos no se invalidan al hacer `commit()`, así que pueden leerse después (por ejemplo, para construir el DTO) sin que SQLAlchemy intente recargarlos.
   - Lo que devuelve es una **fábrica**, no una sesión: cada vez que se llama (`factory()`) produce una `Session` nueva y de corta vida. Esa fábrica es lo que recibe el `UnitOfWork`.
4. **Cómo se usan juntas, en `app.py`:** primero `engine = create_db_engine(database_url)` y luego `session_factory = create_session_factory(engine)`. El `engine` también lo reutiliza `alembic/env.py` (sección 4.1) llamando a `create_db_engine`.
5. **¿Y las tablas?** Las crea Alembic, no el código de la app. Se descarta `Base.metadata.create_all(engine)` porque solo crea tablas nuevas: no agrega columnas ni cambia tipos, y obligaría a borrar y recrear tablas cada vez que cambie un modelo. Ver sección 4.1.
6. **Transacciones:** esta capa no hace `commit` ni `rollback`; eso lo gestiona el `UnitOfWork` (sección 8). Aquí solo se fabrican el engine y las sesiones.
7. **Cómo comprobar que la sección 3 funciona** (en `app.py` o en un script temporal en la raíz):
   - Llamar `load_dotenv()` (`from dotenv import load_dotenv`) y leer `os.getenv("DATABASE_URL")`; si devuelve `None`, el `.env` no se está leyendo (revisar que esté en la carpeta desde la que ejecutas y que se llame exactamente `.env`).
   - Crear el engine con `create_db_engine(...)` y abrir una conexión: `with engine.connect() as conn:` y ejecutar `conn.execute(text("SELECT 1"))`. Si no lanza error, la URL, el driver, el usuario y la base están bien.
   - Crear la fábrica con `create_session_factory(engine)`, pedir una sesión (`session = factory()`), ejecutar `session.execute(text("SELECT 1"))` y cerrarla con `session.close()`.
   - Con `echo=True` en el engine verás el SQL en consola, útil para depurar.

---

### Qué es `metadata` (y por qué importa tanto)

**En una frase:** `Base.metadata` es la **lista de todas las tablas que tu programa conoce**. Vive en memoria (no en la base de datos), empieza vacía y se va llenando sola.

**Cómo se llena (paso a paso, sin magia):**

1. Al crear `class Base(DeclarativeBase)`, SQLAlchemy le agrega a `Base` un atributo `metadata`: un objeto de tipo `MetaData`, vacío.
2. Cuando Python **importa** un archivo de modelo (por ejemplo `actor_model.py`), ejecuta la definición `class Actor(Base)` con su `__tablename__` y sus `mapped_column(...)`.
3. En ese instante, SQLAlchemy construye una descripción de la tabla (nombre, columnas, tipos, claves foráneas) y la **registra** en `Base.metadata`. Ocurre al *definir* la clase, no al usarla.
4. Quien quiere construir o comparar tablas lee esa lista: Alembic (sección 4.1) la compara con la base real para generar la migración, y `Base.metadata.create_all(engine)` (que este proyecto no usa) la recorre y ejecuta un `CREATE TABLE` por cada tabla que falte, en el orden que imponen las claves foráneas (primero `actor`, luego `document`, etc.).

**Analogía:** `metadata` es el **plano del edificio**; cada modelo es una hoja del plano que se agrega al archivador cuando se escribe; Alembic es el arquitecto que compara el plano con el edificio real y redacta las órdenes de obra (las migraciones). Si una hoja nunca se archivó (el modelo nunca se importó), Alembic no sabe que existe.

**Consecuencias prácticas:**

- **Por eso `alembic/env.py` hace `import models`:** importar `models/__init__.py` ejecuta todos los modelos y los registra. Si falta uno en ese `__init__.py`, su tabla no aparece en las migraciones y no hay error: simplemente no está en el plano.
- **Por eso no hay tablas después de la sección 3:** `metadata` está vacío hasta que existan modelos importados.
- **Por eso todos los modelos deben heredar de la misma `Base`:** cada `Base` tiene su propia `metadata`. Un modelo que herede de otra `Base` queda en otro plano que Alembic no lee.
- **No nombrar `metadata` a un atributo de tus modelos:** SQLAlchemy ya usa ese nombre y lanzará un error.

**Cómo verlo con tus propios ojos:** `Base.metadata.tables` es un diccionario cuyas claves son los nombres de las tablas registradas. En un script temporal: importar `Base`, imprimir `list(Base.metadata.tables)` (sale `[]`); luego hacer `import models` e imprimirlo de nuevo (salen los nombres de las tablas). Esa diferencia es todo el concepto.

**Otros usos de `metadata` (para saber que existen):** `Base.metadata.drop_all(engine)` borra todas las tablas registradas (útil para reiniciar en desarrollo; **destruye datos**), y es la fuente que Alembic lee para generar migraciones.

---

**Errores frecuentes en esta sección y su causa:**

| Mensaje | Causa probable |
|---|---|
| `ModuleNotFoundError: No module named 'psycopg2'` | Falta `psycopg2-binary` o el `.venv` no está activo |
| `ModuleNotFoundError: No module named 'infrastructure'` | Se ejecutó desde otra carpeta, o falta `infrastructure/__init__.py` |
| `NoSuchModuleError: Can't load plugin: sqlalchemy.dialects:postgres` | La URL empieza con `postgres://`; debe ser `postgresql+psycopg2://` |
| `OperationalError ... database "x" does not exist` | La base no fue creada (`CREATE DATABASE`) |
| `OperationalError ... password authentication failed` | Usuario/clave incorrectos o mal codificados en la URL |
| `OperationalError ... connection refused` | PostgreSQL no está corriendo o el puerto no es 5432 |
| `ArgumentError: Could not parse SQLAlchemy URL` | `DATABASE_URL` vacía (`None`) o con formato inválido |
| `ImportError: cannot import name 'create_db_engine' from 'infrastructure.db'` | Las funciones quedaron con sangría dentro de `class Base` (son métodos, no funciones del módulo), tienen otro nombre, o falta guardar el archivo |
| `create_session_factory() missing ... 'engine'` / se le pasa un `str` | Se le pasó la URL en lugar del `engine`; el orden correcto es `create_db_engine(url)` → `create_session_factory(engine)` |
| Las tablas no se crean y no hay error | Los modelos no están importados en `models/__init__.py` (el plano está vacío) |

**Buenas prácticas:**
- La `DATABASE_URL` llega por parámetro desde `app.py` (que la lee de `.env`); `db.py` nunca lee variables de entorno.
- Formato de la URL: `dialecto+driver://usuario:clave@host:puerto/base` (ej. `postgresql+psycopg2://...`). El driver correspondiente debe estar instalado.
- No usar una sesión global ni compartir una sesión entre requests: no es segura entre hilos. Una sesión por `UnitOfWork`, y siempre cerrarla.
- Separar `create_db_engine` de `create_session_factory` cumple SRP: una función crea la conexión, la otra crea sesiones sobre ella; y cumple DIP porque la fábrica recibe el `engine` en lugar de construirlo.

---

## 4. Capa de modelos (`models/`)

**Objetivo:** describir cada tabla como una clase Python. Un modelo = una tabla; un atributo = una columna.

**Qué vas a tener al final (5 archivos + el `__init__.py`):**

| Orden | Archivo (en `models/`) | Clase | `__tablename__` | Depende de |
|---|---|---|---|---|
| 1 | `item_model.py` | `Item` | `item` | nada |
| 2 | `actor_model.py` | `Actor` | `actor` | nada |
| 3 | `refresh_token_model.py` | `RefreshToken` | `refresh_token` | `actor` |
| 4 | `document_model.py` | `Document` | `document` | `actor` |
| 5 | `document_line_model.py` | `DocumentLine` | `document_line` | `document`, `item` |
| — | `__init__.py` | (importa las 5 clases) | — | todas |

**Antes de empezar (comprueba):**
- La sección 3 funciona: `infrastructure/db.py` existe y define `Base`.
- Existen `models/` y `models/__init__.py` (vacío por ahora).
- Estás en la raíz del proyecto y el `.venv` está activo.

**Referencias exactas**

| Símbolo | Se importa desde | Uso |
|---|---|---|
| `Base` | `infrastructure.db` | Clase padre de todos los modelos |
| `Mapped`, `mapped_column`, `relationship` | `sqlalchemy.orm` | Columnas y relaciones (estilo 2.x) |
| `String`, `Integer`, `Numeric`, `Boolean`, `DateTime`, `ForeignKey` | `sqlalchemy` | Tipos SQL y clave foránea |
| `Decimal` | `decimal` | Anotación `Mapped[Decimal]` para dinero |
| `datetime` | `datetime` | Anotación `Mapped[datetime]` |
| `TYPE_CHECKING` | `typing` | Imports solo para el editor (Pylance) |
| `Role` | `roles` | Valor por defecto del rol en `Actor` |
| `configure_mappers` | `sqlalchemy.orm` | Solo en `check_models.py`: valida las relaciones |

### A. Cómo se ve cualquier archivo de modelo (léelo una vez)

Todos los archivos siguen el mismo esqueleto, de arriba a abajo:

1. **Imports** (los de la tabla de arriba que ese modelo necesite).
2. **Un bloque `if TYPE_CHECKING:`** con los imports de las clases relacionadas (solo si el modelo tiene relaciones).
3. **La clase**, en singular y `PascalCase`, heredando de `Base`.
4. **`__tablename__`**: un string con el nombre de la tabla.
5. **Las columnas**: una por línea, `nombre: Mapped[tipo_python] = mapped_column(TipoSQL, opciones...)`.
6. **Las relaciones** al final: `nombre: Mapped[...] = relationship(...)`.

Qué significa cada parte:
- `Mapped[int]` es el tipo **Python** (lo que lees en tu código). El primer argumento de `mapped_column` (por ejemplo `String(100)`) es el tipo **SQL** (lo que se crea en la base). Para `int` y `bool` SQLAlchemy deduce el tipo SQL solo; para `str` conviene indicar `String(n)` para fijar la longitud.
- Opciones de `mapped_column`: `primary_key=True`, `nullable=False`, `unique=True`, `index=True`, `default=...`.
- **No nombrar ningún atributo `metadata`** (SQLAlchemy lo reserva).

### B. Reglas de relaciones (léelo antes de escribir las relaciones)

Una relación uno-a-muchos se escribe **en dos lados**:

| Lado | Qué lleva | Ejemplo conceptual (`Actor` 1─N `Document`) |
|---|---|---|
| "Muchos" (el que tiene la FK) | Una columna con `ForeignKey(...)` **y** un `relationship` hacia el padre | En `Document`: columna `actor_id` + atributo `actor` |
| "Uno" (el padre) | Solo un `relationship` hacia la lista de hijos | En `Actor`: atributo `documents` |

- Los dos `relationship` se enlazan con `back_populates="nombre_del_atributo_en_el_otro_lado"`. Los nombres deben coincidir **exactamente** en ambos lados.
- `ForeignKey` recibe **`"nombre_de_tabla.columna"`** (el `__tablename__`, no el nombre de la clase): `ForeignKey("actor.id")`.
- `relationship` recibe la clase como **string con el nombre exacto de la clase** (`"Document"`, no `"document"`): `Mapped[list["Document"]]` en el lado "uno", `Mapped["Actor"]` en el lado "muchos".
- **Nunca** hagas un `import` real de un modelo dentro de otro: crea un import circular. Para que Pylance no marque "no definido", importa la clase solo dentro de `if TYPE_CHECKING:` (`from typing import TYPE_CHECKING`).
- **Trampa de orden:** si escribes un `relationship` hacia una clase que aún no existe, SQLAlchemy falla al usar los modelos con `failed to locate a name`. Por eso en esta guía las relaciones se agregan **al final** (paso 9), cuando ya existen las 5 clases.

**Las tres formas de línea que existen (cópialas cambiando los nombres):**

| Qué es | Forma exacta de la línea | Dónde va |
|---|---|---|
| Columna con clave foránea | `actor_id: Mapped[int] = mapped_column(ForeignKey("actor.id"), nullable=False, index=True)` | En la clase "muchos". `ForeignKey(...)` es el **primer argumento** de `mapped_column`, igual que `String(100)` en otras columnas |
| Relación hacia el padre (lado "muchos") | `actor: Mapped["Actor"] = relationship(back_populates="documents")` | En la clase "muchos" (`Document`), debajo de las columnas |
| Relación hacia los hijos (lado "uno") | `documents: Mapped[list["Document"]] = relationship(back_populates="actor")` | En la clase "uno" (`Actor`), debajo de las columnas |

Cómo leer `actor: Mapped["Actor"] = relationship(back_populates="documents")`:
- `actor` es el nombre del atributo (así harás `document.actor`).
- `Mapped["Actor"]` dice "aquí hay **un** `Actor`" (entre comillas, nombre exacto de la clase).
- `back_populates="documents"` es el nombre del atributo **en la otra clase** (`Actor.documents`). Y en `Actor`, `back_populates="actor"` apunta de vuelta a `Document.actor`. Cada lado nombra al del otro.
- `relationship(...)` **no** lleva la clave foránea: SQLAlchemy la encuentra sola buscando el `ForeignKey` entre las dos tablas.
- La columna `actor_id` y el atributo `actor` son cosas distintas: `actor_id` es el número que se guarda en la base; `actor` es el objeto `Actor` completo que SQLAlchemy carga por ti. Los dos van en la clase `Document`.

**Ejemplo completo con los dos archivos (`Actor` ↔ `Document`)**. Solo se muestran las partes relevantes; `...` representa las columnas que ya escribiste:

`models/document_model.py`, de arriba a abajo:

```
from typing import TYPE_CHECKING
from sqlalchemy import ForeignKey, ...            # los tipos que ya usabas
from sqlalchemy.orm import Mapped, mapped_column, relationship
from infrastructure.db import Base

if TYPE_CHECKING:
    from models.actor_model import Actor            # solo para el editor

class Document(Base):
    __tablename__ = "document"
    ...                                           # id, number, etc.
    actor_id: Mapped[int] = mapped_column(ForeignKey("actor.id"), nullable=False, index=True)
    actor: Mapped["Actor"] = relationship(back_populates="documents")
```

`models/actor_model.py`, de arriba a abajo:

```
from typing import TYPE_CHECKING
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from infrastructure.db import Base

if TYPE_CHECKING:
    from models.document_model import Document      # solo para el editor

class Actor(Base):
    __tablename__ = "actor"
    ...                                           # id, username, etc.
    documents: Mapped[list["Document"]] = relationship(back_populates="actor")
```

Detalles que suelen fallar:
- El bloque `if TYPE_CHECKING:` va **después** de los imports normales y **antes** de la clase. Dentro de él **sí** se escribe un `import` real de la otra clase; Python lo ignora al ejecutar y solo lo lee el editor.
- Hay que importar `relationship` (de `sqlalchemy.orm`) y `ForeignKey` (de `sqlalchemy`) arriba del archivo; si no, `NameError`.
- El nombre dentro de las comillas (`"Actor"`, `"Document"`) es el nombre de la **clase**, con mayúscula.
- El `Mapped[...]` del lado "uno" lleva `list[...]`; el del lado "muchos" no.

### C. Paso a paso (un archivo a la vez, probando cada uno)

**Paso 1: crear el script de comprobación.** En la **raíz** del proyecto (junto a `app.py`) crea `check_models.py` (temporal, no se versiona) con **exactamente** este contenido. Cada línea cumple una función:

```
from sqlalchemy.orm import configure_mappers
from infrastructure.db import Base

print("Antes de importar modelos:", list(Base.metadata.tables))

import models  # noqa: E402,F401  (ejecuta models/__init__.py y registra los modelos)

print("Después de importar modelos:", list(Base.metadata.tables))

configure_mappers()  # fuerza a SQLAlchemy a resolver las relaciones; falla aquí si algo está mal escrito
print("Relaciones OK")
```

Qué hace cada bloque, en el orden del archivo:
- `configure_mappers` viene de `sqlalchemy.orm`.
- El primer `print` muestra `[]`: todavía no se importó ningún modelo.
- `import models` ejecuta `models/__init__.py`, que importa cada modelo y lo registra en `Base.metadata`.
- El segundo `print` muestra las tablas registradas.
- `configure_mappers()` revisa las relaciones; si hay un error de nombres, lanza la excepción en esta línea.

Ejecútalo con `python check_models.py` desde la raíz. Con `models/__init__.py` vacío debe imprimir:

```
Antes de importar modelos: []
Después de importar modelos: []
Relaciones OK
```

**Qué hacer ahora:** ejecuta `python check_models.py` y comprueba que la salida sea la de arriba (dos listas vacías y `Relaciones OK`). Si es así, sigue con el Paso 2. Si falla, no avances: revisa la tabla de errores del final de esta sección.

**Qué hacer después:** a partir del Paso 2, cada vez que termines un modelo y lo agregues a `models/__init__.py`, vuelve a ejecutar este mismo script. La línea que empieza con `Después de importar modelos:` irá creciendo: `['item']`, luego `['item', 'actor']`, y así hasta mostrar las 5 tablas (el orden puede variar). La línea `Antes de importar modelos:` siempre muestra `[]`.

**Paso 2: `item_model.py` (el primer modelo, explicado línea por línea).** Crea `models/item_model.py` y escribe, de arriba a abajo:

```
from decimal import Decimal
from sqlalchemy import Numeric, String
from sqlalchemy.orm import Mapped, mapped_column
from infrastructure.db import Base


class Item(Base):
    __tablename__ = "item"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
```

Qué hace cada bloque, en el mismo orden:
1. `from decimal import Decimal`: el tipo Python del precio.
2. `from sqlalchemy import Numeric, String`: los tipos SQL que usan las columnas.
3. `from sqlalchemy.orm import Mapped, mapped_column`: las dos herramientas para declarar columnas.
4. `from infrastructure.db import Base`: la clase padre (la de la sección 3).
5. `class Item(Base):`: declara el modelo. Todo lo que sigue va **con sangría de 4 espacios**.
6. `__tablename__ = "item"`: nombre de la tabla en la base, en minúscula.
7. `id`: la clave primaria. `Mapped[int]` = tipo Python; `primary_key=True` la marca como PK (SQLAlchemy la hace autoincremental).
8. `name`: texto de hasta 100 caracteres, obligatorio.
9. `price`: número con 12 dígitos en total y 2 decimales, obligatorio.

Luego, en `models/__init__.py`, agrega la línea `from models.item_model import Item`. **Comprueba:** `python check_models.py` debe imprimir `['item']` en la segunda lista.

Los siguientes modelos se escriben igual: imports arriba, clase, `__tablename__`, columnas. Solo cambian las líneas de abajo.

**Paso 3: `actor_model.py`.** Archivo completo:

```
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column
from infrastructure.db import Base
from roles import Role


class Actor(Base):
    __tablename__ = "actor"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default=Role.USER.value)
```

- `from roles import Role`: viene del archivo `roles.py` de la raíz (sección 2).
- `password` mide 255 porque guarda el **hash**, no la contraseña.
- `default=Role.USER.value` es el valor que se guarda si no indicas el rol (`"user"`).
- Cuidado con los nombres de tabla que son palabras reservadas de PostgreSQL (`user`, `order`, `group`...): SQLAlchemy los entrecomilla solo, pero en SQL escrito a mano hay que ponerlos entre comillas dobles. Por eso esta guía usa `actor` y no `user`.
- Agrega `from models.actor_model import Actor` a `models/__init__.py`. **Comprueba:** `['item', 'actor']`.

**Paso 4: `refresh_token_model.py`.** Archivo completo:

```
from datetime import datetime
from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column
from infrastructure.db import Base


class RefreshToken(Base):
    __tablename__ = "refresh_token"

    id: Mapped[int] = mapped_column(primary_key=True)
    jti: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("actor.id"), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
```

- `jti` es el identificador único del token (un UUID mide 36 caracteres). Solo se guarda el `jti`, **nunca** el token completo.
- `ForeignKey("actor.id")` va como primer argumento de `mapped_column`; usa el nombre de la **tabla** (`actor`), no el de la clase.
- Agrega `from models.refresh_token_model import RefreshToken` a `models/__init__.py`. **Comprueba:** aparece `refresh_token`.

**Paso 5: `document_model.py`.** Archivo completo (aún sin relaciones):

```
from datetime import datetime
from decimal import Decimal
from sqlalchemy import DateTime, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column
from infrastructure.db import Base


class Document(Base):
    __tablename__ = "document"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(10), nullable=False)
    created_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    description: Mapped[str] = mapped_column(String(100), nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    actor_id: Mapped[int] = mapped_column(ForeignKey("actor.id"), nullable=False, index=True)
```

- Los `String(10)` y `String(100)` deben coincidir con los `max_length` de los DTOs (sección 5).
- Agrega `from models.document_model import Document` a `models/__init__.py` y ejecuta `check_models.py`.

**Paso 6: `document_line_model.py`.** Archivo completo (aún sin relaciones):

```
from decimal import Decimal
from sqlalchemy import ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column
from infrastructure.db import Base


class DocumentLine(Base):
    __tablename__ = "document_line"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("document.id"), nullable=False, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("item.id"), nullable=False)
    quantity: Mapped[int] = mapped_column(nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
```

- `price` es una **copia** del precio del ítem al momento de vender (si el ítem cambia de precio después, el documento no cambia).
- `amount` es `price × quantity`; lo calcula el servidor.
- Agrega `from models.document_line_model import DocumentLine` a `models/__init__.py`. Ahora `check_models.py` debe listar las **5 tablas**.

**Paso 7: revisar `models/__init__.py`.** Debe tener una línea `from models.<archivo> import <Clase>` por cada modelo de tu proyecto, ni una más ni una menos. Si falta una, esa tabla no existe para Alembic y no hay ningún error que te avise.

**Paso 8: comprobar que no hay ciclos.** `python check_models.py` debe terminar sin errores. El orden de dependencia de las tablas queda: `actor` y `item` primero; luego `refresh_token` e `document`; al final `document_line`.

**Paso 9: agregar las relaciones (ahora que existen las 5 clases).** Un par a la vez, ejecutando `check_models.py` después de cada uno:

| Par | En el lado "muchos" | En el lado "uno" |
|---|---|---|
| `Actor` ↔ `Document` | En `Document`: atributo `actor`, tipo `Mapped["Actor"]`, `relationship(back_populates="documents")` | En `Actor`: atributo `documents`, tipo `Mapped[list["Document"]]`, `relationship(back_populates="actor")` |
| `Document` ↔ `DocumentLine` | En `DocumentLine`: atributo `document`, tipo `Mapped["Document"]`, `relationship(back_populates="document_lines")` | En `Document`: atributo `document_lines`, tipo `Mapped[list["DocumentLine"]]`, `relationship(back_populates="document")` |
| `DocumentLine` → `Item` | En `DocumentLine`: atributo `item`, tipo `Mapped["Item"]`, `relationship()` **sin** `back_populates` (unidireccional: `Item` no conoce los detalles) | (nada) |

- **Las líneas exactas de estos tres pares** son las del apartado B (misma forma, cambiando nombres). Las únicas que cambian:
  - `Document` ↔ `DocumentLine`: en `DocumentLine`, `document: Mapped["Document"] = relationship(back_populates="document_lines")`; en `Document`, `document_lines: Mapped[list["DocumentLine"]] = relationship(back_populates="document")`.
  - `DocumentLine` → `Item`: solo en `DocumentLine`, `item: Mapped["Item"] = relationship()` (vacío, sin `back_populates`).
  - Las columnas `document_id` y `item_id` ya existen desde los pasos 5 y 6; **no se duplican**.
- En cada archivo que use un nombre de clase como string, agrega arriba `if TYPE_CHECKING:` con el `from models.<archivo> import <Clase>` correspondiente, solo para el editor (ver el ejemplo del apartado B).
- Si el nombre en `back_populates` no coincide con el atributo del otro lado, `configure_mappers()` lo reporta en `check_models.py`.

**Paso 10: siguiente.** Las tablas **todavía no existen en PostgreSQL**; solo existen como descripción en memoria (`Base.metadata`). Continúa con la siguiente sección (migraciones con Alembic) para crearlas.

### D. Errores frecuentes en esta sección

| Mensaje | Causa probable |
|---|---|
| `ModuleNotFoundError: No module named 'infrastructure'` | Ejecutaste desde otra carpeta, o falta `infrastructure/__init__.py` |
| `ModuleNotFoundError: No module named 'models'` | Falta `models/__init__.py` o no estás en la raíz |
| `ImportError: cannot import name 'Base'` | `db.py` no define `Base`, o el nombre está mal escrito |
| `ArgumentError: Mapper ... could not assemble any primary key columns` | A un modelo le falta `primary_key=True` en `id` |
| `InvalidRequestError: Class ... does not have a __table__ or __tablename__` | Falta `__tablename__` |
| `NoReferencedTableError: ... could not find table 'actor'` | El `ForeignKey` apunta a una tabla no registrada: modelo sin importar en `__init__.py`, o nombre mal escrito (`"actors.id"` en vez de `"actor.id"`) |
| `InvalidRequestError: ... expression 'Document' failed to locate a name` | El string del `relationship` no coincide con el nombre exacto de la clase, o esa clase no está importada en `models/__init__.py` |
| `InvalidRequestError: Attribute name 'metadata' is reserved` | Un atributo de tu modelo se llama `metadata` |
| `check_models.py` imprime una lista sin alguna tabla | Falta su línea en `models/__init__.py` |
| Pylance subraya `"Document" is not defined` | Falta el `if TYPE_CHECKING:` con el import (es solo del editor; no rompe la ejecución) |

**Buenas prácticas:**
- Un archivo por modelo, nombrado `<entidad>_model.py`.
- Los modelos solo describen datos: sin lógica de negocio ni acceso a la base.
- El dinero siempre es `Numeric` / `Decimal`, nunca `float`.
- Las longitudes de `String` coinciden con las validaciones de los DTOs.
- Nunca guardes contraseñas en claro ni tokens completos: solo el hash y el `jti`.

---

## 4.1 Migraciones con Alembic (el esquema de la base de datos con control de versiones)

**Qué problema resuelve:** `create_all` solo crea tablas que no existen; no agrega columnas, no cambia tipos y no borra nada. Con migraciones, cada cambio del esquema (crear una tabla, agregar una columna) se guarda como un archivo versionado en git y se aplica o revierte con un comando. Así la base de desarrollo, la de tus compañeros y la de producción pueden estar siempre en la misma versión **sin perder datos**.

**Modelo mental (lo único realmente difícil):**
- Cada migración es un archivo Python con un identificador (`revision`), el de la anterior (`down_revision`) y dos funciones: `upgrade()` (aplica el cambio) y `downgrade()` (lo revierte). Forman una cadena, como los commits de git.
- La base de datos guarda en qué punto de la cadena está, en una tabla propia llamada `alembic_version` (una fila con el identificador actual).
- `alembic upgrade head` ejecuta todas las migraciones pendientes hasta la última (`head`).
- **Autogenerate:** Alembic compara `Base.metadata` (tus modelos, ver sección 3) con la base real y **escribe la migración por ti**. Siempre se revisa a mano antes de aplicarla.
- **Regla de oro:** desde que adoptas Alembic, **todo** cambio de esquema pasa por él. Nunca `create_all` ni `ALTER TABLE` manual; si no, la base y las migraciones se desincronizan.

**Cuándo hacerlo:** justo después de terminar los modelos (sección 4), en lugar de llamar a `create_schema`. Alembic reemplaza por completo a `create_schema`/`create_all`, por eso `db.py` no necesita esa función y la dependencia circular entre `db.py` y los modelos desaparece.

**Referencias exactas**

| Símbolo / comando | Origen | Uso |
|---|---|---|
| paquete `alembic` | `pip install alembic` (agregar a `requirements.txt`) | Herramienta de migraciones |
| `alembic init alembic` | comando de terminal | Crea la carpeta `alembic/` y el archivo `alembic.ini` en la raíz |
| `context` | `from alembic import context` | En `env.py`: `context.configure(...)`, `context.begin_transaction()`, `context.run_migrations()` |
| `op` | `from alembic import op` | En cada migración: `op.create_table`, `op.drop_table`, `op.add_column`, `op.drop_column`, `op.alter_column`, `op.create_index`, `op.drop_index`, `op.execute` |
| `sa` | `import sqlalchemy as sa` | En cada migración: tipos (`sa.String`, `sa.Numeric`, `sa.Column`, ...) |
| `target_metadata` | variable de `env.py` | Debe valer `Base.metadata`; es lo que se compara con la base |
| `alembic revision --autogenerate -m "mensaje"` | comando | Genera una migración comparando modelos vs. base |
| `alembic upgrade head` | comando | Aplica todas las migraciones pendientes |
| `alembic downgrade -1` | comando | Revierte la última migración |
| `alembic current` | comando | Muestra la versión en la que está la base |
| `alembic history` | comando | Lista la cadena de migraciones |
| `alembic stamp head` | comando | Marca la base como "al día" **sin ejecutar nada** (para bases que ya tienen las tablas) |

**Paso a paso:**

1. **Instalar:** `pip install alembic` con el `.venv` activo y regenerar `requirements.txt`.
2. **Inicializar** (una sola vez, desde la raíz del proyecto): `alembic init alembic`. Crea:
   - `alembic.ini`: configuración general. Se deja casi todo igual; **no pongas la URL real aquí** (iría al repositorio).
   - `alembic/env.py`: script que Alembic ejecuta en cada comando; aquí se conecta con tus modelos y tu base. Es el único archivo que editas.
   - `alembic/script.py.mako`: plantilla de las migraciones (no se toca).
   - `alembic/versions/`: carpeta donde se guardan las migraciones (**sí se commitea**).
3. **Editar `alembic/env.py`** (el paso con más trampas). Cambios necesarios:
   1. **Cargar el `.env`:** al inicio, `from dotenv import load_dotenv` y llamar `load_dotenv()`, para poder leer `DATABASE_URL` con `os.getenv`.
   2. **Importar `Base`:** `from infrastructure.db import Base`.
   3. **Registrar los modelos:** `import models`. Sin este import `Base.metadata` está vacío (ver "Qué es `metadata`", sección 3) y Alembic generará migraciones vacías.
   4. **Apuntar `target_metadata`:** reemplazar el `target_metadata = None` que trae la plantilla por `target_metadata = Base.metadata`.
   5. **Usar tu engine en `run_migrations_online()`:** Alembic crea su propio engine leyendo `alembic.ini`; hay que cambiarlo por el tuyo. Dentro de la función `run_migrations_online()`:
      1. **Borra estas 5 líneas** (están justo debajo de las comillas triples de la descripción de la función):

         ```
             connectable = engine_from_config(
                 config.get_section(config.config_ini_section, {}),
                 prefix="sqlalchemy.",
                 poolclass=pool.NullPool,
             )
         ```

      2. **En el mismo lugar, escribe esta única línea** (con la misma sangría de 4 espacios):

         ```
             connectable = create_db_engine(os.getenv("DATABASE_URL"))
         ```

      3. **No toques nada de lo que está debajo** (`with connectable.connect() as connection:` y todo su contenido). Tampoco toques `run_migrations_offline()`.
      4. **Agrega el import de la función nueva:** la línea del paso 2 queda `from infrastructure.db import Base, create_db_engine`. Para leer `DATABASE_URL` necesitas además `import os` arriba del archivo.
      5. **Limpieza (opcional):** al borrar `engine_from_config`, las líneas de arriba `from sqlalchemy import engine_from_config` y `from sqlalchemy import pool` quedan sin usar; puedes borrarlas.

      Así se reutiliza la misma función que usa la app (DRY) y se evita escribir la URL en `alembic.ini`. Resultado final de la función:

      ```
      def run_migrations_online() -> None:
          """... (el texto descriptivo de la plantilla) ..."""
          connectable = create_db_engine(os.getenv("DATABASE_URL"))

          with connectable.connect() as connection:
              context.configure(
                  connection=connection, target_metadata=target_metadata
              )

              with context.begin_transaction():
                  context.run_migrations()
      ```
   6. **Detectar cambios de tipo:** en `context.configure(...)` agregar `compare_type=True` (en versiones recientes ya es el valor por defecto; ponerlo explícito deja clara la intención).
   - Si prefieres seguir el método clásico (URL en `alembic.ini` vía `config.set_main_option("sqlalchemy.url", url)`), ojo: `alembic.ini` usa `%` para interpolación, así que una URL con caracteres codificados como `%40` debe escribirse con `%%40`; si no, aparece `ValueError: invalid interpolation syntax`.
4. **Primera migración (crea todas las tablas):**
   1. Verificar que la base está **vacía** de tablas (si antes usaste `create_all` en pruebas, borra esas tablas o la base y vuelve a crearla con `CREATE DATABASE`).
   2. Ejecutar `alembic revision --autogenerate -m "crear tablas iniciales"`.
   3. Abrir el archivo nuevo en `alembic/versions/` y **revisarlo**: en `upgrade()` debe haber un `op.create_table` por cada modelo (con sus columnas, `ForeignKey`, `unique` e índices) y en `downgrade()` los `op.drop_table` correspondientes. Si `upgrade()` solo dice `pass`, los modelos no se importaron en `env.py`.
5. **Aplicar:** `alembic upgrade head`. Verificar en `psql` con `\dt`: deben aparecer todas tus tablas **más** `alembic_version`. `alembic current` debe mostrar el identificador de la migración.
6. **Probar la reversa** (una vez, para confiar en el proceso): `alembic downgrade -1` borra las tablas; `alembic upgrade head` las vuelve a crear. Solo en desarrollo; en una base con datos reales `downgrade` puede destruirlos.

**Flujo de trabajo diario (el que usarás el 95 % del tiempo):**

1. Cambias un modelo (ej. agregas una columna) o creas uno nuevo. Si es modelo nuevo, **impórtalo en `models/__init__.py`**.
2. `alembic revision --autogenerate -m "describe el cambio"`.
3. Revisas el archivo generado y lo corriges si hace falta.
4. `alembic upgrade head`.
5. Haces commit del modelo **y** del archivo de migración juntos.

**Cuándo se ejecutan las migraciones:** siempre con un comando manual (o en el pipeline de despliegue), **nunca** automáticamente al arrancar `app.py`. Esto respeta SRP (la app sirve peticiones; no administra el esquema) y evita que varias instancias migren a la vez. Por eso `app.py` ya no llama nada relacionado con el esquema.

**Limitaciones del autogenerate (por qué se revisa a mano):**
- **Renombrar** una columna o tabla se interpreta como "borrar y crear" (perderías los datos). Hay que editar la migración y usar `op.alter_column(..., new_column_name=...)` o `op.rename_table`.
- Agregar una columna `NOT NULL` a una tabla que ya tiene filas falla si no tiene valor por defecto: agregar `server_default`, o hacerlo en tres pasos (agregar nullable → rellenar con `op.execute` → pasar a `NOT NULL`).
- Algunos cambios (ciertos `CHECK`, `Enum`, valores por defecto) pueden no detectarse.
- Las migraciones se escriben para **aplicar** y también para **revertir**: comprobar que `downgrade()` hace lo opuesto de `upgrade()`.

**Buenas prácticas:**
- **No editar una migración ya aplicada o compartida:** crear una nueva que corrija. Editar historia aplicada desincroniza a los demás.
- Un cambio lógico por migración, con mensaje descriptivo (`-m`).
- `alembic/versions/` y `alembic.ini` van al repositorio; la `DATABASE_URL` real nunca.
- No mezclar con `create_all`: elimina cualquier llamada a `create_schema` del proyecto.
- Si ya tienes una base con tablas creadas por `create_all` y quieres adoptar Alembic sin borrar datos: generar la migración inicial contra una base vacía temporal y luego, en la base real, ejecutar `alembic stamp head` (marca como aplicada sin ejecutar).

**Errores frecuentes y su causa:**

| Mensaje / síntoma | Causa probable |
|---|---|
| `ModuleNotFoundError: No module named 'infrastructure'` (o `'models'`) | Ejecutaste `alembic` desde otra carpeta; hazlo desde la raíz (donde está `alembic.ini`) |
| La migración generada solo tiene `pass` / "No changes detected" | `import models` falta en `env.py`, o falta importar el modelo en `models/__init__.py`, o `target_metadata` sigue en `None` |
| `Target database is not up to date` al hacer `revision --autogenerate` | Hay migraciones pendientes; ejecutar primero `alembic upgrade head` |
| `relation "xxx" already exists` al hacer `upgrade` | Las tablas ya existen (creadas con `create_all`); borrarlas, o usar `alembic stamp head` si la base ya coincide |
| `Can't locate revision identified by 'abc123'` | La tabla `alembic_version` apunta a una migración cuyo archivo no está en `alembic/versions/` (archivo borrado o sin commitear) |
| `ValueError: invalid interpolation syntax` | URL con `%` escrita en `alembic.ini`; escribir `%%` o usar el método de `create_db_engine` en `env.py` |
| `Multiple head revisions are present` | Dos ramas de migraciones (típico al fusionar trabajo de dos personas); resolver con `alembic merge heads -m "fusion"` |
| `OperationalError ... database does not exist` / `password authentication failed` | Mismos problemas de conexión de la sección 3 |

---

## 5. Capa de DTOs (`dtos/`)

**Objetivo:** definir la forma exacta de lo que **entra** a la API (body JSON) y de lo que **sale**. Un DTO (*Data Transfer Object*) es una clase Pydantic que valida datos. Es lo único que viaja entre rutas y servicios; los modelos ORM nunca salen de los servicios.

**Antes de empezar:** secciones 1 a 4.1 terminadas (los DTOs no necesitan la base, pero sus longitudes deben coincidir con los modelos).

**Referencias exactas**

| Símbolo | Se importa desde | Uso |
|---|---|---|
| `BaseModel` | `pydantic` | Clase padre de todo DTO |
| `ConfigDict` | `pydantic` | Se usa para configurar el comportamiento de la clase (atributo `model_config`) |
| `Field` | `pydantic` | Se usa para declarar restricciones de un campo (largo mínimo/máximo, mayor que, etc.) |
| `ValidationError` | `pydantic` | Excepción que lanza Pydantic al validar (se maneja en la sección 11) |
| `Decimal` | `decimal` | Tipo de los montos |
| `datetime` | `datetime` | Tipo de las fechas |
| `Model.model_validate(x)` | método de clase de `BaseModel` | Construye el DTO desde un `dict` (entrada) o desde un objeto ORM (lectura, requiere `from_attributes=True`) |
| `dto.model_dump()` | método de instancia | Convierte el DTO a `dict` para `jsonify`; `model_dump(exclude_unset=True)` devuelve solo los campos que el cliente envió (updates parciales) |

**Cómo usar las restricciones (`Field`):** las restricciones solo se declaran en los DTOs de **entrada** (los de lectura no validan nada). Se asignan al campo como su valor, usando `Field` y pasándole cada restricción por su nombre.

| Caso | Cómo se declara |
|---|---|
| Obligatorio con restricción | Nombre del campo, tipo, y como valor `Field` con las restricciones (ej.: el campo `name`, tipo texto, `min_length` 1 y `max_length` 100) |
| Obligatorio sin restricción | Solo nombre y tipo |
| Opcional (Update) con restricción | Tipo "X o `None`", y como valor `Field` con `default` en `None` **más** las mismas restricciones del Create |
| Opcional sin restricción | Tipo "X o `None`" y valor `None` |

| Tipo del campo | Restricciones válidas |
|---|---|
| texto (`str`) | `min_length`, `max_length` |
| número (`int`, `Decimal`) | `gt` (mayor que), `ge` (mayor o igual), `lt`, `le` |
| lista | `min_length`, `max_length` |

Usar una restricción en un tipo que no le corresponde (por ejemplo `gt` en un texto) da error al importar el módulo. Si el cliente no envía un campo opcional, no se valida.

**Cómo decidir qué relaciones incluye un DTO de lectura:**
- **Se anida** lo que el objeto *contiene* (composición): sin eso el objeto está incompleto. `DocumentDTO` incluye `document_lines: list[DocumentLineDTO]`.
- **Se referencia solo por id** lo que el objeto *usa* (asociación): `DocumentDTO` lleva `actor_id`, `DocumentLineDTO` lleva `item_id`; no se anida un `ActorDTO` ni un `ItemDTO`.
- **`ActorDTO` no incluye documentos.** Un actor es una identidad; sus documentos se consultan aparte (`GET /documents`, filtrado por el token). Incluirlos cargaría todos en cada lectura, puede dar `DetachedInstanceError` (sesión cerrada sin `selectinload`) y crea un ciclo `Actor → Document → Actor`.
- **Todo lo que anides en un DTO debe cargarse en el repositorio** con `selectinload` (sección 8), porque el DTO se construye después de cerrar la sesión.

**Archivos que vas a crear (en `dtos/`), en este orden:**

| Orden | Archivo | Clases | Hereda de |
|---|---|---|---|
| 1 | `read_base_dto.py` | `ReadBaseDTO` | `BaseModel` |
| 2 | `input_base_dto.py` | `InputBaseDTO` | `BaseModel` |
| 3 | `item_dto.py` | `ItemDTO`, `ItemCreateDTO`, `ItemUpdateDTO` | `ReadBaseDTO` / `InputBaseDTO` |
| 4 | `actor_dto.py` | `ActorDTO`, `ActorCreateDTO`, `ActorUpdateDTO`, `ActorLoginDTO` | idem |
| 5 | `auth_dto.py` | `TokenDTO`, `RefreshTokenDTO` | `ReadBaseDTO` / `InputBaseDTO` |
| 6 | `document_line_dto.py` | `DocumentLineDTO`, `DocumentLineCreateDTO` | idem |
| 7 | `document_dto.py` | `DocumentDTO`, `DocumentCreateDTO` | idem |

**Convención:** `XDTO` = lo que **sale** (lectura); `XCreateDTO` / `XUpdateDTO` / `ActorLoginDTO` / `RefreshTokenDTO` = lo que **entra**.

**Receta general (aplica a los 7 archivos):**
1. **Imports al inicio del archivo**, solo lo que uses: la clase base de tu DTO (`ReadBaseDTO` desde `dtos.read_base_dto`, o `InputBaseDTO` desde `dtos.input_base_dto`), `Field` desde `pydantic` si hay restricciones, `Decimal` desde `decimal` si hay montos y `datetime` desde `datetime` si hay fechas.
2. **Una clase por DTO**, con el nombre de la tabla y heredando de la base indicada; dentro de la clase, **una línea por campo** (nombre, tipo y, si aplica, restricciones según la tabla de arriba). El orden de los campos no importa.
3. Cada carpeta Python necesita su `__init__.py` (puede quedar vacío); los imports entre DTOs son absolutos desde la raíz (`dtos.<archivo>`).
4. **Verifica cada archivo al terminarlo:** desde la raíz y con el `.venv` activo, importa el módulo con `python -c` y el nombre del módulo. Si no imprime nada, no hay errores de sintaxis ni de tipos.

**Paso a paso (cada tabla = una clase; "Oblig." = el cliente debe enviarlo):**

1. **`read_base_dto.py`** (imports: `BaseModel` y `ConfigDict`, de `pydantic`). Clase `ReadBaseDTO`, hija de `BaseModel`, **sin campos**. Dentro solo se configura la clase con `ConfigDict`, activando `from_attributes`. Efecto: permite construir un DTO a partir de un objeto ORM con `model_validate`.
2. **`input_base_dto.py`** (mismos imports). Clase `InputBaseDTO`, hija de `BaseModel`, **sin campos**. Dentro solo se configura la clase con `ConfigDict`, poniendo `extra` en `"forbid"`. Efecto: un campo no declarado en el body provoca `ValidationError` (protege contra *mass assignment*, p. ej. un `role` enviado por el cliente).
3. **`item_dto.py`** (imports: `Decimal`, `Field`, `ReadBaseDTO`, `InputBaseDTO`):

   | Clase | Hereda | Campo | Tipo | Restricción | Oblig. |
   |---|---|---|---|---|---|
   | `ItemDTO` | `ReadBaseDTO` | `id` | `int` | — | — |
   | | | `name` | `str` | — | — |
   | | | `price` | `Decimal` | — | — |
   | `ItemCreateDTO` | `InputBaseDTO` | `name` | `str` | `min_length=1`, `max_length=100` (igual que el modelo) | sí |
   | | | `price` | `Decimal` | `gt=0` | sí |
   | `ItemUpdateDTO` | `InputBaseDTO` | `name` | `str \| None` | `default=None`, `min_length=1`, `max_length=100` | no |
   | | | `price` | `Decimal \| None` | `default=None`, `gt=0` | no |

4. **`actor_dto.py`** (imports: `Field`, las dos bases):

   | Clase | Hereda | Campo | Tipo | Restricción | Oblig. |
   |---|---|---|---|---|---|
   | `ActorDTO` | `ReadBaseDTO` | `id` | `int` | — | — |
   | | | `username` | `str` | — | — |
   | | | `role` | `str` | — | — |
   | `ActorCreateDTO` | `InputBaseDTO` | `username` | `str` | `min_length=3`, `max_length=50` | sí |
   | | | `password` | `str` | `min_length=8`, `max_length=128` | sí |
   | `ActorUpdateDTO` | `InputBaseDTO` | `username` | `str \| None` | `default=None`, `min_length=3`, `max_length=50` | no |
   | | | `password` | `str \| None` | `default=None`, `min_length=8`, `max_length=128` | no |
   | `ActorLoginDTO` | `InputBaseDTO` | `username` | `str` | ninguna | sí |
   | | | `password` | `str` | ninguna (no reveles las reglas al atacante) | sí |

   `ActorDTO` **no** tiene `password` ni lista de documentos; ningún DTO de entrada tiene `role`.
5. **`auth_dto.py`** (imports: las dos bases; no necesita `Field`):

   | Clase | Hereda | Campo | Tipo | Valor por defecto |
   |---|---|---|---|---|
   | `TokenDTO` | `ReadBaseDTO` | `access_token` | `str` | — |
   | | | `refresh_token` | `str` | — |
   | | | `token_type` | `str` | el texto `"Bearer"` (se asigna directamente como valor del campo) |
   | `RefreshTokenDTO` | `InputBaseDTO` | `refresh_token` | `str` | — |

6. **`document_line_dto.py`** (imports: `Decimal`, `Field`, las dos bases):

   | Clase | Hereda | Campo | Tipo | Restricción | Oblig. |
   |---|---|---|---|---|---|
   | `DocumentLineDTO` | `ReadBaseDTO` | `id` | `int` | — | — |
   | | | `item_id` | `int` | — | — |
   | | | `quantity` | `int` | — | — |
   | | | `price` | `Decimal` | — | — |
   | | | `amount` | `Decimal` | — | — |
   | `DocumentLineCreateDTO` | `InputBaseDTO` | `item_id` | `int` | ninguna | sí |
   | | | `quantity` | `int` | `gt=0` | sí |

   El create **no** tiene `price` ni `amount`: los calcula el servidor.
7. **`document_dto.py`** (imports: `datetime`, `Decimal`, `Field`, las dos bases y, de `dtos.document_line_dto`, `DocumentLineDTO` y `DocumentLineCreateDTO`; por eso el archivo 6 se crea antes):

   | Clase | Hereda | Campo | Tipo | Restricción | Oblig. |
   |---|---|---|---|---|---|
   | `DocumentDTO` | `ReadBaseDTO` | `id` | `int` | — | — |
   | | | `number` | `str` | — | — |
   | | | `created_date` | `datetime` | — | — |
   | | | `description` | `str` | — | — |
   | | | `total_amount` | `Decimal` | — | — |
   | | | `actor_id` | `int` | — | — |
   | | | `document_lines` | `list[DocumentLineDTO]` | — | — |
   | `DocumentCreateDTO` | `InputBaseDTO` | `number` | `str` | `max_length=10` | sí |
   | | | `created_date` | `datetime` | ninguna | sí |
   | | | `description` | `str` | `max_length=100` | sí |
   | | | `document_lines` | `list[DocumentLineCreateDTO]` | `min_length=1` (no puede venir vacía) | sí |

   - `list[OtroDTO]` indica una lista cuyos elementos son de ese DTO; Pydantic valida cada elemento con las reglas del DTO interno.
   - `document_lines` en `DocumentDTO` debe llamarse **igual** que el atributo del modelo `Document`, o `from_attributes` no lo encuentra.
   - `DocumentCreateDTO` **no** tiene `actor_id` (sale del token), `total_amount`, `amount` ni `price`.
8. **Reglas de seguridad (revísalas al terminar):** un DTO de lectura de usuario nunca expone `password`; los DTOs de usuario nunca aceptan `role`; los de documento nunca aceptan `actor_id` ni montos. Los DTOs nunca contienen modelos ORM.

**Cómo probar esta sección** (script temporal `check_dtos.py` en la raíz, sin base de datos):
1. Importar `ItemCreateDTO` y `ValidationError` (`pydantic`).
2. `ItemCreateDTO.model_validate({"name": "Mouse", "price": 10})` debe funcionar.
3. Con un campo extra (`{"name": "x", "price": 1, "role": "admin"}`) debe lanzar `ValidationError`.
4. Con `{"name": "x", "price": 0}` debe lanzar `ValidationError` (por `gt=0`).
5. `DocumentCreateDTO` con `document_lines: []` debe lanzar `ValidationError`.

**Errores frecuentes**

| Mensaje / síntoma | Causa probable |
|---|---|
| `ModuleNotFoundError: No module named 'dtos'` | Falta `dtos/__init__.py` o no ejecutas desde la raíz |
| `Extra inputs are not permitted` al enviar un campo válido | El DTO de entrada no declara ese campo |
| Al construir `DocumentDTO` desde ORM falta `document_lines` | El nombre del atributo no coincide con el del modelo, o el servicio no cargó la relación (ver `selectinload`, sección 8) |
| `Input should be a valid dictionary or instance of ...` al usar `model_validate(obj_orm)` | Falta `from_attributes=True` (¿heredaste de `ReadBaseDTO`?) |
| `Field required` en un update parcial | El campo se declaró sin `= None` |

---

## 6. Protocolos / puertos (`services/protocols.py`)

**Objetivo:** escribir los **contratos** que el dominio necesita del mundo exterior (hashear una contraseña, firmar un token). Los servicios dependerán de estos contratos y nunca de Werkzeug ni de PyJWT (principio D de SOLID).

**Qué es `Protocol` y por qué se hereda de él:**
- Python no tiene la palabra `interface`. Un **contrato** (interfaz) es la lista de métodos, con sus firmas, que una clase debe tener. `Protocol` es la forma de declarar uno.
- **Se hereda de `Protocol` para avisarle al verificador de tipos (Pylance, mypy) que esa clase es un contrato y no una clase normal.** Con eso, cualquier objeto que tenga esos mismos métodos se acepta donde se pida ese tipo.
- Es **tipado estructural**: lo que importa es qué métodos tiene la clase, no de quién hereda. Por eso `WerkzeugPasswordHasher` cumple `PasswordHasher` con solo tener `hash` y `verify`, **sin heredar de él** ni mencionarlo. (Con una clase abstracta `ABC` sí habría que heredar de forma explícita.)
- **Para qué se usa aquí:** los servicios declaran que reciben un `PasswordHasher`, `TokenSigner` o `TokenVerifier`, así nunca importan Werkzeug ni PyJWT. Cambiar de librería solo exige escribir otra clase con los mismos métodos (principio D de SOLID).
- **Los cuerpos son `...`** porque un contrato solo define la firma, no la lógica.
- **Solo se revisa en el editor, no al ejecutar:** si a una implementación le falta un método, Python no avisa al arrancar; el error aparece al llamarlo. Por eso importa que Pylance marque el incumplimiento.

**Por qué los protocolos están en `services/` y las implementaciones en `infrastructure/`:** la separación no es por tipo de archivo, sino por **quién necesita qué**.
- **`services/protocols.py` (el "qué"):** lo que el servicio necesita para hacer su trabajo, dicho en términos de negocio ("necesito algo que hashee contraseñas"). Es parte de la lógica y la define quien lo **usa**, no quien lo implementa.
- **`infrastructure/` (el "cómo"):** la forma concreta de hacerlo con una herramienta externa (Werkzeug, PyJWT). Son detalles técnicos que pueden cambiar sin que el negocio cambie.
- **Comparación con Java:** `infrastructure/` equivale a tu carpeta `impl`. La diferencia es que no cuelga de la interfaz, sino que está en otra capa, para que la dirección de las dependencias sea siempre hacia el negocio.
- **Dirección de las dependencias:** `infrastructure` importa y cumple los protocolos; los servicios **nunca** importan `infrastructure`. Solo `app.py` (la raíz de composición) conoce las clases concretas, las crea y se las entrega a los servicios.
- **Qué ganas:** cambiar de Werkzeug a otra librería de hash, o de PyJWT a otra, solo exige escribir otra clase en `infrastructure/` con los mismos métodos y cambiar una línea en `app.py`; los servicios no se tocan. También puedes probar un servicio entregándole un objeto falso.
- **Regla práctica para no perderte:** si al leer un archivo ves `import werkzeug` o `import jwt`, debe estar en `infrastructure/`. Si ves reglas del negocio, debe estar en `services/`.

**Referencias exactas**

| Símbolo | Se importa desde | Uso |
|---|---|---|
| `Protocol` | `typing` | Clase padre de cada contrato (tipado estructural: quien implemente los mismos métodos cumple el contrato sin heredar) |
| `Any` | `typing` | Tipo del payload: `dict[str, Any]` |

**Paso a paso:** crear `services/protocols.py` con **tres** clases que heredan de `Protocol`. Cada método solo lleva su firma y el cuerpo `...` (sin implementación):

| Clase | Método | Parámetros | Devuelve |
|---|---|---|---|
| `PasswordHasher` | `hash` | `password: str` | `str` |
| `PasswordHasher` | `verify` | `password: str`, `hashed: str` | `bool` |
| `TokenSigner` | `encode` | `payload: dict[str, Any]` | `str` |
| `TokenVerifier` | `decode` | `token: str` | `dict[str, Any]` |

- Mantenerlos pequeños y separados (ISP): firmar y verificar son contratos distintos; el verificador nunca necesita la llave privada.
- No se prueban solos (son solo firmas). Se prueban cuando exista la implementación (sección 7).

**Errores frecuentes**

| Síntoma | Causa |
|---|---|
| `ModuleNotFoundError: No module named 'services'` | Falta `services/__init__.py` |
| Pylance dice que la implementación no cumple el protocolo | Los nombres o parámetros de los métodos no coinciden exactamente |

---

## 7. Adaptadores concretos (`infrastructure/`)

**Objetivo:** escribir las clases reales que cumplen los contratos de la sección 6. Aquí se usan Werkzeug (hashear contraseñas) y PyJWT (firmar y verificar tokens). Es el único lugar, junto con `db.py`, que conoce esas librerías.

**Qué vas a crear en esta sección** (en este orden; cada archivo se escribe completo y se prueba antes de pasar al siguiente):

| Orden | Archivo | Qué contiene |
|---|---|---|
| 1 | `infrastructure/password_hasher.py` | Clase `WerkzeugPasswordHasher` |
| 2 | `infrastructure/jwt_provider.py` | Clases `JwtSigner` y `JwtVerifier` |
| 3 | `check_adapters.py` (raíz, temporal) | Script que prueba los dos archivos anteriores |
| 4 | `app.py` (ya existe, solo se amplía) | Constantes, dos funciones y los objetos del hasher, firmantes y verificadores |

**Antes de empezar:**

- Secciones 2 y 6 terminadas: existen `token_type.py`, `exceptions.py` (con `InvalidTokenError` y `ConfigurationError`) y `services/protocols.py`.
- Llaves RS256 creadas (sección 1, paso 6) y `JWT_PRIVATE_KEY_PATH` / `JWT_PUBLIC_KEY_PATH` en el `.env`, con rutas relativas a `app.py` (ej. `infrastructure/keys/private.pem`).
- `PyJWT` y `cryptography` instalados en el `.venv` activo. Compruébalo con `pip show PyJWT cryptography`: deben aparecer los dos. Si dice `Package(s) not found`, instálalos.

**Tres ideas que necesitas para entender el código (léelas una vez):**

- **Hash de contraseña:** una huella irreversible. Solo se guarda el hash, nunca la contraseña. Werkzeug agrega un valor aleatorio (*salt*), así que la misma contraseña da hashes distintos cada vez; por eso nunca se comparan hashes con `==`, se usa la función de verificación.
- **JWT:** texto de tres partes separadas por puntos: cabecera, contenido (*payload*) y firma. El contenido **no está cifrado** (cualquiera lo lee: nunca pongas contraseñas), pero la **firma** impide modificarlo sin que se note.
- **RS256 y por qué hay dos clases:** usa un par de llaves. La **privada** firma (`JwtSigner`), la **pública** solo verifica (`JwtVerifier`). El verificador nunca recibe la privada: si se filtra, nadie puede fabricar tokens con él.

**Reglas de la carpeta `infrastructure/`:**

- Solo traduce entre el dominio y una librería externa; no contiene lógica de negocio.
- Puede importar de `exceptions.py` y `token_type.py`. Nunca de `routes/`, `repositories/` ni de los servicios.
- No lee `.env` ni archivos: recibe configuración y **contenido** de llaves por parámetro.
- Ninguna excepción de PyJWT sale de aquí; se traducen a `InvalidTokenError`.
- "Implementar" un protocolo no es heredar de él: la clase solo debe tener los mismos métodos, con los mismos nombres de método y de parámetro y el mismo tipo de retorno que en `services/protocols.py`.

---

### Archivo 1: `infrastructure/password_hasher.py`

Crea el archivo vacío dentro de `infrastructure/`. Escribe, de arriba hacia abajo:

**1. Imports:**

- `from werkzeug.security import check_password_hash, generate_password_hash`

**2. La clase `WerkzeugPasswordHasher`.** Sin constructor y sin atributos. Tiene dos métodos; los nombres de método y de parámetro deben ser exactamente los del protocolo `PasswordHasher` (sección 6):

| Método | Parámetros | Devuelve |
|---|---|---|
| `hash` | `self`, `password: str` | `str` |
| `verify` | `self`, `password: str`, `hashed: str` | `bool` |

**3. Cuerpo de `hash`:** una sola instrucción que devuelve el resultado de `generate_password_hash`.

- Se llama con la contraseña como **primer argumento posicional** y `method="scrypt"` **por nombre**. (`scrypt` ya es el método por defecto en Werkzeug 3; se escribe igual para dejarlo explícito.)
- Devuelve un `str` que empieza por `scrypt:` y ya incluye el salt.

**4. Cuerpo de `verify`:** una sola instrucción que devuelve el resultado de `check_password_hash`.

- Se llama con **dos argumentos posicionales, en este orden: primero el hash guardado (`hashed`), después la contraseña en texto plano (`password`)**.
- Ojo: es el orden contrario al de los parámetros de tu método `verify`. Es el error más común de este archivo.
- Devuelve `bool`.

**Pruébalo ahora.** Crea `check_adapters.py` en la **raíz** del proyecto (junto a `app.py`) con esto, de arriba hacia abajo:
1. Importa `WerkzeugPasswordHasher` desde `infrastructure.password_hasher`.
2. **Crea un objeto de esa clase** y guárdalo en una variable llamada `hasher`: se hace llamando a la clase como si fuera una función, `WerkzeugPasswordHasher()`, sin argumentos (la clase no tiene constructor). A ese objeto se le llama *instancia*; con él puedes usar los métodos `hash` y `verify`.
3. **Calcula dos hashes** de la misma contraseña llamando al método con el punto: `hasher.hash("secreto123")`. Guarda el primer resultado en `h1` y el segundo en `h2`.
4. Imprime estas cuatro líneas (con una etiqueta delante para saber cuál es cuál):

| Qué imprimes | Resultado esperado |
|---|---|
| `h1.startswith("scrypt:")` | `True` |
| `h1 == h2` | `False` (aunque la contraseña es la misma) |
| `hasher.verify("secreto123", h1)` | `True` |
| `hasher.verify("otra", h1)` | `False` |

Ejecútalo desde la raíz con el `.venv` activo: `python check_adapters.py`. Si algo no coincide, mira la tabla de errores al final de la sección. No sigas hasta que las cuatro sean correctas.

---

### Archivo 2: `infrastructure/jwt_provider.py`

Crea el archivo vacío dentro de `infrastructure/`. Contiene **dos clases y una constante**. Escribe, de arriba hacia abajo:

**1. Imports** (escríbelos en este orden, con una línea en blanco entre grupos):

Biblioteca estándar:

- `import uuid`: para generar el `jti` (`uuid.uuid4()`).
- `from datetime import datetime, timedelta, timezone`: hora actual en UTC y duración del token.
- `from typing import Any`: para tipar el payload como `dict[str, Any]`.

Librería externa:

- `import jwt`: es el paquete `PyJWT`; firma y verifica.

Módulos propios:

- `from exceptions import InvalidTokenError`: la excepción que lanza el verificador.
- `from token_type import TokenType`: tipo del token (`ACCESS` / `REFRESH`).

Importa `jwt` completo (no sus clases sueltas): PyJWT también tiene una `InvalidTokenError`. Así, `jwt.algo` es de PyJWT y `InvalidTokenError` sin prefijo es la tuya.

**2. Constante a nivel de módulo** (justo debajo de los imports, fuera de las clases): una variable `_ALGORITHM` con el texto `"RS256"`. Las dos clases la usan; así el algoritmo no se escribe dos veces.

**3. Clase `JwtSigner`: constructor `__init__`.** Parámetros, en este orden (todos obligatorios):

| Parámetro | Tipo | Qué es |
|---|---|---|
| `private_key` | `str` | El **contenido** del `.pem` privado (no la ruta) |
| `issuer` | `str` | Valor para el claim `iss` |
| `audience` | `str` | Valor para el claim `aud` |
| `token_type` | `TokenType` | Tipo de token que firma esta instancia |
| `expires_delta` | `timedelta` | Cuánto dura cada token |

Devuelve `None`. Cada parámetro se guarda en un atributo de la instancia con el mismo nombre precedido de `_` (ej. `self._private_key`).

**4. Clase `JwtSigner`: método `encode(self, payload: dict[str, Any]) -> str`.** Aquí se arma el contenido del token. Entra poco y debe salir más:

- **Lo que entra (`payload`):** solo dos datos, que pone el servicio (sección 9). Ejemplo: `sub` = `"1"` y `role` = `"user"`.
- **Lo que hay que firmar:** esos dos datos **más seis** que agrega este método. Esos seis **no vienen en `payload`**: salen de los atributos que guardaste en el constructor (punto 3), de la hora actual y de `uuid`.

Escribe, en este orden:

1. **La hora actual:** `datetime.now(timezone.utc)`, guardada en una variable (llámala `now`). Una sola vez, para que `iat` y `exp` salgan del mismo instante. Sin `timezone.utc` la hora no tendría zona y `exp` saldría mal.

2. **Un diccionario nuevo** (llámalo `claims`) que empieza como **una copia de `payload`** (con `dict(payload)`; no modifiques el original, es del llamador) y al que le agregas estas seis claves. Esta tabla dice **de dónde sale cada valor**:

| Clave | De dónde sale el valor | Ejemplo del valor |
|---|---|---|
| `sub` y `role` | **Ya están** en la copia de `payload`. No las toques | `"1"` y `"user"` |
| `type` | Del atributo que guardaste en el constructor para `token_type` (`self._token_type`), usando su `.value` | `"access"` |
| `jti` | Lo generas aquí: `str(uuid.uuid4())`. Es un id único por token; permite revocar refresh tokens | `"3f2b9c1e-..."` |
| `iss` | Del atributo `self._issuer` (constructor) | `"mi-api"` |
| `aud` | Del atributo `self._audience` (constructor) | `"mi-api-clientes"` |
| `iat` | La variable `now` del paso 1 (momento de emisión) | la hora actual |
| `exp` | `now` + el atributo `self._expires_delta` (constructor). Es el momento de vencimiento | la hora actual + 15 minutos |

   Con el ejemplo, `claims` queda con 8 claves: `sub`, `role`, `type`, `jti`, `iss`, `aud`, `iat`, `exp`. PyJWT convierte `iat` y `exp` a número por ti al firmar.

3. **Firmar y devolver:** `jwt.encode` con **dos argumentos posicionales** (el diccionario del punto 2, la llave privada guardada) y **un argumento por nombre**: `algorithm=_ALGORITHM`. Devuelve un `str` (en PyJWT 2.x ya no es `bytes`). Si omites `algorithm`, PyJWT usa HS256 y falla con una llave RSA.

**5. Clase `JwtVerifier`: constructor `__init__`.** Parámetros, en este orden:

| Parámetro | Tipo | Qué es |
|---|---|---|
| `public_key` | `str` | El **contenido** del `.pem` público. **Nunca** recibe la privada |
| `issuer` | `str` | Debe ser igual al del firmante |
| `audience` | `str` | Debe ser igual al del firmante |
| `expected_type` | `TokenType` | El único tipo de token que este verificador acepta |

Devuelve `None`. Cada parámetro se guarda en un atributo con `_` delante.

**6. Clase `JwtVerifier`: método `decode(self, token: str) -> dict[str, Any]`.** Devuelve los claims o lanza `InvalidTokenError`. Escribe, en este orden:

1. **Bloque `try`** con una sola instrucción: guardar en una variable el resultado de `jwt.decode`, llamado así:

   - **Dos argumentos posicionales:** el token y la llave pública guardada.
   - `algorithms=` por nombre: una **lista** con `_ALGORITHM` (`["RS256"]`). Es obligatorio y debe ser lista; sin él PyJWT falla, y es lo que impide que un atacante elija otro algoritmo.
   - `issuer=` por nombre: el `issuer` guardado.
   - `audience=` por nombre: el `audience` guardado.
   - `options=` por nombre: un **diccionario** con una sola clave `"require"` cuyo valor es una **lista de textos**: `"exp"`, `"iat"`, `"iss"`, `"aud"`, `"sub"`, `"type"`, `"jti"`. Si pones `require` suelto fuera de `options`, PyJWT lo ignora sin avisar y no exige nada.
   - Con esto `jwt.decode` ya valida: la firma, que no haya vencido, que `iss` y `aud` coincidan y que estén los claims de `require`. **No** valida `type`: eso lo haces tú en el punto 3. Devuelve un `dict`.
2. **Bloque `except jwt.PyJWTError as exc`** (clase base de todas las excepciones de PyJWT): lanza `InvalidTokenError()` **sin argumentos** (mensaje genérico a propósito: no des pistas de por qué falló) y encadénala con `from exc` para no perder la causa al depurar.
3. **Fuera del `try/except`:** si el claim `type` del resultado es distinto del valor de texto (`.value`) de `expected_type`, lanza `InvalidTokenError()`. Así un refresh token no sirve como access token ni al revés.
4. **Devuelve** el diccionario.

**Pruébalo ahora.** Amplía `check_adapters.py` (a continuación de lo que ya tiene, de arriba hacia abajo):

1. **Imports que agregas arriba del script:**

   - `from datetime import timedelta`
   - `from pathlib import Path`
   - `from exceptions import InvalidTokenError`
   - `from token_type import TokenType`
   - `from infrastructure.jwt_provider import JwtSigner, JwtVerifier`
2. **Preparación**, de arriba hacia abajo:

   1. **Lee las llaves.** Guarda en una variable llamada `private_key` el resultado de `Path("infrastructure/keys/private.pem").read_text()`, y en otra llamada `public_key` el de `Path("infrastructure/keys/public.pem").read_text()`. Cada llamada devuelve un `str` con el **contenido** del archivo (no la ruta); por eso el script se ejecuta siempre desde la raíz. Comprueba imprimiendo el inicio de cada una: `private_key` empieza con `-----BEGIN PRIVATE KEY-----` y `public_key` con `-----BEGIN PUBLIC KEY-----`.
   2. **Define `issuer` y `audience`:** dos variables con un texto cualquiera (ej. `"mi-api"` y `"mi-api-clientes"`).
   3. **Crea `signer`:** `JwtSigner(private_key, issuer, audience, TokenType.ACCESS, timedelta(minutes=15))`.
   4. **Crea `verifier`:** `JwtVerifier(public_key, issuer, audience, TokenType.ACCESS)`.
3. **Pruebas.** Cada prueba imprime una etiqueta delante (ej. `"4 refresh vs access:"`) para saber de qué prueba es cada línea.

   **Patrón de las pruebas de rechazo (4 a 8).** Todas hacen lo mismo: preparan un token o un verificador "malo" y comprueban que `decode` lo rechace. Envuelve la llamada a `decode` en un `try/except InvalidTokenError`:

   - Dentro del `try`, después de la llamada a `decode`, imprime `ACEPTADO (mal)`. Esa línea solo se ejecuta si `decode` **no** lanzó nada, es decir, si el verificador dejó pasar algo que debía rechazar.
   - En el `except InvalidTokenError`, imprime `rechazado`. Es el resultado correcto.

   Las pruebas 1 a 3 y 9 no llevan `try/except`.

| # | Qué haces, paso a paso | Resultado esperado | Por qué |
|---|---|---|---|
| 1 | Guarda en `token` el resultado de `signer.encode({"sub": "1", "role": "user"})`. Imprime `type(token)` | `<class 'str'>` | `jwt.encode` devuelve texto, no bytes |
| 2 | Guarda en una variable el resultado de `verifier.decode(token)` e imprímela | Un diccionario con exactamente las claves `sub`, `role`, `type`, `jti`, `iss`, `aud`, `iat`, `exp`; `type` vale `access` | Son los 2 datos del payload más los 6 que agrega `encode` |
| 3 | Imprime `len(token.split("."))` | `3` | Un JWT son tres partes separadas por puntos: cabecera, contenido y firma |
| 4 | Crea un segundo verificador igual que `verifier` pero con `TokenType.REFRESH`. Con él, llama a `decode` con el **mismo** `token` de la prueba 1 | `rechazado` | El token dice `type = "access"` y este verificador solo acepta `"refresh"`. Es el chequeo que haces tú fuera del `try/except` de `decode` |
| 5 | Crea un segundo firmante igual que `signer` pero con `timedelta(seconds=-1)` como duración. Con él, genera un token con `encode` (cualquier payload con `sub`). Con el `verifier` normal, llama a `decode` con ese token | `rechazado` | La duración es negativa: `exp` queda en el pasado y el token nace vencido |
| 6 | Llama a `verifier.decode("abc")` | `rechazado` | `"abc"` no tiene el formato de un JWT |
| 7 | Crea un segundo verificador igual que `verifier` pero con otro texto como `audience` (ej. `"otra-audiencia"`). Con él, llama a `decode` con `token` | `rechazado` | El claim `aud` del token no coincide con el que espera este verificador |
| 8 | Parte `token` con `token.split(".")` y guarda la lista de tres textos. Cambia el **primer carácter** del texto del medio por otro distinto (los textos de Python no se modifican en su sitio: arma uno nuevo con el carácter nuevo más el resto del original desde la posición 1). Vuelve a unir los tres con `".".join(...)` y llama a `decode` con el resultado | `rechazado` | La firma ya no corresponde al contenido modificado. Demuestra que nadie puede alterar el contenido sin que se note. No cambies el último carácter de una parte: a veces el decodificador lo ignora y el token queda igual |
| 9 | Con `signer`, genera dos tokens del **mismo** payload. El `jti` va dentro del token, así que haz `verifier.decode` de cada uno y toma la clave `"jti"` de cada diccionario. Imprime si los dos son iguales (`==`) | `False` | `encode` genera un `uuid4` nuevo en cada llamada; el `jti` permite revocar refresh tokens uno por uno |

Ejecuta `python check_adapters.py`. Si las nueve son correctas, ya puedes seguir. Cuando termines la sección borra el script o agrégalo al `.gitignore`.

---

### Archivo 3: `app.py` (ya existe; se amplía)

`app.py` es la **raíz de composición**: el único archivo que crea las clases concretas y las entrega a quien las necesita. Aquí solo se preparan las piezas; todavía nada las usa. Todo va a **nivel de módulo** (sin meterlo dentro de `if __name__ == "__main__":`). Estado de partida: el `app.py` de la sección 1 (imports, `load_dotenv()`, `app = Flask(__name__)`, `/health`, bloque `__main__` con `app.run`).

Haz estos cuatro cambios, **de arriba hacia abajo**:

**1. Agrega estos imports** al bloque de imports (los que ya estén, no los repitas):

- `import os`: leer variables de entorno.
- `from datetime import timedelta`: duración de los tokens.
- `from pathlib import Path`: rutas de las llaves.
- `from exceptions import ConfigurationError`: error de configuración.
- `from token_type import TokenType`: tipo de cada firmante/verificador.
- `from infrastructure.password_hasher import WerkzeugPasswordHasher`
- `from infrastructure.jwt_provider import JwtSigner, JwtVerifier`

**2. Justo debajo de `load_dotenv()`** (las variables del `.env` solo existen después de cargarlo) y **antes** de `app = Flask(__name__)`, define tres constantes:

| Nombre | Valor | Para qué |
|---|---|---|
| `BASE_DIR` | `Path(__file__).resolve().parent` | La carpeta donde está `app.py`. Las rutas del `.env` se resuelven a partir de ella, sin depender de desde dónde ejecutes el programa |
| `JWT_ISSUER` | un texto fijo con el nombre de tu app (ej. `"mi-api"`) | El `issuer` de **todos** los firmantes y verificadores |
| `JWT_AUDIENCE` | otro texto fijo (ej. `"mi-api-clientes"`) | El `audience` de todos |

**3. Debajo de las constantes, define dos funciones:**

| Función | Parámetros | Devuelve | Qué hace, en orden |
|---|---|---|---|
| `get_int_env` | `name: str`, `default: int` | `int` | (1) Lee `os.getenv(name)`. (2) Si no existe o está vacía, devuelve `default`. (3) Intenta convertirla con `int(...)`; si lanza `ValueError`, lanza `ConfigurationError` con un mensaje que incluya `name`. (4) Si el número es menor o igual a 0, lanza `ConfigurationError` también. (5) Devuelve el número |
| `read_key` | `env_name: str` | `str` | (1) Lee la variable de entorno `env_name` con `os.getenv` (contiene una **ruta**). (2) Si no existe, lanza `ConfigurationError` con un mensaje que incluya `env_name`. (3) Devuelve el **contenido** del archivo: `(BASE_DIR / ruta).read_text()` |

**4. Debajo de las funciones y antes de `app = Flask(__name__)`, crea estas variables, en este orden:**

| Variable | Se crea con | Notas |
|---|---|---|
| `hasher` | `WerkzeugPasswordHasher()` | Sin argumentos |
| `private_key` | `read_key("JWT_PRIVATE_KEY_PATH")` | |
| `public_key` | `read_key("JWT_PUBLIC_KEY_PATH")` | |
| `access_signer` | `JwtSigner(private_key, JWT_ISSUER, JWT_AUDIENCE, TokenType.ACCESS, timedelta(minutes=<n>))` | `<n>` = `get_int_env("ACCESS_TOKEN_EXPIRES_MINUTES", 15)`. Cinco argumentos, en ese orden |
| `refresh_signer` | `JwtSigner(private_key, JWT_ISSUER, JWT_AUDIENCE, TokenType.REFRESH, timedelta(days=<n>))` | `<n>` = `get_int_env("REFRESH_TOKEN_EXPIRES_DAYS", 7)` |
| `access_verifier` | `JwtVerifier(public_key, JWT_ISSUER, JWT_AUDIENCE, TokenType.ACCESS)` | Cuatro argumentos, en ese orden |
| `refresh_verifier` | `JwtVerifier(public_key, JWT_ISSUER, JWT_AUDIENCE, TokenType.REFRESH)` | |

Hay dos pares firmante/verificador porque cada uno acepta un solo tipo de token y los dos tienen duración distinta.

**Pruébalo ahora:**
1. Ejecuta con `F5` (o `python app.py`): debe arrancar sin errores y `/health` debe seguir respondiendo `{"status":"ok"}`.
2. Pon `ACCESS_TOKEN_EXPIRES_MINUTES=abc` en el `.env` y arranca: debe fallar con `ConfigurationError` y un mensaje que nombre la variable. Pon `0`: debe fallar también. Restaura el valor (o bórrala).
3. Cambia `JWT_PRIVATE_KEY_PATH` a una ruta que no existe y arranca: debe fallar con `FileNotFoundError`. Restáurala.

---

### Errores frecuentes de toda la sección

| Mensaje / síntoma | Archivo | Causa probable |
|---|---|---|
| `ModuleNotFoundError: No module named 'jwt'` | `jwt_provider.py` | Falta `PyJWT` en el `.venv` activo, o instalaste el paquete `jwt`, que es otro. El correcto: `pip install PyJWT` |
| `ValueError: ... could not deserialize key data` / `Could not parse the provided public key` | `jwt_provider.py` / `app.py` | El archivo no es un `.pem` válido, o pasaste la **ruta** en vez del **contenido** |
| `Algorithm 'RS256' could not be found` | `jwt_provider.py` | Falta `cryptography`: `pip install cryptography` |
| `FileNotFoundError` al leer la llave | `app.py` | La ruta del `.env` no es relativa a `app.py`, o no generaste las llaves |
| `verify` siempre da `False` | `password_hasher.py` | Argumentos de `check_password_hash` en orden invertido (primero el hash guardado) |
| `InvalidTokenError` siempre, aunque el token es reciente | `jwt_provider.py` / `app.py` | `issuer` o `audience` distintos entre firmante y verificador; `expected_type` equivocado; o `sub` enviado como número (debe ser `str`: en la sección 9 usa `str(id)`) |
| Aviso `RemovedInPyjwt3Warning ... Unsupported kwargs: ('require',)` y no se exigen los claims | `jwt_provider.py` | `require` quedó suelto en `jwt.decode`; debe ir **dentro** del diccionario `options` |
| `DecodeError: It is required that you pass in a value for the "algorithms" argument` | `jwt_provider.py` | Falta `algorithms` en `jwt.decode`, o lo pasaste como texto en vez de lista |
| `NameError: name 'InvalidTokenError' is not defined` | `jwt_provider.py` | Falta el import desde `exceptions`, o escribiste una clase de PyJWT sin el prefijo `jwt.` |
| `exp` mal calculado, token vencido al instante | `jwt_provider.py` | `datetime.now()` sin `timezone.utc` |
| Pylance dice que la clase no cumple el protocolo | ambos | Nombres de método o de parámetro distintos a los de `services/protocols.py` |
| `ModuleNotFoundError: No module named 'infrastructure'` | `check_adapters.py` | Ejecutaste el script desde otra carpeta, o falta `infrastructure/__init__.py` |

---

## 8. Capa de repositorios (`repositories/`)

**Objetivo:** aislar todo el acceso a la base de datos. Un repositorio responde preguntas sobre datos ("¿existe este actor?", "dame los documentos de este actor"); no decide qué significa la respuesta para el negocio (eso es de los servicios, sección 9) y **nunca hace `commit`**. Además se escribe el `UnitOfWork`, que abre y cierra la sesión de cada caso de uso.

**Qué vas a crear en esta sección** (en este orden; cada archivo se escribe completo y se prueba antes de pasar al siguiente, salvo el 1, que se prueba junto con el 2). Además, un script temporal `check_repositories.py` en la raíz, que se crea en el Archivo 2 y se amplía en cada archivo:

| Orden | Archivo | Qué contiene |
|---|---|---|
| 1 | `repositories/base_repository.py` | Clase `BaseRepository` (operaciones comunes) |
| 2 | `repositories/item_repository.py` | Clase `ItemRepository` |
| 3 | `repositories/actor_repository.py` | Clase `ActorRepository` |
| 4 | `repositories/refresh_token_repository.py` | Clase `RefreshTokenRepository` |
| 5 | `repositories/document_repository.py` | Clase `DocumentRepository` |
| 6 | `repositories/unit_of_work.py` | Clase `UnitOfWork` |
| 7 | `app.py` (ya existe, solo se amplía) | `engine`, `session_factory` y `uow_factory` |

**Antes de empezar:**

- Secciones 3, 4 y 4.1 terminadas: las **tablas ya existen en PostgreSQL** (`alembic upgrade head` ejecutado) y `DATABASE_URL` está en el `.env`.
- Sección 2 terminada: `exceptions.py` tiene `NotFoundError` y `ConflictError`.
- Existe `repositories/__init__.py` (aunque esté vacío). Si falta, los imports `from repositories...` fallan con `ModuleNotFoundError`.

**Cuatro ideas que necesitas para entender el código (léelas una vez):**

- **Sesión (`Session`):** la "conversación" con la base de datos. Todo lo que haces con ella (agregar, modificar, borrar) queda **pendiente** hasta que se confirma con `commit()`. Si algo falla, `rollback()` descarta lo pendiente.
- **`flush` vs `commit`:** `flush()` envía los cambios pendientes a la base (se ejecuta el `INSERT`, se asigna el `id` y se detectan duplicados), pero la transacción sigue abierta y se puede deshacer. `commit()` la confirma. Los repositorios solo hacen `flush`; el `commit` lo decide el servicio.
- **Unidad de trabajo (`UnitOfWork`):** una transacción = un caso de uso. Abre una sesión nueva al entrar al `with`, entrega los repositorios que comparten esa sesión y, al salir, hace `rollback` si hubo una excepción y cierra la sesión siempre.
- **Por qué `selectinload`:** al cerrar la sesión, los objetos quedan "desconectados" y leer una relación que no se cargó lanza `DetachedInstanceError`. `selectinload` carga la relación **antes** de cerrar.

**Reglas de la carpeta `repositories/`:**

- Solo habla con la base de datos; no contiene lógica de negocio ni conoce DTOs, Flask ni los servicios.
- Puede importar de `models/`, `exceptions.py` e `infrastructure/db.py`. Nunca de `routes/`, `services/` ni `dtos/`.
- **Nunca** llama a `commit()` ni a `rollback()` (solo el `UnitOfWork` lo hace).
- Traduce los errores de SQLAlchemy a excepciones de dominio: ninguna `IntegrityError` sale de aquí.
- Un archivo por repositorio, nombrado `<entidad>_repository.py`.

---

### Archivo 1: `repositories/base_repository.py`

Crea el archivo vacío dentro de `repositories/`. Contiene el `TypeVar` y la clase `BaseRepository`. Escribe, de arriba hacia abajo:

**1. Imports** (con una línea en blanco entre grupos):

Biblioteca estándar:

- `from typing import Any, Generic, Sequence, TypeVar`: `Generic` y `TypeVar` hacen la clase genérica; `Sequence` y `Any` solo tipan.

Librerías externas:

- `from sqlalchemy import select`: construye las consultas.
- `from sqlalchemy.orm import Session`: solo para tipar el parámetro.
- `from sqlalchemy.exc import IntegrityError`: se captura al hacer `flush`.

Módulos propios:

- `from exceptions import ConflictError, NotFoundError`: excepciones de dominio.
- `from infrastructure.db import Base`: cota del `TypeVar`.

**2. El `TypeVar`.** Justo debajo de los imports, escribe una variable llamada `T` que valga `TypeVar("T", bound=Base)`.

*Para qué sirve.* `BaseRepository` lo van a usar todos los repositorios, y cada uno maneja un modelo distinto: `get_by_id` devuelve un `Item` en un repositorio y un `Actor` en otro. `T` es un **comodín de tipo**: un marcador de posición que representa "el modelo con el que se configuró este repositorio". Se rellena después, en el Archivo 2, cuando escribas `ItemRepository(BaseRepository[Item])`: ahí `T` pasa a significar `Item`.

*Qué es cada parte de la línea:*

| Parte | Qué significa |
|---|---|
| `T = ...` | Una variable normal de Python. Por convención se llama `T` |
| `TypeVar` | La función de `typing` que crea el comodín (ya la importaste en el punto 1) |
| `"T"` (primer argumento, entre comillas) | El nombre del comodín. Debe ser **igual** al de la variable a la izquierda del `=` |
| `bound=Base` (por nombre) | Restricción: `T` solo puede ser `Base` o una clase que herede de `Base`, es decir, un modelo. Si pones `BaseRepository[str]`, el editor te avisa |

*Cómo se usa en el resto del archivo:* en la anotación de la clase (`Generic[T]`, punto 3), en el parámetro `model: type[T]` (el constructor recibe la **clase** `T`, no un objeto) y en los retornos `-> T`, `-> Sequence[T]`.

*Qué ganas y qué no:*

- Ganas que el editor (Pylance) sepa que `ItemRepository.get_by_id` devuelve un `Item`: te autocompleta `item.name` y te avisa si escribes `item.nombre`.
- No cambia nada al ejecutar el programa: Python ignora `T` en tiempo de ejecución. Si lo escribes mal, el código sigue corriendo; solo pierdes esos avisos del editor.

**3. La clase `BaseRepository(Generic[T])`.** Atributos de clase (a nivel de clase, antes del constructor):

| Atributo | Valor inicial | Para qué |
|---|---|---|
| `updatable` | `frozenset()` (conjunto inmutable vacío) | Nombres de las columnas que `update` puede modificar. Cada repositorio hijo lo reemplaza. Es `frozenset` y no `set` porque es compartido por todas las instancias y no debe poder modificarse por accidente |
| `load_options` | `()` (tupla vacía) | Opciones de carga de relaciones (`selectinload(...)`). Cada repositorio hijo lo reemplaza si lo necesita |

**4. Constructor `__init__`.** Parámetros, en este orden:

| Parámetro | Tipo | Qué es |
|---|---|---|
| `session` | `Session` | La sesión del `UnitOfWork`. El repositorio no la crea ni la cierra |
| `model` | `type[T]` | La **clase** del modelo (ej. `Item`, sin paréntesis) |

Devuelve `None`. Guarda cada parámetro en un atributo con `_` delante (`self._session`, `self._model`).

**Métodos (pasos 5 a 9).** Se escriben **uno por uno, en este orden**, porque cada uno reutiliza lo del anterior. Los nombres de método y de parámetro deben ser exactamente los que indica cada paso.

**5. Método `get_all`.** Devuelve todas las filas de la tabla. Es el más simple: se escribe primero.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self` | `Sequence[T]` | nada (si no hay filas, devuelve una lista vacía) |

Llamadas de SQLAlchemy que usa (verificadas con SQLAlchemy 2.x):

| Llamada | Argumentos | Devuelve |
|---|---|---|
| `select(self._model)` | Un argumento posicional: la clase del modelo | Una consulta (`Select`). Todavía no toca la base |
| `consulta.options(*self.load_options)` | Las opciones **desempaquetadas** con `*` (si la tupla está vacía no cambia nada) | La misma consulta con las opciones agregadas |
| `self._session.execute(consulta)` | La consulta | Un `Result` (todavía no son objetos del modelo) |
| `resultado.scalars().all()` | Sin argumentos | Una lista con los objetos del modelo (vacía si no hay) |

Dos aclaraciones antes de escribirlo:

- **`*self.load_options`:** `load_options` es una tupla (por ahora vacía: `()`). El `*` delante "desempaqueta" la tupla y pasa cada elemento como un argumento separado. Con la tupla vacía no se pasa ninguno y la consulta queda igual; cuando un repositorio hijo defina `selectinload(...)`, se pasa ese. Escríbelo siempre, aunque ahora esté vacía.
- **`.scalars()`:** `execute` devuelve **filas**, y cada fila es una tupla con una columna (aquí, el objeto del modelo). `.scalars()` toma la primera columna de cada fila, y así `.all()` entrega los objetos (`Item`, `Actor`...) y no tuplas de un elemento.

Escríbelo en este orden, guardando cada resultado en una variable (así cada línea hace una sola cosa):

1. **`consulta`** = `select(self._model)` encadenado con `.options(*self.load_options)`. Todavía no se ejecuta nada.
2. **`resultado`** = `self._session.execute(consulta)`. Aquí es donde se consulta la base.
3. **Devuelve** `resultado.scalars().all()`.

Cuando lo termines, el método tiene tres líneas de cuerpo.

**6. Método `get_by_id`.** Devuelve la fila con ese `id`, o lanza `NotFoundError` si no existe. Reutiliza lo del paso anterior y agrega un filtro.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `entity_id: int` | `T` | `NotFoundError` |

Llamadas nuevas:

| Llamada | Argumentos | Devuelve | Lanza |
|---|---|---|---|
| `consulta.where(condicion)` | Una condición, ej. `self._model.id == entity_id` (el operador `==` entre una columna y un valor **no** compara: construye la condición SQL) | La consulta con el filtro | nada |
| `resultado.scalar_one_or_none()` | Sin argumentos | El objeto, o `None` si no hay filas | `MultipleResultsFound` si hay más de una |

Dos aclaraciones antes de escribirlo:

- **`.where(...)` va encadenado a la consulta**, después de `.options(...)`, y se escribe **sin** el `*`: recibe una sola condición, no una tupla.
- **Aquí no se usa `.scalars()`:** `scalar_one_or_none()` ya extrae el objeto de la fila y devuelve **uno solo** (o `None`), no una lista. Se llama directamente sobre el `resultado`.

Escríbelo en este orden, guardando cada resultado en una variable:

1. **`consulta`** = `select(self._model)` encadenado con `.options(*self.load_options)` y `.where(self._model.id == entity_id)`. Es la misma consulta de `get_all` con el filtro agregado.
2. **`resultado`** = `self._session.execute(consulta)`.
3. **`entidad`** = `resultado.scalar_one_or_none()`.
4. **Si `entidad` es `None`**, lanza `NotFoundError()` (con la palabra `raise`; el mensaje genérico de la clase ya sirve).
5. **Devuelve** `entidad`.

Los métodos `update` y `delete` usan este para obtener el objeto, así que debe quedar escrito antes.

**7. Método `create`.** Inserta un objeto nuevo y lo devuelve ya con su `id`, **sin hacer `commit`**.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `entity: T` | `T` | `ConflictError` |

Llamadas nuevas:

| Llamada | Argumentos | Devuelve | Lanza |
|---|---|---|---|
| `self._session.add(objeto)` | El objeto a insertar | `None`. Queda pendiente: aún no hay `id` | nada |
| `self._session.flush()` | Sin argumentos | `None`. Ejecuta el `INSERT` y asigna el `id` (y los valores `default` del modelo) | `IntegrityError` (valor duplicado en una columna `unique`, o FK inválida) |

Dos aclaraciones antes de escribirlo:

- **Por qué `flush` y no `commit`:** `add` solo deja el objeto pendiente. `flush()` lo envía a la base (aquí se detectan los duplicados y se asigna el `id`), pero la transacción sigue abierta: el `commit` lo hará el servicio.
- **`try / except ... as exc` y `raise ... from exc`:** el `try` ejecuta lo que está dentro; si salta una `IntegrityError`, Python pasa al `except` y guarda el error en la variable `exc`. Ahí lanzas **tu** excepción con `raise ConflictError() from exc`: el `from exc` conserva el error original como causa, para poder depurar.

Escríbelo en este orden:

1. `self._session.add(entity)`.
2. Abre un `try:` y, dentro, solo `self._session.flush()`.
3. `except IntegrityError as exc:` y, dentro, `raise ConflictError() from exc`.
4. Fuera del `try/except`, **devuelve** `entity`.

**Cuándo se asigna el `id`:** la base de datos lo genera al ejecutar el `INSERT`, y el `INSERT` se ejecuta en el `flush()` (línea 2), no en el `add`. Línea por línea, mirando `entity.id`:

| Después de... | `entity.id` vale | Qué pasó |
|---|---|---|
| Crear el objeto (antes de llamar a `create`) | `None` | El objeto solo existe en Python; la base no lo conoce |
| `add(entity)` | `None` | Solo quedó pendiente; todavía no se envió nada a la base |
| `flush()` | Un número (ej. `7`) | Se ejecutó el `INSERT`, la base generó el `id` y SQLAlchemy lo **escribió dentro del mismo objeto `entity`** |
| `commit()` (lo hace el servicio, después) | El mismo número | Se confirmó la transacción; el `id` no cambia |

**Por qué se devuelve `entity` si ya la recibías:** es el **mismo objeto**, no una copia. `create` no construye uno nuevo: toma el que le pasaron, SQLAlchemy lo modifica por dentro en el `flush` (le pone el `id` y los valores `default` del modelo), y al devolverlo entregas ese objeto ya completo. Quien llama lo recibe así:

- Antes: `item = Item(name="Mesa", price=...)` → `item.id` es `None`.
- Después: `guardado = repositorio.create(item)` → `guardado.id` es un número, y `guardado is item` es `True` (son el mismo objeto).

Devolverlo no es obligatorio técnicamente (quien llama ya tiene la variable), pero se hace por tres razones: (1) deja claro que el objeto devuelto es el que ya tiene `id`; (2) permite escribir `item = uow.items.create(Item(...))` en una sola línea sin guardar antes el objeto en una variable; (3) mantiene el mismo patrón que `get_by_id` y `update`, que también devuelven `T`.

**8. Método `update`.** Cambia columnas de un objeto existente y lo devuelve.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `entity_id: int`, `data: dict[str, Any]` (nombre de columna → valor nuevo) | `T` | `NotFoundError`, `ConflictError` |

No usa llamadas nuevas de SQLAlchemy: combina `get_by_id` (paso 6) con `flush` (paso 7) y `setattr` de Python (`setattr(objeto, "nombre", valor)` equivale a `objeto.nombre = valor`, pero con el nombre en un texto).

Dos aclaraciones antes de escribirlo:

- **`data.items()`** devuelve las parejas `(clave, valor)` del diccionario. Con `for clave, valor in data.items():` recorres una pareja por vuelta. Ejemplo: si `data` es `{"name": "Mesa", "id": 5}`, la primera vuelta tiene `clave = "name"` y `valor = "Mesa"`.
- **`self.updatable`** es el conjunto de columnas permitidas (cada repositorio hijo lo define). La pregunta `clave in self.updatable` devuelve `True` o `False`. Las claves que no estén se **ignoran en silencio**: así nadie cambia `id` ni `role` por accidente.

Escríbelo en este orden:

1. **`entidad`** = `self.get_by_id(entity_id)`. Si no existe, ya lanza `NotFoundError` y el método termina ahí.
2. Un `for clave, valor in data.items():`.
3. Dentro del `for`, un `if clave in self.updatable:` y, dentro del `if`, `setattr(entidad, clave, valor)`.
4. Después del `for` (sin sangría de más), un `try:` con solo `self._session.flush()` y un `except IntegrityError as exc:` que lance `ConflictError()` con `from exc`, igual que en `create`.
5. **Devuelve** `entidad`.

**9. Método `delete`.** Borra un objeto existente.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `entity_id: int` | `None` | `NotFoundError`, `ConflictError` |

Llamada nueva:

| Llamada | Argumentos | Devuelve | Lanza |
|---|---|---|---|
| `self._session.delete(objeto)` | El objeto a borrar | `None`. Queda pendiente hasta el `flush` | nada |

Ojo con el nombre: tu método se llama `delete` y el de la sesión también (`self._session.delete`); son distintos. El de la sesión borra un objeto que ya tienes; el tuyo recibe un `id`, busca el objeto y lo borra.

Escríbelo en este orden:

1. **`entidad`** = `self.get_by_id(entity_id)`. Si no existe, lanza `NotFoundError` y termina.
2. Abre un `try:` y, dentro, dos líneas en este orden: `self._session.delete(entidad)` y `self._session.flush()`. El borrado real ocurre en el `flush`.
3. `except IntegrityError as exc:` y, dentro, `raise ConflictError() from exc`. Salta cuando otra tabla referencia esa fila (por ejemplo, borrar un actor que todavía tiene refresh tokens).
4. No hay `return`: el método devuelve `None`.

Este archivo todavía no se puede probar solo: `BaseRepository` necesita un modelo concreto. Pasa al Archivo 2 y pruébalos juntos.

---

### Archivo 2: `repositories/item_repository.py`

Crea el archivo vacío dentro de `repositories/`. Escribe, de arriba hacia abajo:

**1. Imports:**

Librerías externas:

- `from sqlalchemy.orm import Session`: para tipar el constructor.

Módulos propios:

- `from models.item_model import Item`: el modelo que maneja.
- `from repositories.base_repository import BaseRepository`: la clase padre.

**2. La clase `ItemRepository(BaseRepository[Item])`.** Dos elementos:

| Elemento | Detalle |
|---|---|
| Atributo de clase `updatable` | `frozenset({"name", "price"})`: las únicas columnas que se pueden modificar |
| Constructor `__init__(self, session: Session) -> None` | Un solo parámetro. Llama al constructor del padre con `session` y la clase `Item`, en ese orden |

El constructor recibe **solo** la sesión: es lo que el `UnitOfWork` le va a pasar, sin saber qué modelo maneja cada repositorio.

**Pruébalo ahora.** Crea `check_repositories.py` en la **raíz** (junto a `app.py`). Necesita las tablas creadas. De arriba hacia abajo:

1. **Imports:** `from decimal import Decimal`, `from dotenv import load_dotenv`, `import os`, `from infrastructure.db import create_db_engine, create_session_factory`, `from sqlalchemy.orm import Session`, `from exceptions import ConflictError, NotFoundError`, `from models.item_model import Item` y `from repositories.item_repository import ItemRepository`.
2. **Preparación:** `load_dotenv()`; crea `engine` con `create_db_engine(os.getenv("DATABASE_URL"))` y `session_factory` con `create_session_factory(engine)`.
3. **Todavía no existe el `UnitOfWork`**, así que cada prueba abre su propia sesión: `session = session_factory()`, `repo = ItemRepository(session)`, y al terminar `session.commit()` (si la prueba debe guardar) y `session.close()`.
4. **Pruebas.** En las de error, envuelve la llamada en `try/except` de la excepción esperada: imprime `NotFoundError` o `ConflictError` en el `except`, y `NO LANZÓ (mal)` si no lanzó. Cada una imprime una etiqueta delante:

| # | Qué haces | Resultado esperado |
|---|---|---|
| 1 | Con una sesión: `item = repo.create(Item(name="check-item", price=Decimal("10.50")))`. Imprime `item.id` **antes** del `commit`; luego `session.commit()` y guarda `item_id = item.id` | Un número entero (ej. `1`), no `None`: el `flush` ya asignó el `id` |
| 2 | Con una sesión nueva: imprime si `item_id` está en `[i.id for i in repo.get_all()]` | `True` |
| 3 | Con una sesión nueva: imprime `repo.get_by_id(item_id).name` | `check-item` |
| 4 | `repo.get_by_id(999999)` | `NotFoundError` |
| 5 | Con una sesión nueva: `repo.update(item_id, {"name": "check-renamed", "id": 5})`, `session.commit()`. En otra sesión, imprime `name` e `id == item_id` del ítem | `check-renamed` y `True` (el `id` no está en `updatable`, se ignoró) |
| 6 | Dentro de una misma sesión, sin `commit` entre medias: `repo.create(Item(name=..., price=Decimal("1")))` y luego `session.rollback()`. En otra sesión, imprime si ese `name` está en `[i.name for i in repo.get_all()]` | `False` (lo que no se confirma, no se guarda) |
| 7 | Con una sesión nueva: `repo.delete(item_id)`, `session.commit()`. Luego `repo.get_by_id(item_id)` en otra sesión | `NotFoundError` |

Ejecuta `python check_repositories.py` desde la raíz con el `.venv` activo. No sigas hasta que las siete sean correctas. (La prueba del `ConflictError` llega en el Archivo 4, donde hay una columna `unique`.)

---

### Archivo 3: `repositories/actor_repository.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Librerías externas:

- `from sqlalchemy import select`: consulta por `username`.
- `from sqlalchemy.orm import Session`: para tipar.

Módulos propios:

- `from exceptions import NotFoundError`
- `from models.actor_model import Actor`
- `from repositories.base_repository import BaseRepository`

**2. La clase `ActorRepository(BaseRepository[Actor])`:**

| Elemento | Detalle |
|---|---|
| Atributo `updatable` | `frozenset({"username", "password"})`. **Nunca** `role`: así ningún `update` puede escalar privilegios |
| Constructor `__init__(self, session: Session) -> None` | Igual que el de `ItemRepository`, pero con la clase `Actor` |
| Método `get_by_username(self, username: str) -> Actor` | Ejecuta `select(Actor).where(Actor.username == username)` y toma `scalar_one_or_none()`. Si es `None`, lanza `NotFoundError()`; si no, lo devuelve |

Este repositorio **solo informa** que el actor no existe. Que "usuario inexistente" se trate igual que "contraseña incorrecta" lo decide el servicio de autenticación (sección 9), no esta capa.

**Pruébalo ahora.** Amplía `check_repositories.py` (importa `Actor` desde `models.actor_model` y `ActorRepository`). Con una sesión por prueba:

| # | Qué haces | Resultado esperado |
|---|---|---|
| 8 | `actor = repo.create(Actor(username="check-actor", password="x"))`, `commit`. Guarda `actor_id = actor.id`. Imprime `actor.role` | `user` (el `default` del modelo se aplica durante el `flush`, así que ya está asignado antes del `commit`) |
| 9 | Con una sesión nueva: imprime `repo.get_by_username("check-actor").id == actor_id` | `True` |
| 10 | `repo.get_by_username("no-existe")` | `NotFoundError` |
| 11 | Con una sesión nueva: `repo.create(Actor(username="check-actor", password="y"))` | `ConflictError` |
| 12 | Después de la 11, en la **misma** sesión: `repo.get_all()` (antes de hacer `rollback`) | Falla con `PendingRollbackError`: tras un error de `flush` la sesión queda inutilizable hasta `rollback()`. Por eso el `UnitOfWork` la descarta siempre |

La prueba 12 es solo para que veas el efecto; no la dejes en el script final. Después de ella haz `session.rollback()` y `session.close()`.

---

### Archivo 4: `repositories/refresh_token_repository.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Librerías externas:

- `from sqlalchemy import select, update`: consulta por `jti` y revocación masiva.
- `from sqlalchemy.orm import Session`

Módulos propios:

- `from exceptions import NotFoundError`
- `from models.refresh_token_model import RefreshToken`
- `from repositories.base_repository import BaseRepository`

**2. La clase `RefreshTokenRepository(BaseRepository[RefreshToken])`:**

| Elemento | Detalle |
|---|---|
| Atributo `updatable` | `frozenset({"revoked"})` |
| Constructor | Igual que los anteriores, con `RefreshToken` |
| `get_by_jti(self, jti: str) -> RefreshToken` | Igual que `get_by_username`, pero filtrando por `RefreshToken.jti`. Lanza `NotFoundError()` si no existe |
| `revoke_all_for_actor(self, actor_id: int) -> None` | Revoca de una sola vez todos los tokens de un actor (se usa cuando se detecta que un refresh token se reutilizó) |

**Cuerpo de `revoke_all_for_actor`:** una consulta de actualización masiva, que se ejecuta con `self._session.execute(...)`:

| Llamada | Argumentos | Devuelve |
|---|---|---|
| `update(RefreshToken)` | Un argumento posicional: la clase del modelo | La sentencia de actualización |
| `.where(RefreshToken.actor_id == actor_id)` | La condición | La sentencia con el filtro |
| `.values(revoked=True)` | Columna por nombre | La sentencia con el valor a asignar |
| `self._session.execute(sentencia)` | La sentencia | Un `CursorResult`; su `.rowcount` es el número de filas cambiadas |

No devuelve nada (`None`) y, como todo en esta capa, **no hace `commit`**.

**Pruébalo ahora.** Amplía el script (importa `RefreshToken`, `RefreshTokenRepository`, `datetime`, `timedelta` y `timezone`). Usa el `actor_id` de la prueba 8:

| # | Qué haces | Resultado esperado |
|---|---|---|
| 13 | `token = repo.create(RefreshToken(jti="check-jti", actor_id=actor_id, expires_at=datetime.now(timezone.utc) + timedelta(days=1)))`, `commit`. Guarda `token_id = token.id` | Sin error |
| 14 | Con una sesión nueva: imprime `repo.get_by_jti("check-jti").revoked` | `False` |
| 15 | `repo.get_by_jti("no-existe")` | `NotFoundError` |
| 16 | Con una sesión nueva: `repo.revoke_all_for_actor(actor_id)`, `commit`. En otra sesión, imprime `repo.get_by_jti("check-jti").revoked` | `True` |

---

### Archivo 5: `repositories/document_repository.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Librerías externas:

- `from sqlalchemy import select`
- `from sqlalchemy.orm import Session, selectinload`: `selectinload` carga las líneas del documento.

Módulos propios:

- `from models.document_model import Document`
- `from repositories.base_repository import BaseRepository`

**2. La clase `DocumentRepository(BaseRepository[Document])`:**

| Elemento | Detalle |
|---|---|
| Atributo `load_options` | `(selectinload(Document.document_lines),)`. **Lleva coma final**: es una tupla de un elemento. Sin esto, convertir el documento a DTO después de cerrar la sesión falla con `DetachedInstanceError` al leer las líneas |
| Atributo `updatable` | `frozenset({"number", "created_date", "description"})`: solo columnas simples (nunca `total_amount` ni las líneas: los documentos son inmutables) |
| Constructor | Igual que los anteriores, con `Document` |
| `get_by_actor_id(self, actor_id: int) -> list[Document]` | `select(Document)` con `.where(Document.actor_id == actor_id)` y `.options(*self.load_options)`; devuelve `.scalars().all()` convertido a `list`. Una lista vacía es válido: **no** lanza `NotFoundError` |

`selectinload(Document.document_lines)` recibe el atributo de relación definido en el modelo (sección 4); el nombre debe coincidir exactamente.

**Pruébalo ahora.** Amplía el script (importa `Document` y `DocumentRepository`):

| # | Qué haces | Resultado esperado |
|---|---|---|
| 17 | Imprime `DocumentRepository(session).get_by_actor_id(actor_id)` con el actor de la prueba 8 | `[]` (sin error) |
| 18 | Imprime `DocumentRepository.load_options` | Una tupla de un elemento, algo como `(<sqlalchemy.orm.strategy_options.Load object at 0x...>,)` |

Las pruebas con líneas reales se hacen en la sección 9, cuando exista el servicio que las crea.

---

### Archivo 6: `repositories/unit_of_work.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Librerías externas:

- `from sqlalchemy.orm import Session, sessionmaker`: solo para tipar la fábrica.

Módulos propios:

- `from repositories.actor_repository import ActorRepository`
- `from repositories.document_repository import DocumentRepository`
- `from repositories.item_repository import ItemRepository`
- `from repositories.refresh_token_repository import RefreshTokenRepository`

**2. La clase `UnitOfWork`.** Es un *context manager* (se usa con `with`): Python llama a `__enter__` al entrar al bloque y a `__exit__` al salir, aunque haya una excepción.

| Método | Parámetros | Devuelve | Qué hace, en orden |
|---|---|---|---|
| `__init__` | `self`, `session_factory: sessionmaker[Session]` | `None` | Guarda la fábrica en `self._session_factory` y pone `self._session = None`. **No abre sesión todavía** |
| `__enter__` | `self` | `UnitOfWork` | (1) `self._session = self._session_factory()`. (2) Crea un repositorio por entidad, **pasándole esa misma sesión**, y los expone como atributos `self.items`, `self.actors`, `self.documents`, `self.refresh_tokens`. (3) Devuelve `self` |
| `__exit__` | `self`, `exc_type`, `exc`, `tb` | `None` | (1) Si `exc_type` **no** es `None`, `self._session.rollback()`. (2) **Siempre** `self._session.close()`: ponlo en un `finally` para que se cierre aunque el `rollback` falle |
| `commit` | `self` | `None` | `self._session.commit()` |
| `rollback` | `self` | `None` | `self._session.rollback()` |

Detalles que importan:

- Los cuatro parámetros de `__exit__` son los que Python pasa siempre: tipo, valor y traza de la excepción (los tres son `None` si no hubo error). Aunque `exc` y `tb` no se usen, deben estar.
- `__exit__` **no devuelve nada** (`None`), así la excepción original sigue su camino hacia el servicio y las rutas.
- Los servicios no reciben un `UnitOfWork` ni una sesión: reciben una **`uow_factory`**, una función sin parámetros que devuelve un `UnitOfWork` nuevo. Cada `with uow_factory() as uow:` es una transacción nueva.

**Pruébalo ahora.** Cambia `check_repositories.py` para usar el `UnitOfWork` en lugar de abrir sesiones a mano. Importa `UnitOfWork` desde `repositories.unit_of_work` y `partial` desde `functools`; crea `uow_factory = partial(UnitOfWork, session_factory)`.

| # | Qué haces | Resultado esperado |
|---|---|---|
| 19 | `with uow_factory() as uow:` crea un `Item` con `uow.items.create(...)`, `uow.commit()`, imprime el `id` | Un entero |
| 20 | En otro `with`, imprime `len(uow.items.get_all()) >= 1` | `True` |
| 21 | **Fuera** de cualquier `with`, `try: with uow_factory() as uow: uow.actors.create(Actor(username="check-actor", password="z"))` y `except ConflictError:` imprime `ConflictError`. El `try/except` va **por fuera** del `with`: la excepción debe atravesar `__exit__` | `ConflictError` |
| 22 | Inmediatamente después, abre un `with` nuevo e imprime `len(uow.actors.get_all()) >= 1` | `True` (la sesión rota de la prueba 21 se descartó; la nueva funciona) |
| 23 | Con el actor y su token de la prueba 13 todavía existentes: `try: with uow_factory() as uow: uow.actors.delete(actor_id)` y `except ConflictError:` imprime `ConflictError` | `ConflictError` (el token referencia al actor y la FK lo impide) |
| 24 | Limpieza, en un solo `with`: `uow.refresh_tokens.delete(token_id)`, `uow.actors.delete(actor_id)`, `uow.items.delete(<id del ítem de la prueba 19>)` y `uow.commit()`. **Ese orden**: primero el token, luego el actor | Sin error |

---

### Archivo 7: `app.py` (ya existe; se amplía)

Solo se prepara el `engine`, la fábrica de sesiones y la `uow_factory`; todavía nada los usa. Todo va a **nivel de módulo**, no dentro de `if __name__ == "__main__":`.

**1. Agrega estos imports** (los que ya estén, no los repitas):

- `from functools import partial`: para armar la `uow_factory`.
- `from infrastructure.db import create_db_engine, create_session_factory`: funciones de la sección 3.
- `from repositories.unit_of_work import UnitOfWork`

**2. Debajo de las variables de la sección 7** (`hasher`, firmantes, verificadores) y antes de `app = Flask(__name__)`, crea estas variables, en este orden:

| Variable | Se crea con | Notas |
|---|---|---|
| `engine` | `create_db_engine(os.getenv("DATABASE_URL"))` | Se crea **una sola vez**. Si `DATABASE_URL` no existe, `os.getenv` devuelve `None` y SQLAlchemy falla con `ArgumentError` (ver errores frecuentes de la sección 3) |
| `session_factory` | `create_session_factory(engine)` | Es la fábrica, no una sesión |
| `uow_factory` | `partial(UnitOfWork, session_factory)` | `partial` crea una función que, al llamarla sin argumentos, ejecuta `UnitOfWork(session_factory)`. Los servicios recibirán esto |

**Pruébalo ahora:**

1. Ejecuta con `F5` (o `python app.py`): debe arrancar sin errores y `/health` debe seguir respondiendo `{"status":"ok"}`.
2. En una consola de Python (o en `check_repositories.py`), `from app import uow_factory` y `with uow_factory() as uow: print(type(uow).__name__)` debe imprimir `UnitOfWork`.
3. Cambia temporalmente `DATABASE_URL` por una clave incorrecta y ejecuta la prueba 19: debe fallar con `OperationalError`. Restáurala.

Cuando termines la sección, borra `check_repositories.py` o agrégalo al `.gitignore`.

---

### Errores frecuentes de toda la sección

| Mensaje / síntoma | Archivo | Causa probable |
|---|---|---|
| `ModuleNotFoundError: No module named 'repositories'` | Cualquiera | Se ejecutó desde otra carpeta, o falta `repositories/__init__.py` |
| `ProgrammingError: relation "item" does not exist` | Cualquiera | No se aplicó `alembic upgrade head` (sección 4.1) |
| `TypeError: ... takes 1 positional argument but 2 were given` | Cualquiera | Falta `self` en la definición de un método |
| `TypeError: ... missing 1 required positional argument: 'model'` | Archivos 2 a 6 | El constructor del hijo no llama al del padre con la sesión **y** la clase del modelo |
| `AttributeError: 'ItemRepository' object has no attribute 'model'` | Archivo 1 | Se usó `self.model` en lugar de `self._model` (el atributo se guarda con `_`) |
| `AttributeError: 'UnitOfWork' object has no attribute 'actors'` | Archivo 6 | Se usó `uow` fuera del `with`, o no se crearon los repositorios dentro de `__enter__` |
| `AttributeError: 'NoneType' object has no attribute 'commit'` | Archivo 6 | Se llamó a `commit()` fuera del `with` (la sesión es `None` hasta `__enter__`) |
| `NotFoundError` en una prueba que debería encontrar la fila | Cualquiera | Falta `commit()` antes de abrir otra sesión: lo que no se confirma no lo ve nadie más |
| El dato no queda guardado | Servicios | Falta `uow.commit()` en el servicio (los repositorios nunca lo hacen) |
| `IntegrityError` llega hasta la ruta | Archivo 1 | No se capturó en `create`, `update` o `delete` para traducirla a `ConflictError` |
| `PendingRollbackError` (subclase de `InvalidRequestError`): "This Session's transaction has been rolled back" | Cualquiera | Se siguió usando la sesión después de un error de `flush`. El `UnitOfWork` debe hacer `rollback` al salir con excepción y abrir una sesión nueva en cada caso de uso |
| `DetachedInstanceError: Instance ... is not bound to a Session` | Archivo 5 | Se leyó una relación después de cerrar la sesión: falta `load_options` con `selectinload`, o se convirtió a DTO fuera del `with` |
| `TypeError: ... argument after * must be an iterable, not Load` | Archivo 5 | Falta la coma final en `load_options = (selectinload(...),)`: sin ella no es una tupla |
| `MultipleResultsFound` | Archivos 3 y 4 | Hay filas duplicadas en una columna que debería ser `unique` (revisa el modelo y las migraciones) |
| `ArgumentError: Could not parse SQLAlchemy URL` | Archivo 7 | `DATABASE_URL` vacía o con formato inválido (sección 3) |

---

## 9. Capa de servicios (`services/`)

**Objetivo:** la lógica de negocio. Cada servicio recibe sus dependencias **por constructor** (protocolos y `uow_factory`), recibe y devuelve **DTOs**, y no conoce Flask, HTTP ni PyJWT.

**Antes de empezar:** secciones 5, 6, 7 y 8 terminadas.

**Patrón que repiten todos los métodos:**
1. `with self._uow_factory() as uow:` (abre la transacción).
2. Operar con los repositorios (`uow.actors`, `uow.items`...).
3. `uow.commit()` si hubo cambios.
4. Convertir a DTO con `XDTO.model_validate(objeto)` **dentro** del `with` (después de cerrar la sesión el objeto ORM ya no se puede leer) y devolverlo.

**Referencias exactas**

| Símbolo | Se importa desde | Uso |
|---|---|---|
| `Callable` | `collections.abc` | Tipar `uow_factory: Callable[[], UnitOfWork]` |
| `UnitOfWork` | `repositories.unit_of_work` | Solo para tipar |
| `PasswordHasher`, `TokenSigner`, `TokenVerifier` | `services.protocols` | Dependencias inyectadas |
| `Decimal` | `decimal` | `Decimal(str(item.price))` |
| `datetime`, `timezone` | `datetime` | `datetime.fromtimestamp(exp, tz=timezone.utc)` |
| Modelos | `models.<archivo>` | `Actor`, `Document`, `DocumentLine`, `RefreshToken`, `Item` |
| DTOs | `dtos.<archivo>` | Entradas y salidas |
| Excepciones | `exceptions` | `InvalidCredentialsError`, `InvalidTokenError`, `NotFoundError` |
| `Role` | `roles` | Rol por defecto |

**Archivos (en `services/`), en este orden:** `item_service.py`, `actor_service.py`, `authentication_service.py`, `document_service.py`.

**Paso a paso:**

1. **`ItemService(uow_factory)`:**
   - Métodos: `get_all()` → `list[ItemDTO]`; `get_by_id(item_id)` → `ItemDTO`; `create(data: ItemCreateDTO)` → `ItemDTO`; `update(item_id, data: ItemUpdateDTO)` → `ItemDTO`; `delete(item_id)` → `None`.
   - En `create`: `Item(**data.model_dump())`. En `update`: `data.model_dump(exclude_unset=True)` y se lo pasa a `uow.items.update`.
2. **`ActorService(uow_factory, hasher)`:**
   - Mismos cinco métodos que el de ítems, con `ActorDTO`.
   - `create`: construye `Actor(username=..., password=hasher.hash(data.password), role=Role.USER.value)`. El rol lo fija **el servidor**, nunca el cliente.
   - `update`: si viene `password`, se hashea antes de guardar.
   - **Nunca emite tokens** (otra responsabilidad).
3. **`AuthenticationService(uow_factory, hasher, access_signer, refresh_signer, refresh_verifier)`:**
   - `login(data: ActorLoginDTO) -> TokenDTO`:
     1. `uow.actors.get_by_username(...)`, capturando `NotFoundError`.
     2. `hasher.verify(data.password, actor.password)`.
     3. Usuario inexistente y contraseña incorrecta lanzan **la misma** `InvalidCredentialsError` (mensaje genérico).
     4. Emite el par con `_issue_tokens`.
   - `_issue_tokens(uow, actor_id, role) -> TokenDTO` (método privado):
     1. `access = access_signer.encode({"sub": str(actor_id), "role": role})`.
     2. `refresh = refresh_signer.encode({"sub": str(actor_id)})`.
     3. `decoded = refresh_verifier.decode(refresh)` para obtener `jti` y `exp`.
     4. Guarda `RefreshToken(jti=decoded["jti"], actor_id=actor_id, expires_at=datetime.fromtimestamp(decoded["exp"], tz=timezone.utc))` con `uow.refresh_tokens.create(...)`.
     5. Devuelve `TokenDTO(access_token=..., refresh_token=..., token_type="Bearer")`.
   - `refresh(data: RefreshTokenDTO) -> TokenDTO` (rotación):
     1. `refresh_verifier.decode(data.refresh_token)` (si falla: `InvalidTokenError`).
     2. Busca el `jti` con `get_by_jti`; si no existe → `InvalidTokenError`.
     3. Si el token ya estaba **revocado** (reutilización = posible robo): `revoke_all_for_actor(actor_id)`, **`uow.commit()` antes de lanzar** (porque `UnitOfWork.__exit__` hace rollback ante cualquier excepción) y lanza `InvalidTokenError`.
     4. Si es válido: lo marca como revocado, busca al usuario (si no existe → `InvalidTokenError`) y emite un par nuevo con `_issue_tokens`; `commit`.
   - `logout(data: RefreshTokenDTO) -> None`: decodifica, revoca ese `jti`, `commit`; `jti` desconocido = no hace nada (idempotente).
4. **`DocumentService(uow_factory)`:**
   - `create(actor_id: int, data: DocumentCreateDTO) -> DocumentDTO`, **una sola transacción**:
     1. Por cada detalle: `uow.items.get_by_id(detalle.item_id)`.
     2. `price = Decimal(str(item.price))` (snapshot del precio al vender).
     3. `amount = price * detalle.quantity`.
     4. `total_amount` = suma de los `amount`.
     5. Crea `Document(number, created_date, description, total_amount, actor_id)` con sus `DocumentLine` y `uow.documents.create(...)`; `commit`.
   - `get_all()` y `get_all_by_actor_id(actor_id)` → `list[DocumentDTO]`.
   - `get_by_id(document_id, actor_id=None)`: si se da `actor_id` y el documento no es suya → `NotFoundError` (**404, no 403**, para no revelar que existe); `None` omite el chequeo (administrador). El servicio **no conoce roles**: la ruta decide qué `actor_id` pasar.
   - Las documentos son **inmutables** a propósito: sin update ni delete.
5. **Agregar a `app.py`:** instanciar `ItemService(uow_factory)`, `ActorService(uow_factory, hasher)`, `AuthenticationService(uow_factory, hasher, access_signer, refresh_signer, refresh_verifier)` e `DocumentService(uow_factory)`.
6. **Prueba** (script temporal `check_services.py`, con las tablas creadas):
   1. Crear un usuario con `ActorService.create` y comprobar que la contraseña guardada **no** es la original (revisar en `psql`).
   2. `AuthenticationService.login` con las credenciales correctas devuelve `TokenDTO`; con contraseña mala y con usuario inexistente lanza `InvalidCredentialsError`.
   3. Crear un ítem y un documento con dos detalles: `total_amount` debe ser la suma de los montos.
   4. `refresh` con el token recibido devuelve un par nuevo; repetir con el **mismo** refresh debe lanzar `InvalidTokenError`.

**Errores frecuentes**

| Mensaje / síntoma | Causa probable |
|---|---|
| `DetachedInstanceError` | Se convirtió a DTO después de salir del `with` |
| `ConflictError` al crear usuario | `username` repetido (comportamiento correcto) |
| `InvalidTokenError` en `login` | Se usó `refresh_verifier` donde va `access_verifier`, o `issuer`/`audience` distintos |
| Tras detectar reutilización el resto de tokens siguen válidos | Falta `commit()` antes de `raise` |
| `TypeError: Object of type Decimal is not JSON serializable` | Faltó pasar por el DTO antes de `jsonify` |
| `AttributeError: 'float' object has no attribute ...` / error de precisión | No se usó `Decimal(str(item.price))` |

---

## 10. Guard de autenticación/autorización (`routes/decorators.py`)

**Objetivo:** proteger rutas. Un *decorador* es una función que envuelve a otra para ejecutar algo antes (aquí: validar el token).

**Antes de empezar:** secciones 2, 6 y 7 terminadas.

**Referencias exactas**

| Símbolo | Se importa desde | Uso |
|---|---|---|
| `request` | `flask` | `request.headers.get("Authorization")` |
| `g` | `flask` | Objeto que vive solo durante un request; se guarda `g.current_user` |
| `wraps` | `functools` | `@wraps(vista)` dentro de cada decorador |
| `Callable` | `collections.abc` | Tipar decoradores |
| `TokenVerifier` | `services.protocols` | Tipo del verificador inyectado |
| `Role` | `roles` | Parámetros de `require_role(*roles)` |
| `InvalidTokenError`, `AuthorizationError` | `exceptions` | Se lanzan; el manejador de errores (sección 11) los convierte en 401 / 403 |

**Paso a paso:** crear `routes/decorators.py` con una clase `AuthenticationGuard`:

1. **Constructor:** recibe `verifier` (solo el de **access tokens**).
2. **`require_authentication(self, view)`** (decorador):
   1. Define una función interna `wrapper(*args, **kwargs)` decorada con `@wraps(view)`.
   2. Lee `request.headers.get("Authorization")`. Si es `None` → `InvalidTokenError`.
   3. Separa con `split()`; debe haber exactamente dos partes y la primera debe ser `Bearer`; si no → `InvalidTokenError`.
   4. `payload = self._verifier.decode(token)`; guarda `g.current_user = payload`.
   5. `return view(*args, **kwargs)`.
   6. `require_authentication` devuelve `wrapper`.
3. **`require_role(self, *roles)`** (fábrica de decorador: una función que **devuelve** un decorador):
   1. Devuelve una función `decorator(view)` que a su vez devuelve un `wrapper` con `@wraps(view)`.
   2. El `wrapper` autentica (igual que el paso anterior) y luego compara `g.current_user["role"]` con los roles permitidos; si no está → `AuthorizationError`.
   3. No apilar `require_role` y `require_authentication` en la misma ruta (`require_role` ya autentica).
4. **Reglas:** `@wraps` es obligatorio (sin él Flask ve todas las vistas con el nombre `wrapper` y lanza `AssertionError: View function mapping is overwriting an existing endpoint function`). `@app.route` siempre es el decorador **más externo**.
5. `g.current_user` es el payload del token, no un `Actor` de la base: no se consulta la base en cada request. Consecuencia: un cambio de rol surte efecto cuando expira el access token.
6. **Cómo se usa** (se prueba en la sección 11): `@app.route(...)` arriba, luego `@guard.require_authentication` o `@guard.require_role(Role.ADMIN)`, y luego la función.

**Errores frecuentes**

| Mensaje / síntoma | Causa probable |
|---|---|
| `AssertionError: View function mapping is overwriting an existing endpoint function` | Falta `@wraps(view)` |
| La ruta responde sin pedir token | `@app.route` quedó **dentro** del guard (orden invertido) |
| `KeyError: 'role'` | El access token no lleva `role` (revisar el payload en `login`) |
| Un refresh token entra como access token | Se pasó `refresh_verifier` al guard |

---

## 11. Capa de rutas (`routes/`)

**Objetivo:** traducir HTTP a llamadas al servicio. **Cada handler hace solo cuatro cosas:** leer el JSON, validarlo con el DTO de entrada, llamar al servicio y devolver la respuesta. Cero lógica de negocio.

**Antes de empezar:** secciones 5 a 10 terminadas, y `app.py` con todos los servicios y el guard instanciados.

**Referencias exactas**

| Símbolo | Se importa desde | Uso |
|---|---|---|
| `Flask` | `flask` | Tipar el parámetro `app` |
| `request` | `flask` | `request.get_json()` (devuelve un `dict`) |
| `jsonify` | `flask` | Construye la respuesta JSON |
| `g` | `flask` | `g.current_user["role"]`, `g.current_user["sub"]` |
| `app.route(path, methods=[...])` | método de `Flask` | Registra la ruta (decorador) |
| `app.register_error_handler(Excepcion, funcion)` | método de `Flask` | Registra manejadores de error |
| `ValidationError` | `pydantic` | Error de validación de DTOs |
| `HTTPException` | `werkzeug.exceptions` | Para no "comerse" los 404/405 propios de Flask |
| `AppError` | `exceptions` | Base de las excepciones de dominio |
| `logging` | estándar | `logging.getLogger(__name__).exception(...)` |
| `Role` | `roles` | Roles permitidos por ruta |

**Convenciones:**
- Una función `register_<entidad>_routes(app, service, guard)` por archivo; recibe todo por parámetro y registra las rutas sobre `app` (no crea ni importa servicios).
- Prefijo versionado: `/api/v1/<recurso>`.
- Los parámetros de URL se tipan en la ruta: `"/api/v1/items/<int:item_id>"`; el valor llega como argumento de la función.
- Una vista devuelve una tupla `(cuerpo, status)`. Códigos: 200 lectura/actualización, 201 creación, 204 sin contenido (`return "", 204`), 400/422 validación, 401, 403, 404, 409.

**Archivos (en `routes/`), en este orden:** `error_handlers.py`, `actor_routes.py`, `authentication_routes.py`, `item_routes.py`, `document_routes.py`.

**Paso a paso:**

1. **`error_handlers.py`:** función `register_error_handlers(app)` que registra tres manejadores:
   - `AppError` → `jsonify({"error": exc.message}), exc.status_code`.
   - `pydantic.ValidationError` → 400 con `{"error": "Datos inválidos", "details": exc.errors(include_input=False, include_context=False, include_url=False)}`. **Los tres argumentos por nombre son obligatorios**: sin `include_input=False` la respuesta devuelve lo que escribió el cliente (incluida la contraseña), y sin `include_context=False` un validador propio deja un objeto `ValueError` en la lista y `jsonify` falla con `TypeError: Object of type ValueError is not JSON serializable` (el cliente recibiría un 500 en vez de un 400). Resultado: una lista de diccionarios con `type`, `loc` y `msg`.
   - `Exception` genérico → registra con `logging` (`logger.exception(...)`) y devuelve 500 con mensaje genérico. **Antes**, si la excepción es `HTTPException`, devolverla tal cual para conservar los 404/405 de Flask.
2. **`actor_routes.py`:** `register_actor_routes(app, service, guard)`:

| Método y ruta | Protección | Entrada | Llama a | Responde |
|---|---|---|---|---|
| `POST /api/v1/actors` | **Ninguna** (público; es seguro porque el rol lo fija el servidor) | `ActorCreateDTO` | `service.create` | 201 + `ActorDTO` |
| `GET /api/v1/actors` | `require_role(Role.ADMIN)` | — | `service.get_all` | 200 + lista |
| `GET /api/v1/actors/<int:actor_id>` | `require_role(Role.ADMIN)` | — | `service.get_by_id` | 200 |
| `PUT /api/v1/actors/<int:actor_id>` | `require_authentication` | `ActorUpdateDTO` | `service.update` | 200 |
| `DELETE /api/v1/actors/<int:actor_id>` | `require_role(Role.ADMIN)` | — | `service.delete` | 204 |

3. **Conectar y probar los usuarios** (primera prueba real de la API). En `app.py`: crear la app, llamar `register_error_handlers(app)` y `register_actor_routes(app, actor_service, guard)`. Ejecutar con `F5` y probar (Postman o `curl`):
   - `POST /api/v1/actors` con body `{"username": "ana", "password": "secreto123"}` → **201**.
   - El mismo body otra vez → **409**.
   - Body con `"role": "admin"` → **400** (campo prohibido).
4. **`authentication_routes.py`:** `register_authentication_routes(app, service)` (sin guard: son públicas):

| Método y ruta | Entrada | Llama a | Responde |
|---|---|---|---|
| `POST /api/v1/login` | `ActorLoginDTO` | `service.login` | 200 + `TokenDTO` |
| `POST /api/v1/refresh` | `RefreshTokenDTO` | `service.refresh` | 200 + `TokenDTO` |
| `POST /api/v1/logout` | `RefreshTokenDTO` | `service.logout` | 204 |

   **Probar:** `login` con `ana` → 200 con `access_token` y `refresh_token`; con contraseña mala → 401; `GET /api/v1/actors` con el token de `ana` (rol `user`) → **403**; sin token → **401**.
5. **`item_routes.py`:** `register_item_routes(app, service, guard)`:

| Método y ruta | Protección | Entrada | Responde |
|---|---|---|---|
| `GET /api/v1/items` | `require_authentication` | — | 200 + lista |
| `GET /api/v1/items/<int:item_id>` | `require_authentication` | — | 200 |
| `POST /api/v1/items` | `require_role(Role.ADMIN)` | `ItemCreateDTO` | 201 |
| `PUT /api/v1/items/<int:item_id>` | `require_role(Role.ADMIN)` | `ItemUpdateDTO` | 200 |
| `DELETE /api/v1/items/<int:item_id>` | `require_role(Role.ADMIN)` | — | 204 |

   Para probar las rutas de administrador necesitas un admin: haz primero la sección 13.
6. **`document_routes.py`:** `register_document_routes(app, service, guard)`:

| Método y ruta | Protección | Lógica de la ruta | Responde |
|---|---|---|---|
| `GET /api/v1/documents` | `require_authentication` | Si `g.current_user["role"] == Role.ADMIN` → `service.get_all()`; si no → `service.get_all_by_actor_id(int(g.current_user["sub"]))` | 200 |
| `GET /api/v1/documents/<int:document_id>` | `require_authentication` | Admin: `service.get_by_id(id)` (sin `actor_id`); usuario: `service.get_by_id(id, actor_id=int(sub))` | 200 / 404 |
| `POST /api/v1/documents` | `require_authentication` | `service.create(int(g.current_user["sub"]), DocumentCreateDTO...)`: el `actor_id` sale **del token**, nunca del body | 201 |

   No hay `PUT` ni `DELETE`: los documentos son inmutables.
7. **Conectar todo en `app.py`** y probar cada ruta según la sección 14.

**Errores frecuentes**

| Mensaje / síntoma | Causa probable |
|---|---|
| `404` en una ruta que sí registraste | Falta llamar `register_*_routes(app, ...)` en `app.py`, o la URL no coincide (barra final, prefijo) |
| `415 Unsupported Media Type` | La petición no lleva `Content-Type: application/json` |
| `405 Method Not Allowed` | La ruta no incluye ese método en `methods=[...]` |
| `500` con `AttributeError: 'NoneType'...` en `model_validate` | `request.get_json()` devolvió `None` (body vacío o sin `Content-Type`) |
| Los errores de dominio salen como 500 | No se llamó `register_error_handlers(app)` **antes** de las rutas, o el manejador de `Exception` está capturando antes que el de `AppError` |
| `TypeError: Object of type X is not JSON serializable` | Se pasó un DTO o un modelo a `jsonify`; hay que usar `dto.model_dump()` (o `[d.model_dump() for d in lista]`) |
| `AssertionError: ... endpoint function` | Falta `@wraps` en el guard |

---

## 12. Composition root (`app.py`): versión final

**Qué es:** el **único** archivo que conoce las clases concretas. Crea las piezas y se las pasa a las capas inferiores (inyección de dependencias).

Ya lo fuiste construyendo en las secciones 1, 3, 7, 8, 9 y 11. Este es el **orden final** de arriba hacia abajo (si tu `app.py` lo respeta, funciona):

1. Imports.
2. `load_dotenv()`.
3. `BASE_DIR` y los helpers `get_int_env` y `read_key`.
4. Leer variables de entorno (`DATABASE_URL`, rutas de llaves, tiempos de expiración) con los helpers.
5. `engine = create_db_engine(url)` → `session_factory = create_session_factory(engine)` → `uow_factory = partial(UnitOfWork, session_factory)`.
6. `hasher`.
7. Dos pares signer/verifier sobre el mismo par de llaves (access corto, refresh largo).
8. Servicios (`ItemService`, `ActorService`, `AuthenticationService`, `DocumentService`).
9. `guard = AuthenticationGuard(access_verifier)`.
10. `app = Flask(__name__)`.
11. `register_error_handlers(app)`.
12. Las rutas: `register_*_routes(...)`.
13. La ruta `/health`.
14. `if __name__ == "__main__": app.run(debug=True, use_reloader=False)`.

**Reglas:** el guard recibe **solo** el verificador de access; el servicio de autenticación recibe el firmador de access, y el firmador y verificador de refresh. Así un refresh token no sirve como access token y viceversa. `app.py` no contiene lógica de negocio.

---

## 13. Bootstrap del primer admin

**Problema:** los usuarios nuevos siempre reciben el rol `user` (el cliente no puede elegirlo). Pero alguien debe ser el primer administrador.

**Paso a paso (la forma más simple):**
1. Crear el usuario normalmente con `POST /api/v1/actors` (por ejemplo `admin`).
2. Abrir `psql` conectado a tu base y promoverlo: `UPDATE actor SET role = 'admin' WHERE username = 'admin';`.
3. Comprobar: `SELECT username, role FROM actor;`.
4. **Volver a hacer `login`**: el access token anterior conserva el rol viejo hasta que expire.

**Alternativa:** un script aparte (`create_admin.py`) que use `ActorService` y luego fije el rol, ejecutado a mano una sola vez. Nunca exponer una ruta pública que cree admins.

---

## 14. Verificación y orden de pruebas manuales

Usa Postman o Insomnia (más cómodo con JSON). Cada fila: **qué enviar** y **qué debe responder**. Para las rutas protegidas envía el header `Authorization: Bearer <access_token>`.

| # | Petición | Respuesta esperada |
|---|---|---|
| 1 | `GET /health` | 200 `{"status":"ok"}` |
| 2 | `POST /api/v1/actors` `{"username":"ana","password":"secreto123"}` | 201 (`ActorDTO` sin `password`) |
| 3 | Repetir la 2 | 409 |
| 4 | `POST /api/v1/actors` con `"role":"admin"` | 400 |
| 5 | `POST /api/v1/login` correcto | 200 con `access_token` y `refresh_token` |
| 6 | `POST /api/v1/login` con contraseña mala **y** con usuario inexistente | 401 con el **mismo** mensaje |
| 7 | `GET /api/v1/items` sin header | 401 |
| 8 | `GET /api/v1/items` con el access token | 200 |
| 9 | `GET /api/v1/items` usando el **refresh** token como access | 401 |
| 10 | `POST /api/v1/items` con un usuario normal | 403 |
| 11 | Promover un admin (sección 13), login, `POST /api/v1/items` | 201 |
| 12 | `POST /api/v1/refresh` con el refresh token | 200 (par nuevo) |
| 13 | `POST /api/v1/refresh` con el **mismo** refresh otra vez | 401 (y se revocan todos los del usuario) |
| 14 | `POST /api/v1/logout` con un refresh válido; repetirlo | 204 las dos veces |
| 15 | `POST /api/v1/documents` con 2 detalles | 201; `total_amount` = suma de montos; `price` igual al del ítem |
| 16 | `POST /api/v1/documents` con `actor_id`, `total_amount` o `price` en el body | 400 |
| 17 | Un usuario pide `GET /api/v1/documents/<id>` de otro usuario | 404 |
| 18 | `GET /api/v1/documents` como admin / como usuario | todas / solo las suyas |

Cuando todo funcione, automatiza con `pytest` (fixtures para app, base de datos de prueba y tokens; el cliente de pruebas se obtiene con `app.test_client()`) y agrega linting (ruff) y tipado (mypy o pyright).

---
## 15. Checklist final de buenas prácticas

- [ ] Ningún servicio importa Flask, Werkzeug ni PyJWT.
- [ ] Ninguna capa importa de una capa superior.
- [ ] Ningún modelo ORM sale del servicio (solo DTOs).
- [ ] Dinero con `Decimal`/`Numeric`, nunca `float`.
- [ ] Fechas con zona horaria (UTC).
- [ ] Contraseñas hasheadas; el hash nunca sale en ningún DTO de lectura.
- [ ] Secretos y llaves fuera del repositorio.
- [ ] Algoritmo JWT fijado en `decode`; claims obligatorios exigidos.
- [ ] Errores de autenticación genéricos; 404 en lugar de 403 para recursos ajenos.
- [ ] Cada transacción corresponde a un caso de uso (un `UnitOfWork`).
- [ ] Roles y tipos de token como `StrEnum`, sin strings sueltos.
- [ ] Nueva entidad = archivos nuevos por capa + una línea en `models/__init__.py`, `UnitOfWork` y `app.py`.

---

## Orden resumido de construcción (para consulta rápida)

1. Entorno, `.gitignore`, `.env`, llaves, `app.py` mínimo y `launch.json` (ejecutar con `F5` desde el inicio; `app.py` crece en cada etapa).
2. `roles`, `token_type`, `exceptions`.
3. `db.py` parte 1 (Base, engine, session factory) → probar conexión.
4. Modelos (+ `__init__`).
4.1. Migraciones con Alembic → `alembic revision --autogenerate` → `alembic upgrade head` → comprobar las tablas con `\dt`.
5. DTOs.
6. Protocolos.
7. Adaptadores (hasher, JWT signer/verifier).
8. Repositorios + `UnitOfWork`.
9. Servicios (CRUD → usuarios → autenticación → documentoción).
10. Guard + manejadores de error.
11. Rutas.
12. `app.py` (composición).
13. Bootstrap del admin.
14. Pruebas manuales → tests automáticos.
