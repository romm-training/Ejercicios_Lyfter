# Guía paso a paso: API Flask en capas con autenticación y autorización JWT

Guía para construir desde cero un proyecto de este tipo: Flask + SQLAlchemy + Pydantic + JWT (RS256), con CRUD por capas, roles, refresh tokens con rotación y una feature de documentos con líneas de detalle. No contiene código de la solución: solo el orden correcto, las decisiones y las piezas técnicas necesarias.

**Cómo leer las "Referencias exactas":** cada sección incluye una tabla `Símbolo → módulo desde el que se importa`. Es lo que necesitas para escribir los `import` correctos sin buscar en la documentación. Cuando un símbolo es un método de un objeto (ej. `session.add`), la tabla indica de qué objeto sale. Requiere **Python 3.11 o superior** (por `enum.StrEnum`).

---

## Tabla de contenido

- [Nombres de ejemplo de esta guía (reemplázalos por los de tu dominio)](#nombres-de-ejemplo-de-esta-guía-reemplázalos-por-los-de-tu-dominio)
- [0. Principios que guían toda la guía](#0-principios-que-guían-toda-la-guía)
- [1. Preparación del entorno](#1-preparación-del-entorno)
- [2. Piezas base (sin dependencias entre sí)](#2-piezas-base-sin-dependencias-entre-sí)
- [3. Capa de infraestructura de base de datos (`infrastructure/db.py`)](#3-capa-de-infraestructura-de-base-de-datos-infrastructuredbpy)
- [4. Capa de modelos (`models/`)](#4-capa-de-modelos-models)
- [4.1 Migraciones con Alembic (el esquema de la base de datos con control de versiones)](#41-migraciones-con-alembic-el-esquema-de-la-base-de-datos-con-control-de-versiones)
- [5. Capa de DTOs (`dtos/`)](#5-capa-de-dtos-dtos)
- [6. Protocolos / puertos (`services/protocols.py`)](#6-protocolos--puertos-servicesprotocolspy)
- [7. Adaptadores concretos (`infrastructure/`)](#7-adaptadores-concretos-infrastructure)
- [8. Capa de repositorios (`repositories/`)](#8-capa-de-repositorios-repositories)
- [9. Capa de servicios (`services/`)](#9-capa-de-servicios-services)
- [10. Guard de autenticación/autorización (`routes/decorators.py`)](#10-guard-de-autenticaciónautorización-routesdecoratorspy)
- [11. Capa de rutas (`routes/`)](#11-capa-de-rutas-routes)
- [12. Composition root (`app.py`): versión final](#12-composition-root-apppy-versión-final)
- [13. Bootstrap del primer admin](#13-bootstrap-del-primer-admin)
- [14. Verificación y orden de pruebas manuales](#14-verificación-y-orden-de-pruebas-manuales)
- [15. Checklist final de buenas prácticas](#15-checklist-final-de-buenas-prácticas)
- [Orden resumido de construcción (para consulta rápida)](#orden-resumido-de-construcción-para-consulta-rápida)

---

## Nombres de ejemplo de esta guía (reemplázalos por los de tu dominio)

La guía enseña una **estructura** que sirve para cualquier proyecto. Para poder dar pasos concretos usa cuatro entidades de ejemplo. Cada una representa un **papel**; en tu proyecto les pones el nombre que corresponda.

| Nombre en la guía | Papel que cumple | Ejemplo en otro dominio |
|---|---|---|
| `User` | La entidad que **inicia sesión** (tiene `username`, contraseña hasheada y `role`) | `Employee`, `Customer`, `Member` |
| `Item` | Entidad **independiente** con CRUD simple (no depende de otra) | `Book`, `Course`, `Room` |
| `Document` | Entidad **cabecera** que pertenece a un `User` (relación 1-N) y contiene líneas | `Order`, `Reservation`, `Invoice` |
| `DocumentLine` | **Línea de detalle**: pertenece a un `Document` y apunta a un `Item` | `OrderLine`, `Enrollment` |

**Cómo adaptar la guía a tu proyecto:**
1. Decide qué entidad de tu dominio cumple cada papel (si no necesitas cabecera/línea, omite esas dos y quédate con las otras).
2. Mantén la misma convención en todos los nombres derivados: `User` → `user_model.py`, `UserDTO`, `UserService`, `UserRepository`, `user_routes.py`, tabla `user`, columna `user_id`.
3. Cada vez que la guía diga `Item`, `Document` o `User`, escribe el nombre de **tu** entidad. Los nombres de las piezas técnicas (`UnitOfWork`, `JwtSigner`, `AuthenticationGuard`, `Base`...) no se cambian.
4. Para agregar una entidad nueva repite, en orden: modelo (sección 4), migración (4.1), DTOs (5), repositorio (8), servicio (9), rutas (11) y su línea en `app.py`.

---

## 0. Principios que guían toda la guía

- **S (Single Responsibility):** un archivo/clase = una razón para cambiar. Una entidad por archivo, nombrado `<entidad>_<capa>.py`.
- **O (Open/Closed):** agregar una entidad nueva = agregar archivos nuevos, no modificar los existentes (salvo la composición en `app.py` y el `UnitOfWork`).
- **L (Liskov):** cualquier implementación de un protocolo debe poder sustituir a otra sin que el servicio se entere (ej. cambiar Werkzeug por argon2).
- **I (Interface Segregation):** protocolos pequeños y específicos (firmar ≠ verificar; el verificador nunca ve la llave privada).
- **D (Dependency Inversion):** los servicios dependen de protocolos, nunca de Werkzeug, PyJWT ni Flask. Solo `app.py` conoce las clases concretas.
- Regla de dependencias (siempre hacia adentro): `routes → services → repositories → models`. Una capa nunca importa de una capa superior.
- Nunca confiar en el cliente: lo que el servidor puede calcular o decidir (rol, `user_id`, totales, precios) jamás se acepta en el body.

### Mapa del proyecto: dónde estás en cada sección

Consulta este mapa cuando no sepas "dónde encaja" lo que estás escribiendo. Cada recuadro es una carpeta o archivo; el número es la sección de la guía donde se construye. Las flechas `▼` indican **quién llama a quién** en una petición real.

```
 Cliente (Postman / navegador)
        │  petición HTTP (JSON)
        ▼
┌──────────────────────────────────────────────────────────────┐
│ routes/                                  secciones 10 y 11   │
│   Recibe la petición, valida el body con DTOs (sección 5),   │
│   exige login/rol con el guard (10) y llama al servicio.     │
└──────────────────────────────────────────────────────────────┘
        │ llama
        ▼
┌──────────────────────────────────────────────────────────────┐
│ services/                                     sección 9      │
│   Lógica de negocio. AQUÍ se escribe el                      │
│   `with uow_factory() as uow:` que abre la transacción.      │
└──────────────────────────────────────────────────────────────┘
        │ usa                                   │ usa (solo protocolos)
        ▼                                       ▼
┌─────────────────────────────┐   ┌────────────────────────────────┐
│ repositories/    sección 8  │   │ services/protocols.py  sec. 6  │
│  UnitOfWork + un            │   │  PasswordHasher, TokenSigner,  │
│  repositorio por entidad    │   │  TokenVerifier (los "contratos")│
└─────────────────────────────┘   └────────────────────────────────┘
        │ SQLAlchemy                            │ los cumplen
        ▼                                       ▼
┌─────────────────────────────┐   ┌────────────────────────────────┐
│ models/          sección 4  │   │ infrastructure/        sec. 7  │
│  una clase por tabla        │   │  WerkzeugPasswordHasher,       │
│  + infrastructure/db.py (3) │   │  JwtSigner, JwtVerifier        │
│  + Alembic (4.1)            │   └────────────────────────────────┘
└─────────────────────────────┘
        │
        ▼
   PostgreSQL

 Piezas base que usan todas las capas (sección 2): exceptions.py, roles.py, token_type.py
 Composition root: app.py (secciones 7, 8 y 12) crea los objetos concretos y se los entrega
                   a cada capa. Es el único archivo que conoce las clases concretas.
```

**Cómo usarlo:** al empezar una sección, ubica su recuadro. Lo que está **arriba** del recuadro es quien lo va a usar (todavía puede no existir; no pasa nada); lo que está **abajo** es de lo que depende (debe estar terminado). Por eso la guía se construye de abajo hacia arriba: base, base de datos, modelos, DTOs, protocolos, adaptadores, repositorios, servicios, guard, rutas y, al final, la composición en `app.py`.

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

**Si al arrancar aparece `ImportError: DLL load failed while importing _cache_key_cy` ("Una directiva de Control de aplicaciones bloqueó este archivo"):** Windows bloquea un archivo compilado (`.pyd`) que trae SQLAlchemy. No es un error de la guía ni de la instalación. Reinstala SQLAlchemy sin compilar (PowerShell, con el `.venv` activo):

1. `$env:DISABLE_SQLALCHEMY_CEXT = "1"`
2. `pip install --force-reinstall --no-binary sqlalchemy sqlalchemy`
3. Comprueba: `python -c "import sqlalchemy.sql._cache_key_cy as m; print(m.__file__)"` debe imprimir una ruta que termine en `.py` (si termina en `.pyd`, sigue la versión compilada).

Hazlo **solo si ves ese error**: en la mayoría de equipos la instalación normal funciona y es más rápida.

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

   **¿Por qué `__init__.py` en cada carpeta?** Marca la carpeta como un *paquete* de Python, lo que permite importar sus módulos con rutas como `from services.user_service import UserService`. Además, el archivo se ejecuta la primera vez que se importa el paquete, por lo que sirve para inicializar cosas: en `models/__init__.py` se importan todos los modelos para que queden registrados en `Base.metadata` y Alembic los vea. Desde Python 3.3 las carpetas sin `__init__.py` funcionan como "paquetes namespace" implícitos, pero en proyectos como este se prefiere el archivo explícito: deja clara la estructura, evita comportamientos ambiguos con herramientas (pytest, linters, empaquetado) y da un lugar para esa inicialización. En la mayoría de carpetas puede quedar vacío.
8. **Crear un `app.py` mínimo y el `launch.json`, para poder ejecutar y depurar desde el primer día** (no esperes a tener todo el programa):

   **`app.py` mínimo — qué archivo y en qué orden:** crear el archivo `app.py` en la **raíz del proyecto** (junto a `.env`, `requirements.txt` y las carpetas). Dentro, de arriba hacia abajo, escribir exactamente en este orden (el orden importa):

   1. **Imports** (arriba del todo): `Flask` y `jsonify` desde `flask` (`from flask import Flask, jsonify`) y `load_dotenv` desde `dotenv` (`from dotenv import load_dotenv`).
   2. **Crear la aplicación:** una variable `app` con el valor `Flask(__name__)`. `__name__` le dice a Flask dónde está el proyecto; no lleva comillas.
   3. **Definir la ruta de prueba** (después de crear `app`, porque el decorador usa `app`): una función normal, por ejemplo `health`, sin parámetros, decorada con `@app.route("/health")` en la línea inmediatamente superior (por defecto responde a `GET`). La función devuelve `jsonify({"status": "ok"})`; `jsonify` convierte el diccionario en una respuesta JSON con el `Content-Type` correcto.
   4. **El bloque principal:** al final del archivo, `if __name__ == "__main__":` (termina en dos puntos). Dentro, con **4 espacios de sangría** y en este orden: primero `load_dotenv()` (las variables del `.env` solo existen después de llamarla) y al final `app.run(debug=True, use_reloader=False)` (el `use_reloader=False` es para poder depurar con `launch.json`).

   **Cómo se organiza `app.py` en toda la guía (léelo una vez):** el archivo tiene dos zonas.

   | Zona | Qué va ahí | Sangría |
   |---|---|---|
   | **Arriba, fuera del `if`** | Solo **definiciones**: imports, constantes, funciones auxiliares, `app = Flask(__name__)`, `register_error_handlers(app)` y `/health` | Ninguna (margen izquierdo) |
   | **Dentro de `if __name__ == "__main__":`** | Todo el **armado**: cargar el `.env`, crear el engine, los firmantes, los servicios, el guard y registrar las rutas, y por último `app.run(...)` | 4 espacios |

   El bloque `if __name__ == "__main__":` solo se ejecuta cuando arrancas el programa con `python app.py` o con `F5`. Si otro archivo hace `from app import ...` (por ejemplo, tus scripts de comprobación), Python **no** ejecuta ese bloque: no se lee el `.env`, no se conecta a la base ni se crean servicios. **Regla para las secciones siguientes:** cada sección agrega sus líneas dentro del `if`, con 4 espacios, **encima de `app.run(...)`** (que siempre va al final, porque `app.run` no devuelve hasta que paras el servidor: lo que escribas debajo no se ejecuta). Con este diseño, las rutas solo se registran al arrancar con `python app.py` o `F5`.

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
   | `NameError: name 'load_dotenv' is not defined` | Falta `from dotenv import load_dotenv` en los imports |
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
   | 1 | `Flask(__name__)` y `/health` (fuera del `if`); `load_dotenv()` y `app.run` (dentro) | El servidor arranca y `/health` responde |
   | 3 | Dentro del `if`: leer `DATABASE_URL`, crear el engine y la session factory | Arranca sin error de conexión |
   | 4 y 4.1 | Nada nuevo en `app.py`: las tablas las crea Alembic con `alembic upgrade head` | Las tablas aparecen en la base (`\dt` en `psql`) |
   | 7 | Fuera del `if`: `BASE_DIR`, constantes `JWT_*`, `get_int_env` y `read_key`. Dentro: hasher y los dos pares signer/verifier | Arranca sin errores de llaves ni de import |
   | 8 | Dentro del `if`: `engine`, `session_factory` y la `uow_factory` (con `functools.partial`) | Arranca sin errores de import |
   | 9 | Dentro del `if`: instanciar los cuatro servicios | Arranca sin errores de import |
   | 10 y 11 | `register_error_handlers` (fuera del `if`); `AuthenticationGuard` y los `register_*_routes` (dentro) | Probar los endpoints desde Postman/curl (sección 14) |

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
3. **`exceptions.py`:** crea el archivo en la raíz. No necesita imports. Escribe las clases **en este orden** (cada hija debe ir después de su padre; si no, `NameError`). Todas se escriben a nivel de módulo, sin sangría, y cada una lleva dos atributos de clase: `status_code` (el código HTTP, un `int`) y `message` (el texto que verá el cliente).

   | Orden | Clase | Hereda de | `status_code` | `message` (ejemplo) | Quién la lanza |
   |---|---|---|---|---|---|
   | 1 | `AppError` | `Exception` | 500 | `"Error interno de la aplicación."` | Nadie directamente: es la base. El manejador de errores (sección 11) atrapa **todas** las que heredan de ella |
   | 2 | `NotFoundError` | `AppError` | 404 | `"Registro no encontrado."` | Repositorios (`get_by_id`, `get_by_username`, `get_by_jti`) y `DocumentService.get_by_id` |
   | 3 | `ConflictError` | `AppError` | 409 | `"El recurso entra en conflicto con uno existente."` | Repositorios, al fallar un `flush` por valor duplicado o FK |
   | 4 | `AuthenticationError` | `AppError` | 401 | `"No autenticado."` | Nadie directamente: agrupa los errores de autenticación |
   | 5 | `InvalidCredentialsError` | `AuthenticationError` | (hereda 401) | `"Credenciales inválidas."` | `AuthenticationService.login`: usuario inexistente **o** contraseña incorrecta (mismo mensaje en ambos) |
   | 6 | `InvalidTokenError` | `AuthenticationError` | (hereda 401) | `"Token inválido o expirado."` | `JwtVerifier.decode`, `AuthenticationGuard`, `AuthenticationService.refresh` y `logout` |
   | 7 | `AuthorizationError` | `AppError` | 403 | `"No tiene permisos para realizar esta acción."` | `AuthenticationGuard.require_role` (token válido, rol insuficiente) |
   | 8 | `ConfigurationError` | `Exception` (**no** `AppError`) | — | — | `app.py`, al leer un `.env` mal configurado. No es un error HTTP: no lleva `status_code` ni `message` |

   Cómo escribir cada clase (ejemplo con la fila 2, en palabras):
   1. Una línea `class NotFoundError(AppError):` (el padre entre paréntesis).
   2. Debajo, con 4 espacios de sangría, `status_code = 404`.
   3. Debajo, con la misma sangría, `message = "Registro no encontrado."`.
   4. Las filas 5 y 6 **solo** llevan `message`: el `status_code` lo heredan de `AuthenticationError`. Una clase sin atributos propios necesita `pass` en su cuerpo; si lleva `message`, no hace falta.

   Notas:
   - La clase `AppError` es la única que declara los dos atributos con valor por defecto; las demás cambian lo que necesiten.
   - **Mensajes genéricos a propósito** en autenticación: no revelar si falló el usuario o la contraseña.
   - Un error de validación de negocio (400/422) es opcional; si lo creas, dale un nombre distinto a `pydantic.ValidationError` (por ejemplo `BusinessValidationError`) para no confundirlos.
   - PyJWT también tiene una `InvalidTokenError` (en `jwt`). Por eso en el adaptador JWT se importa el módulo (`import jwt`) y se accede como `jwt.PyJWTError`, para no mezclarla con la de dominio.

   **Verificación:** desde la raíz, `python -c "from exceptions import NotFoundError, ConflictError, InvalidCredentialsError, InvalidTokenError, AuthorizationError, ConfigurationError; print(InvalidCredentialsError.status_code, InvalidTokenError.message)"` debe imprimir `401 Token inválido o expirado.`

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
4. **Cómo se usan juntas, en `app.py`** (dentro del `if __name__ == "__main__":`, sección 8): primero `engine = create_db_engine(database_url)` y luego `session_factory = create_session_factory(engine)`. El `engine` también lo reutiliza `alembic/env.py` (sección 4.1) llamando a `create_db_engine`.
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
2. Cuando Python **importa** un archivo de modelo (por ejemplo `user_model.py`), ejecuta la definición `class User(Base)` con su `__tablename__` y sus `mapped_column(...)`.
3. En ese instante, SQLAlchemy construye una descripción de la tabla (nombre, columnas, tipos, claves foráneas) y la **registra** en `Base.metadata`. Ocurre al *definir* la clase, no al usarla.
4. Quien quiere construir o comparar tablas lee esa lista: Alembic (sección 4.1) la compara con la base real para generar la migración, y `Base.metadata.create_all(engine)` (que este proyecto no usa) la recorre y ejecuta un `CREATE TABLE` por cada tabla que falte, en el orden que imponen las claves foráneas (primero `user`, luego `document`, etc.).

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
| 2 | `user_model.py` | `User` | `user` | nada |
| 3 | `refresh_token_model.py` | `RefreshToken` | `refresh_token` | `user` |
| 4 | `document_model.py` | `Document` | `document` | `user` |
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
| `Role` | `roles` | Valor por defecto del rol en `User` |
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

| Lado | Qué lleva | Ejemplo conceptual (`User` 1─N `Document`) |
|---|---|---|
| "Muchos" (el que tiene la FK) | Una columna con `ForeignKey(...)` **y** un `relationship` hacia el padre | En `Document`: columna `user_id` + atributo `user` |
| "Uno" (el padre) | Solo un `relationship` hacia la lista de hijos | En `User`: atributo `documents` |

- Los dos `relationship` se enlazan con `back_populates="nombre_del_atributo_en_el_otro_lado"`. Los nombres deben coincidir **exactamente** en ambos lados.
- `ForeignKey` recibe **`"nombre_de_tabla.columna"`** (el `__tablename__`, no el nombre de la clase): `ForeignKey("user.id")`.
- `relationship` recibe la clase como **string con el nombre exacto de la clase** (`"Document"`, no `"document"`): `Mapped[list["Document"]]` en el lado "uno", `Mapped["User"]` en el lado "muchos".
- **Nunca** hagas un `import` real de un modelo dentro de otro: crea un import circular. Para que Pylance no marque "no definido", importa la clase solo dentro de `if TYPE_CHECKING:` (`from typing import TYPE_CHECKING`).
- **Trampa de orden:** si escribes un `relationship` hacia una clase que aún no existe, SQLAlchemy falla al usar los modelos con `failed to locate a name`. Por eso en esta guía las relaciones se agregan **al final** (paso 9), cuando ya existen las 5 clases.

**Las tres formas de línea que existen (cópialas cambiando los nombres):**

| Qué es | Forma exacta de la línea | Dónde va |
|---|---|---|
| Columna con clave foránea | `user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), nullable=False, index=True)` | En la clase "muchos". `ForeignKey(...)` es el **primer argumento** de `mapped_column`, igual que `String(100)` en otras columnas |
| Relación hacia el padre (lado "muchos") | `user: Mapped["User"] = relationship(back_populates="documents")` | En la clase "muchos" (`Document`), debajo de las columnas |
| Relación hacia los hijos (lado "uno") | `documents: Mapped[list["Document"]] = relationship(back_populates="user")` | En la clase "uno" (`User`), debajo de las columnas |

Cómo leer `user: Mapped["User"] = relationship(back_populates="documents")`:
- `user` es el nombre del atributo (así harás `document.user`).
- `Mapped["User"]` dice "aquí hay **un** `User`" (entre comillas, nombre exacto de la clase).
- `back_populates="documents"` es el nombre del atributo **en la otra clase** (`User.documents`). Y en `User`, `back_populates="user"` apunta de vuelta a `Document.user`. Cada lado nombra al del otro.
- `relationship(...)` **no** lleva la clave foránea: SQLAlchemy la encuentra sola buscando el `ForeignKey` entre las dos tablas.
- La columna `user_id` y el atributo `user` son cosas distintas: `user_id` es el número que se guarda en la base; `user` es el objeto `User` completo que SQLAlchemy carga por ti. Los dos van en la clase `Document`.

**Ejemplo completo con los dos archivos (`User` ↔ `Document`)**. Solo se muestran las partes relevantes; `...` representa las columnas que ya escribiste:

`models/document_model.py`, de arriba a abajo:

```
from typing import TYPE_CHECKING
from sqlalchemy import ForeignKey, ...            # los tipos que ya usabas
from sqlalchemy.orm import Mapped, mapped_column, relationship
from infrastructure.db import Base

if TYPE_CHECKING:
    from models.user_model import User            # solo para el editor

class Document(Base):
    __tablename__ = "document"
    ...                                           # id, number, etc.
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), nullable=False, index=True)
    user: Mapped["User"] = relationship(back_populates="documents")
```

`models/user_model.py`, de arriba a abajo:

```
from typing import TYPE_CHECKING
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from infrastructure.db import Base

if TYPE_CHECKING:
    from models.document_model import Document      # solo para el editor

class User(Base):
    __tablename__ = "user"
    ...                                           # id, username, etc.
    documents: Mapped[list["Document"]] = relationship(back_populates="user")
```

Detalles que suelen fallar:
- El bloque `if TYPE_CHECKING:` va **después** de los imports normales y **antes** de la clase. Dentro de él **sí** se escribe un `import` real de la otra clase; Python lo ignora al ejecutar y solo lo lee el editor.
- Hay que importar `relationship` (de `sqlalchemy.orm`) y `ForeignKey` (de `sqlalchemy`) arriba del archivo; si no, `NameError`.
- El nombre dentro de las comillas (`"User"`, `"Document"`) es el nombre de la **clase**, con mayúscula.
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

**Qué hacer después:** a partir del Paso 2, cada vez que termines un modelo y lo agregues a `models/__init__.py`, vuelve a ejecutar este mismo script. La línea que empieza con `Después de importar modelos:` irá creciendo: `['item']`, luego `['item', 'user']`, y así hasta mostrar las 5 tablas (el orden puede variar). La línea `Antes de importar modelos:` siempre muestra `[]`.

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

**Paso 3: `user_model.py`.** Archivo completo:

```
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column
from infrastructure.db import Base
from roles import Role


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False, default=Role.USER.value)
```

- `from roles import Role`: viene del archivo `roles.py` de la raíz (sección 2).
- `password` mide 255 porque guarda el **hash**, no la contraseña.
- `default=Role.USER.value` es el valor que se guarda si no indicas el rol (`"user"`).
- Cuidado con los nombres de tabla que son palabras reservadas de PostgreSQL (`user`, `order`, `group`...): SQLAlchemy los entrecomilla solo, pero en SQL escrito a mano hay que ponerlos entre comillas dobles. **`user` es una de ellas:** en `psql` escribe `"user"` (con comillas dobles), por ejemplo `SELECT * FROM "user";`. Sin comillas, PostgreSQL da `ERROR: syntax error at or near "user"` o devuelve el usuario de la base de datos en vez de la tabla.
- Agrega `from models.user_model import User` a `models/__init__.py`. **Comprueba:** `['item', 'user']`.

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
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), nullable=False, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
```

- `jti` es el identificador único del token (un UUID mide 36 caracteres). Solo se guarda el `jti`, **nunca** el token completo.
- `ForeignKey("user.id")` va como primer argumento de `mapped_column`; usa el nombre de la **tabla** (`user`), no el de la clase.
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
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id"), nullable=False, index=True)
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

**Paso 8: comprobar que no hay ciclos.** `python check_models.py` debe terminar sin errores. El orden de dependencia de las tablas queda: `user` y `item` primero; luego `refresh_token` e `document`; al final `document_line`.

**Paso 9: agregar las relaciones (ahora que existen las 5 clases).** Un par a la vez, ejecutando `check_models.py` después de cada uno:

| Par | En el lado "muchos" | En el lado "uno" |
|---|---|---|
| `User` ↔ `Document` | En `Document`: atributo `user`, tipo `Mapped["User"]`, `relationship(back_populates="documents")` | En `User`: atributo `documents`, tipo `Mapped[list["Document"]]`, `relationship(back_populates="user")` |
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
| `NoReferencedTableError: ... could not find table 'user'` | El `ForeignKey` apunta a una tabla no registrada: modelo sin importar en `__init__.py`, o nombre mal escrito (`"users.id"` en vez de `"user.id"`) |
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
| Opcional en un **Create** (columna que acepta `NULL`, ej. un teléfono) | Igual que en Update: tipo "X o `None`" y `Field` con `default=None` **más** las restricciones |

**Trampa: "acepta `None`" no es lo mismo que "es opcional".** Son dos cosas independientes:

| Declaración del campo | Cliente omite el campo | Cliente envía `null` | Cliente envía `""` (con `min_length=1`) |
|---|---|---|---|
| Tipo "X o `None`" **sin** `default` | 400, `Field required` (sigue siendo **obligatorio**) | Aceptado, el valor es `None` | 400, `string_too_short` |
| Tipo "X o `None`" **con** `default=None` | Aceptado, el valor es `None` | Aceptado, el valor es `None` | 400, `string_too_short` |

- El tipo "X o `None`" solo dice qué valores se aceptan **si el campo viene**. Que pueda **no venir** lo decide `default`.
- Regla para cada campo de un `Create`: ¿la columna del modelo es `nullable=False`? Entonces es obligatorio (sin `default`). ¿Es `nullable=True`? Entonces es opcional: tipo "X o `None`" **y** `default=None`. Escribir solo el tipo es el error más común.
- Verificación: `python -c "from dtos.<archivo> import <ClaseCreate>; print(<ClaseCreate>.model_validate({'<campo_obligatorio>': 'x'}))"` sin el campo opcional debe imprimir el DTO con ese campo en `None`; si lanza `ValidationError` con `Field required`, falta `default=None`.

| Tipo del campo | Restricciones válidas |
|---|---|
| texto (`str`) | `min_length`, `max_length` |
| número (`int`, `Decimal`) | `gt` (mayor que), `ge` (mayor o igual), `lt`, `le` |
| lista | `min_length`, `max_length` |

Usar una restricción en un tipo que no le corresponde (por ejemplo `gt` en un texto) da error al importar el módulo. Si el cliente no envía un campo opcional, no se valida.

**Cómo decidir qué relaciones incluye un DTO de lectura:**
- **Se anida** lo que el objeto *contiene* (composición): sin eso el objeto está incompleto. `DocumentDTO` incluye `document_lines: list[DocumentLineDTO]`.
- **Se referencia solo por id** lo que el objeto *usa* (asociación): `DocumentDTO` lleva `user_id`, `DocumentLineDTO` lleva `item_id`; no se anida un `UserDTO` ni un `ItemDTO`.
- **`UserDTO` no incluye documentos.** Un usuario es una identidad; sus documentos se consultan aparte (`GET /documents`, filtrado por el token). Incluirlos cargaría todos en cada lectura, puede dar `DetachedInstanceError` (sesión cerrada sin `selectinload`) y crea un ciclo `User → Document → User`.
- **Todo lo que anides en un DTO debe cargarse en el repositorio** con `selectinload` (sección 8). No hacerlo tiene **dos** síntomas distintos, según dónde construyas el DTO:

  | Dónde se construye el DTO | Qué pasa si el repositorio no carga la relación |
  |---|---|
  | **Fuera** del `with` (sesión cerrada) | `DetachedInstanceError`: falla y lo ves |
  | **Dentro** del `with` (sesión abierta, como hacen los servicios de la sección 9) | **No falla**: SQLAlchemy lanza una consulta extra por cada objeto (problema **N+1**, ver sección 8). Con 100 padres son 101 consultas; funciona, pero lento, y nadie lo avisa |

- **Regla de oro al agregar un campo de relación a un DTO de lectura** (cualquier entidad, no solo la del ejemplo): en el mismo momento, agrega su `selectinload` al `load_options` del repositorio de esa entidad (sección 8). Un campo de relación en el DTO sin su `selectinload` en el repositorio es un defecto, aunque la respuesta salga correcta.
- Esto aplica a **todo** DTO de lectura que anide algo: si `UserDTO` llevara una lista de hijos, `UserRepository` necesitaría `load_options` con ese `selectinload`. Los tres lugares (modelo, DTO, repositorio) se revisan juntos.

**Archivos que vas a crear (en `dtos/`), en este orden:**

| Orden | Archivo | Clases | Hereda de |
|---|---|---|---|
| 1 | `read_base_dto.py` | `ReadBaseDTO` | `BaseModel` |
| 2 | `input_base_dto.py` | `InputBaseDTO` | `BaseModel` |
| 3 | `item_dto.py` | `ItemDTO`, `ItemCreateDTO`, `ItemUpdateDTO` | `ReadBaseDTO` / `InputBaseDTO` |
| 4 | `user_dto.py` | `UserDTO`, `UserCreateDTO`, `UserUpdateDTO`, `UserLoginDTO` | idem |
| 5 | `auth_dto.py` | `TokenDTO`, `RefreshTokenDTO` | `ReadBaseDTO` / `InputBaseDTO` |
| 6 | `document_line_dto.py` | `DocumentLineDTO`, `DocumentLineCreateDTO` | idem |
| 7 | `document_dto.py` | `DocumentDTO`, `DocumentCreateDTO` | idem |

**Convención:** `XDTO` = lo que **sale** (lectura); `XCreateDTO` / `XUpdateDTO` / `UserLoginDTO` / `RefreshTokenDTO` = lo que **entra**.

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

4. **`user_dto.py`** (imports: `Field`, las dos bases):

   | Clase | Hereda | Campo | Tipo | Restricción | Oblig. |
   |---|---|---|---|---|---|
   | `UserDTO` | `ReadBaseDTO` | `id` | `int` | — | — |
   | | | `username` | `str` | — | — |
   | | | `role` | `str` | — | — |
   | `UserCreateDTO` | `InputBaseDTO` | `username` | `str` | `min_length=3`, `max_length=50` | sí |
   | | | `password` | `str` | `min_length=8`, `max_length=128` | sí |
   | `UserUpdateDTO` | `InputBaseDTO` | `username` | `str \| None` | `default=None`, `min_length=3`, `max_length=50` | no |
   | | | `password` | `str \| None` | `default=None`, `min_length=8`, `max_length=128` | no |
   | `UserLoginDTO` | `InputBaseDTO` | `username` | `str` | ninguna | sí |
   | | | `password` | `str` | ninguna (no reveles las reglas al atacante) | sí |

   `UserDTO` **no** tiene `password` ni lista de documentos; ningún DTO de entrada tiene `role`.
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
   | | | `user_id` | `int` | — | — |
   | | | `document_lines` | `list[DocumentLineDTO]` | — | — |
   | `DocumentCreateDTO` | `InputBaseDTO` | `number` | `str` | `max_length=10` | sí |
   | | | `created_date` | `datetime` | ninguna | sí |
   | | | `description` | `str` | `max_length=100` | sí |
   | | | `document_lines` | `list[DocumentLineCreateDTO]` | `min_length=1` (no puede venir vacía) | sí |

   - `list[OtroDTO]` indica una lista cuyos elementos son de ese DTO; Pydantic valida cada elemento con las reglas del DTO interno.
   - `document_lines` en `DocumentDTO` debe llamarse **igual** que el atributo del modelo `Document`, o `from_attributes` no lo encuentra.
   - `DocumentCreateDTO` **no** tiene `user_id` (sale del token), `total_amount`, `amount` ni `price`.
8. **Reglas de seguridad (revísalas al terminar):** un DTO de lectura de usuario nunca expone `password`; los DTOs de usuario nunca aceptan `role`; los de documento nunca aceptan `user_id` ni montos. Los DTOs nunca contienen modelos ORM.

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

`app.py` es la **raíz de composición**: el único archivo que crea las clases concretas y las entrega a quien las necesita. Aquí solo se preparan las piezas; todavía nada las usa. Hay dos zonas (sección 1): las **constantes y funciones** (cambios 2 y 3) van fuera del `if`; las **variables** (cambio 4) van **dentro** de `if __name__ == "__main__":`. Estado de partida: el `app.py` de la sección 1 (imports, `app = Flask(__name__)`, `/health` y el bloque `__main__` con `load_dotenv()` y `app.run`).

Haz estos cuatro cambios, **de arriba hacia abajo**:

**1. Agrega estos imports** al bloque de imports (los que ya estén, no los repitas):

- `import os`: leer variables de entorno.
- `from datetime import timedelta`: duración de los tokens.
- `from pathlib import Path`: rutas de las llaves.
- `from exceptions import ConfigurationError`: error de configuración.
- `from token_type import TokenType`: tipo de cada firmante/verificador.
- `from infrastructure.password_hasher import WerkzeugPasswordHasher`
- `from infrastructure.jwt_provider import JwtSigner, JwtVerifier`

**2. Debajo de los imports** y **antes** de `app = Flask(__name__)` (fuera del `if`, margen izquierdo), define tres constantes:

| Nombre | Valor | Para qué |
|---|---|---|
| `BASE_DIR` | `Path(__file__).resolve().parent` | La carpeta donde está `app.py`. Las rutas del `.env` se resuelven a partir de ella, sin depender de desde dónde ejecutes el programa |
| `JWT_ISSUER` | un texto fijo con el nombre de tu app (ej. `"mi-api"`) | El `issuer` de **todos** los firmantes y verificadores |
| `JWT_AUDIENCE` | otro texto fijo (ej. `"mi-api-clientes"`) | El `audience` de todos |

**3. Debajo de las constantes, también fuera del `if`, define dos funciones.** Solo se *definen* aquí; se *llaman* en el cambio 4, después de `load_dotenv()`, cuando ya existen las variables del `.env`:

| Función | Parámetros | Devuelve | Qué hace, en orden |
|---|---|---|---|
| `get_int_env` | `name: str`, `default: int` | `int` | (1) Lee `os.getenv(name)`. (2) Si no existe o está vacía, devuelve `default`. (3) Intenta convertirla con `int(...)`; si lanza `ValueError`, lanza `ConfigurationError` con un mensaje que incluya `name`. (4) Si el número es menor o igual a 0, lanza `ConfigurationError` también. (5) Devuelve el número |
| `read_key` | `env_name: str` | `str` | (1) Lee la variable de entorno `env_name` con `os.getenv` (contiene una **ruta**). (2) Si no existe, lanza `ConfigurationError` con un mensaje que incluya `env_name`. (3) Devuelve el **contenido** del archivo: `(BASE_DIR / ruta).read_text()` |

**4. Dentro de `if __name__ == "__main__":`**, con 4 espacios de sangría, **debajo de `load_dotenv()` y encima de `app.run(...)`**, crea estas variables, en este orden:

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

**Objetivo:** aislar todo el acceso a la base de datos. Un repositorio responde preguntas sobre datos ("¿existe este usuario?", "dame los documentos de este usuario"); no decide qué significa la respuesta para el negocio (eso es de los servicios, sección 9) y **nunca hace `commit`**. Además se escribe el `UnitOfWork`, que abre y cierra la sesión de cada caso de uso.

**Qué vas a crear en esta sección** (en este orden; cada archivo se escribe completo y se prueba antes de pasar al siguiente, salvo el 1, que se prueba junto con el 2). Además, un script temporal `check_repositories.py` en la raíz, que se crea en el Archivo 2 y se amplía en cada archivo:

| Orden | Archivo | Qué contiene |
|---|---|---|
| 1 | `repositories/base_repository.py` | Clase `BaseRepository` (operaciones comunes) |
| 2 | `repositories/item_repository.py` | Clase `ItemRepository` |
| 3 | `repositories/user_repository.py` | Clase `UserRepository` |
| 4 | `repositories/refresh_token_repository.py` | Clase `RefreshTokenRepository` |
| 5 | `repositories/document_repository.py` | Clase `DocumentRepository` |
| 6 | `repositories/unit_of_work.py` | Clase `UnitOfWork` |
| 7 | `app.py` (ya existe, solo se amplía) | `engine`, `session_factory` y `uow_factory` |

**Antes de empezar:**

- Secciones 3, 4 y 4.1 terminadas: las **tablas ya existen en PostgreSQL** (`alembic upgrade head` ejecutado) y `DATABASE_URL` está en el `.env`.
- Sección 2 terminada: `exceptions.py` tiene `NotFoundError` y `ConflictError`.
- Existe `repositories/__init__.py` (aunque esté vacío). Si falta, los imports `from repositories...` fallan con `ModuleNotFoundError`.

**Cinco ideas que necesitas para entender el código (léelas una vez):**

- **Sesión (`Session`):** la "conversación" con la base de datos. Todo lo que haces con ella (agregar, modificar, borrar) queda **pendiente** hasta que se confirma con `commit()`. Si algo falla, `rollback()` descarta lo pendiente.
- **`flush` vs `commit`:** `flush()` envía los cambios pendientes a la base (se ejecuta el `INSERT`, se asigna el `id` y se detectan duplicados), pero la transacción sigue abierta y se puede deshacer. `commit()` la confirma. Los repositorios solo hacen `flush`; el `commit` lo decide el servicio.
- **Unidad de trabajo (`UnitOfWork`):** una transacción = un caso de uso. Abre una sesión nueva al entrar al `with`, entrega los repositorios que comparten esa sesión y, al salir, hace `rollback` si hubo una excepción y cierra la sesión siempre.
- **Por qué `selectinload`:** al cerrar la sesión, los objetos quedan "desconectados" y leer una relación que no se cargó lanza `DetachedInstanceError`. `selectinload` carga la relación **antes** de cerrar.
- **El problema N+1 (la consulta extra por cada fila):** por defecto, una relación es *lazy* (perezosa): SQLAlchemy **no** la trae con la consulta principal; la trae **la primera vez que la lees**, con un `SELECT` propio. Si lees la relación de cada objeto de una lista (por ejemplo, al convertir cada padre a su DTO, que anida a sus hijos), son **1 consulta** por la lista **más N consultas** (una por padre). Por eso se llama N+1. No lanza error: solo es lento, y empeora al crecer los datos. Medido con 5 padres y 2 hijos cada uno:

  | Estrategia (en `load_options`) | Consultas | Cómo carga los hijos | Observación |
  |---|---|---|---|
  | Ninguna (lazy, el valor por defecto) | **6** (1 + 5) | Un `SELECT` por padre, al leer `padre.hijos` | Con 100 padres serían 101 |
  | `selectinload(Padre.hijos)` | **2** | Una segunda consulta con `WHERE padre_id IN (...)` para todos los padres | Funciona con `.scalars().all()` tal cual está en `get_all`. **Es la opción de esta guía** |
  | `joinedload(Padre.hijos)` | **1** | Un `JOIN` en la misma consulta | Con una **lista** de hijos exige llamar `.unique()` en el resultado (antes de `.scalars().all()`); sin eso lanza `InvalidRequestError: The unique() method must be invoked on this Result`. Los métodos heredados de `BaseRepository` no lo llaman, por eso no se usa aquí |

  **Cuándo se define `load_options`:** en el repositorio de **toda** entidad cuyo DTO de lectura anide una relación, sea la entidad que sea. No depende de cuántas entidades haya: es una regla por repositorio. Un repositorio sin relaciones anidadas en su DTO deja `load_options` como está (`()`).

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

*Para qué sirve.* `BaseRepository` lo van a usar todos los repositorios, y cada uno maneja un modelo distinto: `get_by_id` devuelve un `Item` en un repositorio y un `User` en otro. `T` es un **comodín de tipo**: un marcador de posición que representa "el modelo con el que se configuró este repositorio". Se rellena después, en el Archivo 2, cuando escribas `ItemRepository(BaseRepository[Item])`: ahí `T` pasa a significar `Item`.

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
- **`.scalars()`:** `execute` devuelve **filas**, y cada fila es una tupla con una columna (aquí, el objeto del modelo). `.scalars()` toma la primera columna de cada fila, y así `.all()` entrega los objetos (`Item`, `User`...) y no tuplas de un elemento.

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
3. `except IntegrityError as exc:` y, dentro, `raise ConflictError() from exc`. Salta cuando otra tabla referencia esa fila (por ejemplo, borrar un usuario que todavía tiene refresh tokens).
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
| Constructor `__init__(self, session: Session) -> None` | Un solo parámetro además de `self`. Su cuerpo es una sola línea que ejecuta el constructor del padre (explicada abajo) |

**El constructor es obligatorio en cada repositorio hijo** (Archivos 2, 3, 4 y 5): `ItemRepository`, `UserRepository`, `RefreshTokenRepository` y `DocumentRepository` **cada uno lleva su propio `__init__`**. Si lo omites, el código no falla al escribirlo, pero falla al usarlo con `TypeError: ... missing 1 required positional argument: 'model'`.

**Cómo se escribe el constructor, paso a paso.**

*Qué pasa sin él.* `ItemRepository` hereda de `BaseRepository`, y el constructor de `BaseRepository` (Archivo 1, paso 4) pide **dos** datos: `session` y `model`. Si en `ItemRepository` no escribes constructor, Python usa el del padre tal cual, y quien cree un `ItemRepository` tendría que pasar los dos datos. Pero el `UnitOfWork` (Archivo 6) solo tiene la sesión: él no sabe qué modelo maneja cada repositorio. Por eso cada repositorio hijo escribe su propio constructor con **un solo parámetro** (la sesión) y pone él mismo el segundo dato: su modelo.

*Qué hace la línea del cuerpo.* Usa `super()`, que significa "la clase padre" (aquí, `BaseRepository`). Con `super().__init__(...)` ejecutas el constructor del padre, el que guarda `self._session` y `self._model`. Se le pasan **dos argumentos posicionales, en este orden**:

| Posición | Qué se pasa | De dónde sale |
|---|---|---|
| 1 | `session` | El parámetro que recibió el constructor de `ItemRepository` |
| 2 | `Item` | La **clase** del modelo, sin paréntesis (por eso se importó arriba: `from models.item_model import Item`). Es un valor fijo: este repositorio siempre maneja `Item` |

*Cómo encajan los nombres.* Los argumentos entran en el mismo orden que los parámetros del padre: `session` → `session` y `Item` → `model`. (`self` no se escribe: `super()` lo pasa solo.)

*Qué cambia para quien lo usa.* Quien crea el repositorio escribe `ItemRepository(session)` y listo; el modelo ya va dentro. Los demás repositorios (Archivos 3, 4 y 5) se escriben igual y solo cambia la clase del segundo argumento (`User`, `RefreshToken`, `Document`).

*Cómo comprobarlo.* Después de crear `repo = ItemRepository(session)`, `repo._model is Item` debe dar `True`. Si da error, revisa el orden de los dos argumentos.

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

### Archivo 3: `repositories/user_repository.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Librerías externas:

- `from sqlalchemy import select`: consulta por `username`.
- `from sqlalchemy.orm import Session`: para tipar.

Módulos propios:

- `from exceptions import NotFoundError`
- `from models.user_model import User`
- `from repositories.base_repository import BaseRepository`

**2. La clase `UserRepository(BaseRepository[User])`:**

| Elemento | Detalle |
|---|---|
| Atributo `updatable` | `frozenset({"username", "password"})`. **Nunca** `role`: así ningún `update` puede escalar privilegios |
| Constructor `__init__(self, session: Session) -> None` | **No lo omitas.** Mismos pasos que en `ItemRepository` (Archivo 2): un parámetro `session` y una línea que ejecuta `super().__init__` con dos argumentos, `session` y la clase `User` (sin paréntesis) |
| Método `get_by_username(self, username: str) -> User` | Ejecuta `select(User).where(User.username == username)` y toma `scalar_one_or_none()`. Si es `None`, lanza `NotFoundError()`; si no, lo devuelve |

Este repositorio **solo informa** que el usuario no existe. Que "usuario inexistente" se trate igual que "contraseña incorrecta" lo decide el servicio de autenticación (sección 9), no esta capa.

**Pruébalo ahora.** Amplía `check_repositories.py` (importa `User` desde `models.user_model` y `UserRepository`). Con una sesión por prueba:

| # | Qué haces | Resultado esperado |
|---|---|---|
| 8 | `user = repo.create(User(username="check-user", password="x"))`, `commit`. Guarda `user_id = user.id`. Imprime `user.role` | `user` (el `default` del modelo se aplica durante el `flush`, así que ya está asignado antes del `commit`) |
| 9 | Con una sesión nueva: imprime `repo.get_by_username("check-user").id == user_id` | `True` |
| 10 | `repo.get_by_username("no-existe")` | `NotFoundError` |
| 11 | Con una sesión nueva: `repo.create(User(username="check-user", password="y"))` | `ConflictError` |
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
| Constructor `__init__(self, session: Session) -> None` | **No lo omitas.** Mismos pasos que en `ItemRepository` (Archivo 2), con la clase `RefreshToken` como segundo argumento de `super().__init__` |
| `get_by_jti(self, jti: str) -> RefreshToken` | Igual que `get_by_username`, pero filtrando por `RefreshToken.jti`. Lanza `NotFoundError()` si no existe |
| `revoke_all_for_user(self, user_id: int) -> None` | Revoca de una sola vez todos los tokens de un usuario (se usa cuando se detecta que un refresh token se reutilizó) |

**Cuerpo de `revoke_all_for_user`:** una consulta de actualización masiva, que se ejecuta con `self._session.execute(...)`:

| Llamada | Argumentos | Devuelve |
|---|---|---|
| `update(RefreshToken)` | Un argumento posicional: la clase del modelo | La sentencia de actualización |
| `.where(RefreshToken.user_id == user_id)` | La condición | La sentencia con el filtro |
| `.values(revoked=True)` | Columna por nombre | La sentencia con el valor a asignar |
| `self._session.execute(sentencia)` | La sentencia | Un `CursorResult`; su `.rowcount` es el número de filas cambiadas |

No devuelve nada (`None`) y, como todo en esta capa, **no hace `commit`**.

**Pruébalo ahora.** Amplía el script (importa `RefreshToken`, `RefreshTokenRepository`, `datetime`, `timedelta` y `timezone`). Usa el `user_id` de la prueba 8:

| # | Qué haces | Resultado esperado |
|---|---|---|
| 13 | `token = repo.create(RefreshToken(jti="check-jti", user_id=user_id, expires_at=datetime.now(timezone.utc) + timedelta(days=1)))`, `commit`. Guarda `token_id = token.id` | Sin error |
| 14 | Con una sesión nueva: imprime `repo.get_by_jti("check-jti").revoked` | `False` |
| 15 | `repo.get_by_jti("no-existe")` | `NotFoundError` |
| 16 | Con una sesión nueva: `repo.revoke_all_for_user(user_id)`, `commit`. En otra sesión, imprime `repo.get_by_jti("check-jti").revoked` | `True` |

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
| Constructor `__init__(self, session: Session) -> None` | **No lo omitas.** Mismos pasos que en `ItemRepository` (Archivo 2), con la clase `Document` como segundo argumento de `super().__init__` |
| `get_by_user_id(self, user_id: int) -> list[Document]` | `select(Document)` con `.where(Document.user_id == user_id)` y `.options(*self.load_options)`; devuelve `.scalars().all()` convertido a `list`. Una lista vacía es válido: **no** lanza `NotFoundError` |

`selectinload(Document.document_lines)` recibe el atributo de relación definido en el modelo (sección 4); el nombre debe coincidir exactamente.

**Este archivo es el molde para cualquier repositorio con relaciones.** Para otra entidad (llámala `Entidad`) cuyo DTO de lectura anide una lista (`hijos`), escribe, en este orden:

1. En los imports, agrega `selectinload` a la línea `from sqlalchemy.orm import Session` (queda `Session, selectinload`). Sin esto: `NameError: name 'selectinload' is not defined`.
2. Importa el modelo de la entidad (`from models.entidad_model import Entidad`); el atributo se lee de la clase, no de una instancia.
3. Dentro de la clase, escribe `load_options = (selectinload(Entidad.hijos),)`. La coma final es obligatoria (tupla de un elemento).
4. Si el DTO anida **dos** relaciones, la tupla lleva dos `selectinload(...)` separados por coma.
5. No hace falta reescribir `get_all` ni `get_by_id`: el `BaseRepository` ya aplica `*self.load_options` en ambos (Archivo 1), así que quedan cubiertos solos.
6. Los métodos propios que escribas con su propio `select(...)` (como `get_by_user_id` arriba, o `get_by_username` en `UserRepository`) **no** heredan nada: agrega `.options(*self.load_options)` a cada uno que devuelva entidades que se van a convertir a DTO.

La prueba de que funciona (contar las consultas) está en la sección 9, en las verificaciones de `DocumentService`.

**Pruébalo ahora.** Amplía el script (importa `Document` y `DocumentRepository`):

| # | Qué haces | Resultado esperado |
|---|---|---|
| 17 | Imprime `DocumentRepository(session).get_by_user_id(user_id)` con el usuario de la prueba 8 | `[]` (sin error) |
| 18 | Imprime `DocumentRepository.load_options` | Una tupla de un elemento, algo como `(<sqlalchemy.orm.strategy_options.Load object at 0x...>,)` |

Las pruebas con líneas reales se hacen en la sección 9, cuando exista el servicio que las crea.

---

### Archivo 6: `repositories/unit_of_work.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Librerías externas:

- `from sqlalchemy.orm import Session, sessionmaker`: solo para tipar la fábrica.

Módulos propios:

- `from repositories.user_repository import UserRepository`
- `from repositories.document_repository import DocumentRepository`
- `from repositories.item_repository import ItemRepository`
- `from repositories.refresh_token_repository import RefreshTokenRepository`

**2. Qué es la clase `UnitOfWork` y cómo se va a usar.** Antes de escribirla, mira cómo la va a usar un servicio (sección 9). Es un bloque `with`:

| Línea | Qué ocurre |
|---|---|
| `with uow_factory() as uow:` | (a) `uow_factory()` crea un `UnitOfWork` nuevo. (b) Python ejecuta su método `__enter__`. (c) Lo que `__enter__` **devuelve** queda guardado en la variable `uow` |
| Las líneas con sangría dentro del `with` | El servicio trabaja con `uow.items`, `uow.users`, etc., y llama a `uow.commit()` si quiere guardar |
| Al terminar el bloque | Python ejecuta el método `__exit__`, **siempre**: tanto si el bloque terminó bien como si hubo una excepción |

**Dónde va ese `with`:** en el **servicio** (sección 9), no en esta clase. En esta sección solo escribes `UnitOfWork`; el `with` lo escribirás cuando hagas los servicios. Mientras tanto, solo lo usa tu script de prueba `check_repositories.py`. Así se reparte el trabajo en una petición:

```
 Servicio (sección 9)                       UnitOfWork (la clase de este archivo)
 ─────────────────────                      ─────────────────────────────────────
 with uow_factory() as uow:  ─────────────► __init__ + __enter__: abre la sesión,
                                            crea los repositorios, devuelve self
     uow.items.create(...)   ─────────────► ItemRepository: add + flush (sin commit)
     uow.commit()            ─────────────► commit(): confirma los cambios
 (termina el bloque `with`)  ─────────────► __exit__: si hubo error, rollback;
                                            siempre close() de la sesión
```

Una clase que funciona con `with` se llama *context manager* y se consigue escribiendo dos métodos con nombre fijo: `__enter__` (qué pasa al entrar) y `__exit__` (qué pasa al salir). Además, la clase lleva un constructor y dos métodos propios, `commit` y `rollback`. Se escriben **uno por uno, en este orden** (pasos 3 a 7).

**3. Constructor `__init__`.**

| Parámetros | Devuelve |
|---|---|
| `self`, `session_factory: sessionmaker[Session]` | `None` |

(`sessionmaker[Session]` es solo la anotación de tipo: "una fábrica de sesiones". Por eso se importaron `Session` y `sessionmaker` arriba.)

Escríbelo en este orden:

1. Guarda el parámetro en un atributo: `self._session_factory = session_factory`.
2. Crea el atributo `self._session` con el valor `None`. Todavía **no hay sesión**: se crea en `__enter__`. Se declara aquí para que el atributo exista siempre.

El constructor **no abre ninguna sesión** ni crea repositorios.

**4. Método `__enter__`.** Se ejecuta al entrar al `with`. Crea la sesión y los repositorios.

| Parámetros | Devuelve |
|---|---|
| `self` | `UnitOfWork` (en la anotación `-> "UnitOfWork"` va **entre comillas**; la explicación está justo debajo de los pasos) |

Escríbelo en este orden:

1. **Abre la sesión:** guarda en `self._session` el resultado de **llamar** a la fábrica: `self._session_factory()` (con paréntesis; cada llamada produce una sesión nueva).
2. **Crea los repositorios, uno por línea**, y guarda cada uno en un atributo de `self`. A **todos** se les pasa **la misma** `self._session` (comparten la transacción):

   | Atributo | Se crea con |
   |---|---|
   | `self.items` | `ItemRepository(self._session)` |
   | `self.users` | `UserRepository(self._session)` |
   | `self.documents` | `DocumentRepository(self._session)` |
   | `self.refresh_tokens` | `RefreshTokenRepository(self._session)` |

3. **Devuelve `self`.** Es lo que queda guardado en `uow` en la línea `with ... as uow:`. Si olvidas este `return`, `uow` valdrá `None` y fallará con `AttributeError: 'NoneType' object has no attribute 'items'`.

Los repositorios se crean aquí y no en el constructor porque necesitan la sesión, y la sesión no existe hasta este momento.

**Por qué la anotación `-> "UnitOfWork"` lleva comillas.** Son dos cosas distintas, no las mezcles:

| Qué | Qué es |
|---|---|
| Lo que el método **devuelve** | El objeto `self` (el paso 3 de arriba). **No** devuelve el texto `"UnitOfWork"` |
| `-> "UnitOfWork"` | Solo una **anotación de tipo**: una nota para el editor que dice "este método devuelve un `UnitOfWork`". Python no la usa para nada al ejecutar |

*Por qué entre comillas:* Python lee la línea `def __enter__(self) -> ...:` **en el momento de definir la clase**, cuando la clase `UnitOfWork` todavía se está construyendo y el nombre `UnitOfWork` aún no existe. Si lo escribes sin comillas, falla al importar el archivo con `NameError: name 'UnitOfWork' is not defined`. Con comillas, Python lo guarda como texto y el editor lo resuelve después, cuando la clase ya existe. (Esto solo pasa cuando un método menciona **su propia clase** en una anotación; en los demás archivos de la sección no hace falta.)

*Cómo comprobarlo:* escribe `-> UnitOfWork` sin comillas, importa el archivo y verás el `NameError`; vuelve a ponerlas.

**5. Método `__exit__`.** Se ejecuta al salir del `with`, siempre. Descarta lo no confirmado si hubo error y cierra la sesión.

| Parámetros | Devuelve |
|---|---|
| `self`, `exc_type`, `exc`, `tb` | `None` |

Los tres últimos parámetros los pasa Python solo: el tipo de la excepción, la excepción y su traza. Si el bloque terminó sin error, los tres valen `None`. Deben estar escritos aunque no uses `exc` ni `tb`.

Escríbelo en este orden:

1. Abre un `try:`.
2. Dentro del `try`, un `if exc_type is not None:` (hubo una excepción) y, dentro del `if`, `self._session.rollback()`.
3. Debajo, al mismo nivel que el `try`, un `finally:` y, dentro, `self._session.close()`. Todo lo que está en `finally` se ejecuta **siempre**, incluso si el `rollback` fallara.
4. **No escribas `return`.** Al devolver `None`, la excepción original sigue su camino hacia el servicio y las rutas (que la convierten en respuesta HTTP). Si `__exit__` devolviera `True`, la excepción se tragaría en silencio.

**6. Método `commit`.**

| Parámetros | Devuelve |
|---|---|
| `self` | `None` |

Una sola línea: `self._session.commit()`. Es lo que llamará el servicio para confirmar los cambios.

**7. Método `rollback`.**

| Parámetros | Devuelve |
|---|---|
| `self` | `None` |

Una sola línea: `self._session.rollback()`. Descarta los cambios pendientes sin esperar a salir del `with`.

**Un dato para la sección 9:** los servicios no reciben un `UnitOfWork` ni una sesión: reciben una **`uow_factory`**, una función sin parámetros que devuelve un `UnitOfWork` nuevo. Cada `with uow_factory() as uow:` es una transacción nueva.

**Pruébalo ahora.** Cambia `check_repositories.py` para usar el `UnitOfWork` en lugar de abrir sesiones a mano. Importa `UnitOfWork` desde `repositories.unit_of_work` y `partial` desde `functools`; crea `uow_factory = partial(UnitOfWork, session_factory)`.

| # | Qué haces | Resultado esperado |
|---|---|---|
| 19 | `with uow_factory() as uow:` crea un `Item` con `uow.items.create(...)`, `uow.commit()`, imprime el `id` | Un entero |
| 20 | En otro `with`, imprime `len(uow.items.get_all()) >= 1` | `True` |
| 21 | **Fuera** de cualquier `with`, `try: with uow_factory() as uow: uow.users.create(User(username="check-user", password="z"))` y `except ConflictError:` imprime `ConflictError`. El `try/except` va **por fuera** del `with`: la excepción debe atravesar `__exit__` | `ConflictError` |
| 22 | Inmediatamente después, abre un `with` nuevo e imprime `len(uow.users.get_all()) >= 1` | `True` (la sesión rota de la prueba 21 se descartó; la nueva funciona) |
| 23 | Con el usuario y su token de la prueba 13 todavía existentes: `try: with uow_factory() as uow: uow.users.delete(user_id)` y `except ConflictError:` imprime `ConflictError` | `ConflictError` (el token referencia al usuario y la FK lo impide) |
| 24 | Limpieza, en un solo `with`: `uow.refresh_tokens.delete(token_id)`, `uow.users.delete(user_id)`, `uow.items.delete(<id del ítem de la prueba 19>)` y `uow.commit()`. **Ese orden**: primero el token, luego el usuario | Sin error |

---

### Archivo 7: `app.py` (ya existe; se amplía)

Solo se prepara el `engine`, la fábrica de sesiones y la `uow_factory`; todavía nada los usa. Todo va **dentro** de `if __name__ == "__main__":` (4 espacios), no en el margen izquierdo.

**1. Agrega estos imports** (los que ya estén, no los repitas):

- `from functools import partial`: para armar la `uow_factory`.
- `from infrastructure.db import create_db_engine, create_session_factory`: funciones de la sección 3.
- `from repositories.unit_of_work import UnitOfWork`

**2. Dentro del `if`, debajo de las variables de la sección 7** (`hasher`, firmantes, verificadores) y **encima de `app.run(...)`**, crea estas variables, en este orden:

| Variable | Se crea con | Notas |
|---|---|---|
| `engine` | `create_db_engine(os.getenv("DATABASE_URL"))` | Se crea **una sola vez**. Si `DATABASE_URL` no existe, `os.getenv` devuelve `None` y SQLAlchemy falla con `ArgumentError` (ver errores frecuentes de la sección 3) |
| `session_factory` | `create_session_factory(engine)` | Es la fábrica, no una sesión |
| `uow_factory` | `partial(UnitOfWork, session_factory)` | `partial` crea una función que, al llamarla sin argumentos, ejecuta `UnitOfWork(session_factory)`. Los servicios recibirán esto |

**Pruébalo ahora:**

1. Ejecuta con `F5` (o `python app.py`): debe arrancar sin errores y `/health` debe seguir respondiendo `{"status":"ok"}`.
2. Temporalmente, dentro del `if` y encima de `app.run(...)`, agrega `with uow_factory() as uow: print(type(uow).__name__)`. Al arrancar debe imprimir `UnitOfWork`. Bórralo después. (Como `uow_factory` vive dentro del `if`, otro archivo no puede importarla con `from app import uow_factory`; por eso tus scripts de comprobación crean la suya, como en el paso 1 de `check_repositories.py`.)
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
| `AttributeError: 'UnitOfWork' object has no attribute 'users'` | Archivo 6 | Se usó `uow` fuera del `with`, o no se crearon los repositorios dentro de `__enter__` |
| `AttributeError: 'NoneType' object has no attribute 'commit'` | Archivo 6 | Se llamó a `commit()` fuera del `with` (la sesión es `None` hasta `__enter__`) |
| `NotFoundError` en una prueba que debería encontrar la fila | Cualquiera | Falta `commit()` antes de abrir otra sesión: lo que no se confirma no lo ve nadie más |
| El dato no queda guardado | Servicios | Falta `uow.commit()` en el servicio (los repositorios nunca lo hacen) |
| `IntegrityError` llega hasta la ruta | Archivo 1 | No se capturó en `create`, `update` o `delete` para traducirla a `ConflictError` |
| `PendingRollbackError` (subclase de `InvalidRequestError`): "This Session's transaction has been rolled back" | Cualquiera | Se siguió usando la sesión después de un error de `flush`. El `UnitOfWork` debe hacer `rollback` al salir con excepción y abrir una sesión nueva en cada caso de uso |
| `DetachedInstanceError: Instance ... is not bound to a Session` | Archivo 5 | Se leyó una relación después de cerrar la sesión: falta `load_options` con `selectinload`, o se convirtió a DTO fuera del `with` |
| `TypeError: ... argument after * must be an iterable, not Load` | Archivo 5 | Falta la coma final en `load_options = (selectinload(...),)`: sin ella no es una tupla |
| Todo funciona pero la lista tarda y, con `echo=True`, se ven muchos `SELECT ... WHERE ... = %(param_1)s` casi idénticos | Archivos 2 a 5 | Problema N+1: el DTO anida una relación y el repositorio de esa entidad no define `load_options` con `selectinload`; cada fila dispara su propia consulta |
| `InvalidRequestError: The unique() method must be invoked on this Result, as it contains results that include joined eager loads against collections` | Archivo 1 o 5 | Se usó `joinedload` sobre una lista de hijos sin `.unique()`. Cámbialo por `selectinload` |
| `selectinload` no tiene efecto en un método propio | Archivos 3 a 5 | Ese método hace su propio `select(...)` sin `.options(*self.load_options)` |
| `MultipleResultsFound` | Archivos 3 y 4 | Hay filas duplicadas en una columna que debería ser `unique` (revisa el modelo y las migraciones) |
| `ArgumentError: Could not parse SQLAlchemy URL` | Archivo 7 | `DATABASE_URL` vacía o con formato inválido (sección 3) |

---

## 9. Capa de servicios (`services/`)

**Objetivo:** la lógica de negocio. Cada servicio recibe sus dependencias **por constructor** (la `uow_factory` y los protocolos de la sección 6), recibe y devuelve **DTOs**, y no conoce Flask, HTTP, Werkzeug ni PyJWT. Aquí se escribe por fin el `with uow_factory() as uow:` que la sección 8 dejó preparado.

**Qué vas a crear en esta sección** (en este orden; cada archivo se escribe completo y se prueba antes de pasar al siguiente). Además, un script temporal `check_services.py` en la raíz, que se crea en el Archivo 1 y se amplía en cada archivo:

| Orden | Archivo | Qué contiene |
|---|---|---|
| 1 | `services/item_service.py` | Clase `ItemService` |
| 2 | `services/user_service.py` | Clase `UserService` |
| 3 | `services/authentication_service.py` | Clase `AuthenticationService` |
| 4 | `services/document_service.py` | Clase `DocumentService` |
| 5 | `app.py` (ya existe, solo se amplía) | Los cuatro servicios instanciados |

**Antes de empezar:**

- Secciones 5, 6, 7 y 8 terminadas: existen los DTOs, `services/protocols.py`, los adaptadores, los repositorios, el `UnitOfWork` y la `uow_factory` en `app.py`.
- Las tablas existen en PostgreSQL y están **vacías** (la limpieza de la prueba 24 de la sección 8 ya se hizo). Las pruebas de esta sección asumen una base sin ítems ni usuarios.
- Existe `services/__init__.py` (aunque esté vacío).
- `exceptions.py` (sección 2, paso 3) define estas clases, con **exactamente** estos nombres: `NotFoundError`, `ConflictError`, `InvalidCredentialsError` (hija de `AuthenticationError`, 401) e `InvalidTokenError` (hija de `AuthenticationError`, 401). Los servicios las importan con `from exceptions import ...`; si falta una, el import falla con `ImportError: cannot import name '...' from 'exceptions'`. Compruébalo con `python -c "from exceptions import NotFoundError, ConflictError, InvalidCredentialsError, InvalidTokenError"` desde la raíz: no debe imprimir nada.

**Tres ideas que necesitas para entender el código (léelas una vez):**

- **`uow_factory`:** una función sin parámetros que devuelve un `UnitOfWork` nuevo. El servicio la guarda en el constructor y **no** la ejecuta ahí: la ejecuta en cada método, para que cada caso de uso tenga su propia transacción.
- **El patrón `with`:** el `with self._uow_factory() as uow:` abre la transacción (sección 8, Archivo 6). Si el bloque termina bien y llamaste a `uow.commit()`, los cambios quedan guardados. Si dentro del bloque se lanza cualquier excepción, `__exit__` hace `rollback` y la excepción sigue su camino hacia las rutas.
- **Convertir a DTO dentro del `with`:** el servicio nunca devuelve un objeto ORM, solo DTOs. La conversión (`XDTO.model_validate(objeto)`) se hace **antes de salir del `with`**: al salir, la sesión se cierra y las relaciones no cargadas ya no se pueden leer (el error aparece al construir el DTO, ya sea como `DetachedInstanceError` o como `ValidationError` que lo envuelve).

**Reglas de la carpeta `services/`:**

- Solo contiene reglas de negocio. No importa `flask`, `werkzeug`, `jwt` ni `sqlalchemy`.
- Puede importar de `dtos/`, `models/`, `repositories/unit_of_work.py`, `exceptions.py` y `services/protocols.py`. Nunca de `routes/` ni de `infrastructure/`.
- Cada método que cambia datos llama a `uow.commit()`; los repositorios nunca lo hacen.
- Los métodos reciben DTOs y valores simples (`int`), y devuelven DTOs, listas de DTOs o `None`.
- Un archivo por servicio, nombrado `<entidad>_service.py`.

---

### Archivo 1: `services/item_service.py`

Crea el archivo vacío dentro de `services/`. Escribe, de arriba hacia abajo:

**1. Imports** (con una línea en blanco entre grupos):

Biblioteca estándar:

- `from collections.abc import Callable`: solo para tipar `uow_factory`.

Módulos propios:

- `from dtos.item_dto import ItemCreateDTO, ItemDTO, ItemUpdateDTO`: entradas y salida.
- `from models.item_model import Item`: se construye en `create`.
- `from repositories.unit_of_work import UnitOfWork`: solo para tipar.

**2. La clase `ItemService`.** Sin clase padre. Quién la va a llamar: `routes/item_routes.py` (sección 11). Se escribe un método por paso (pasos 3 a 8), en este orden.

**3. Constructor `__init__`.**

| Parámetros | Devuelve |
|---|---|
| `self`, `uow_factory: Callable[[], UnitOfWork]` | `None` |

(`Callable[[], UnitOfWork]` es solo la anotación: "una función sin parámetros que devuelve un `UnitOfWork`".)

Escríbelo así:

1. Una sola línea: `self._uow_factory = uow_factory`.
2. **No ejecutes** `uow_factory()` aquí: se ejecuta dentro de cada método.

Sin `self` en la firma falla al crear el servicio con `TypeError: ... takes 1 positional argument but 2 were given`.

**4. Método `get_all`.** Es el más simple: se escribe primero.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self` | `list[ItemDTO]` | nada (sin filas devuelve una lista vacía) |

Llamadas nuevas:

| Llamada | Argumentos | Devuelve |
|---|---|---|
| `self._uow_factory()` | ninguno | Un `UnitOfWork` nuevo (todavía sin sesión) |
| `ItemDTO.model_validate(objeto)` | Un objeto ORM `Item` (funciona porque `ItemDTO` activa `from_attributes`, sección 5) | Un `ItemDTO` |

Escríbelo en este orden:

1. Abre `with self._uow_factory() as uow:`. Todo lo que sigue va **dentro** del `with` (con sangría).
2. `items = uow.items.get_all()`.
3. **Devuelve** una lista por comprensión que convierte cada elemento: `[ItemDTO.model_validate(item) for item in items]`. La conversión va dentro del `with`; el `return` también.
4. No hay `commit`: solo lee.

**5. Método `get_by_id`.** Reutiliza lo mismo que `get_all` para un solo objeto.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `item_id: int` | `ItemDTO` | `NotFoundError` (la lanza el repositorio y **no se captura aquí**: sube hasta las rutas, que la convierten en 404) |

Escríbelo en este orden:

1. Abre el `with` igual que en el paso 4.
2. `item = uow.items.get_by_id(item_id)`.
3. **Devuelve** `ItemDTO.model_validate(item)`.

**6. Método `create`.**

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `data: ItemCreateDTO` | `ItemDTO` | `ConflictError` (la lanza el repositorio si hay un valor duplicado en una columna `unique`) |

Llamadas nuevas:

| Llamada | Argumentos | Devuelve |
|---|---|---|
| `data.model_dump()` | ninguno | Un `dict` con **todos** los campos del DTO (`{"name": ..., "price": ...}`) |
| `Item(**diccionario)` | El `dict` desempaquetado con `**` (cada clave pasa como argumento por nombre) | Un objeto `Item` nuevo, todavía sin `id` |
| `uow.items.create(entidad)` | El objeto `Item` | El mismo objeto, ya con `id` (sección 8, Archivo 1, paso 7) |
| `uow.commit()` | ninguno | `None`. Confirma la transacción |

Aclaración sobre `**`: `Item(**{"name": "Mesa", "price": 5})` equivale exactamente a `Item(name="Mesa", price=5)`. Sin los dos asteriscos, `Item(diccionario)` falla con `TypeError: ... takes 1 positional argument but 2 were given`.

Escríbelo en este orden:

1. Abre el `with`.
2. `datos = data.model_dump()`.
3. `item = Item(**datos)`.
4. `guardado = uow.items.create(item)` (aquí se ejecuta el `INSERT` y se asigna el `id`).
5. `uow.commit()`. Sin esta línea el cambio se descarta al salir del `with` y no hay ningún error que avise.
6. **Devuelve** `ItemDTO.model_validate(guardado)`, todavía dentro del `with`.

**7. Método `update`.**

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `item_id: int`, `data: ItemUpdateDTO` | `ItemDTO` | `NotFoundError`, `ConflictError` |

Llamada nueva:

| Llamada | Argumentos | Devuelve |
|---|---|---|
| `data.model_dump(exclude_unset=True, exclude_none=True)` | Dos argumentos **por nombre** | Un `dict` solo con los campos que el cliente envió **y** que no son `None`. Con `ItemUpdateDTO` creado solo con `name="x"`, devuelve `{"name": "x"}`; `price` no aparece |

Por qué los dos: `exclude_unset=True` deja fuera lo que el cliente no envió (actualización parcial); `exclude_none=True` deja fuera un `null` explícito, que de otro modo intentaría guardar `None` en una columna obligatoria. Si un campo falta en el `dict`, el repositorio no lo toca (sección 8, Archivo 1, paso 8).

Escríbelo en este orden:

1. Abre el `with`.
2. `cambios = data.model_dump(exclude_unset=True, exclude_none=True)`.
3. `item = uow.items.update(item_id, cambios)` (segundo argumento: el `dict`, **no** `**cambios`).
4. `uow.commit()`.
5. **Devuelve** `ItemDTO.model_validate(item)`.

**8. Método `delete`.**

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `item_id: int` | `None` | `NotFoundError`, `ConflictError` (el ítem está referenciado por una línea de documento) |

Escríbelo en este orden:

1. Abre el `with`.
2. `uow.items.delete(item_id)`.
3. `uow.commit()`.
4. No hay `return`.

---

### Archivo 2: `services/user_service.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Biblioteca estándar:

- `from collections.abc import Callable`

Módulos propios:

- `from dtos.user_dto import UserCreateDTO, UserDTO, UserUpdateDTO`
- `from models.user_model import User`
- `from repositories.unit_of_work import UnitOfWork`
- `from services.protocols import PasswordHasher`: solo para tipar. El servicio **no** importa `werkzeug`.

**2. La clase `UserService`.** Quién la llama: `routes/user_routes.py` (sección 11). Cinco métodos con las mismas formas que `ItemService`; solo se explican las diferencias. **Nunca emite tokens** (eso es de `AuthenticationService`, Archivo 3).

**3. Constructor `__init__`.**

| Parámetros | Devuelve |
|---|---|
| `self`, `uow_factory: Callable[[], UnitOfWork]`, `hasher: PasswordHasher` | `None` |

Escríbelo así:

1. `self._uow_factory = uow_factory`.
2. `self._hasher = hasher`.

**4. Método `get_all`.** `list[UserDTO]`. Mismos pasos que `ItemService.get_all` (paso 4 del Archivo 1), cambiando `uow.items` por `uow.users` y `ItemDTO` por `UserDTO`:

1. Abre `with self._uow_factory() as uow:`.
2. `usuarios = uow.users.get_all()`.
3. Devuelve `[UserDTO.model_validate(user) for user in usuarios]`.

**5. Método `get_by_id(self, user_id: int) -> UserDTO`.** Mismos pasos que `ItemService.get_by_id` (paso 5 del Archivo 1):

1. Abre el `with`.
2. `user = uow.users.get_by_id(user_id)`.
3. Devuelve `UserDTO.model_validate(user)`. `UserDTO` no tiene `password`: el hash nunca sale.

**6. Método `create(self, data: UserCreateDTO) -> UserDTO`.** Lanza `ConflictError` si el `username` ya existe.

Llamada nueva: `self._hasher.hash(texto)` → `str` con el hash (protocolo de la sección 6; la implementación es `WerkzeugPasswordHasher`, sección 7).

Escríbelo en este orden:

1. Abre el `with`.
2. `hash_guardado = self._hasher.hash(data.password)`.
3. `user = User(username=data.username, password=hash_guardado)`. **No pases `role`:** el modelo ya lo fija en `"user"` por su `default` (sección 4). El rol lo decide siempre el servidor, nunca el cliente.
4. `guardado = uow.users.create(user)`.
5. `uow.commit()`.
6. Devuelve `UserDTO.model_validate(guardado)`.

**7. Método `update(self, user_id: int, data: UserUpdateDTO) -> UserDTO`.** Lanza `NotFoundError` y `ConflictError`.

Escríbelo en este orden:

1. Abre el `with`.
2. `cambios = data.model_dump(exclude_unset=True, exclude_none=True)` (misma explicación que en `ItemService.update`, paso 7 del Archivo 1).
3. **Si `"password"` está en `cambios`** (`if "password" in cambios:`), reemplaza su valor por el hash: `cambios["password"] = self._hasher.hash(cambios["password"])`. Sin este paso, la contraseña se guardaría en texto plano y el `login` dejaría de funcionar para ese usuario.
4. `user = uow.users.update(user_id, cambios)`.
5. `uow.commit()`.
6. Devuelve `UserDTO.model_validate(user)`.

**8. Método `delete(self, user_id: int) -> None`.** Igual que `ItemService.delete` (paso 8 del Archivo 1) con `uow.users.delete(user_id)`. Lanza `ConflictError` si el usuario tiene refresh tokens o documentos (las FK lo impiden).

---

### Archivo 3: `services/authentication_service.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Biblioteca estándar:

- `from collections.abc import Callable`
- `from datetime import datetime, timezone`: para convertir el `exp` del token en una fecha con zona horaria.

Módulos propios:

- `from dtos.user_dto import UserLoginDTO`
- `from dtos.auth_dto import RefreshTokenDTO, TokenDTO`
- `from exceptions import InvalidCredentialsError, InvalidTokenError, NotFoundError`: las tres se escriben en `exceptions.py` (sección 2, paso 3). `InvalidCredentialsError` la lanza `login`; `InvalidTokenError`, `logout` y `refresh`; `NotFoundError` la lanza el repositorio y aquí se captura.
- `from models.refresh_token_model import RefreshToken`
- `from repositories.unit_of_work import UnitOfWork`
- `from services.protocols import PasswordHasher, TokenSigner, TokenVerifier`

**2. La clase `AuthenticationService`.** Quién la llama: `routes/authentication_routes.py` (sección 11). Cinco piezas, en este orden de aprendizaje: constructor, `_issue_tokens` (la usan `login` y `refresh`), `login`, `logout` y `refresh` (la más compleja, reutiliza todo lo anterior).

**3. Constructor `__init__`.**

| Parámetro | Tipo | Qué es |
|---|---|---|
| `uow_factory` | `Callable[[], UnitOfWork]` | Fábrica de transacciones |
| `hasher` | `PasswordHasher` | Verifica contraseñas |
| `access_signer` | `TokenSigner` | Firma access tokens |
| `refresh_signer` | `TokenSigner` | Firma refresh tokens |
| `refresh_verifier` | `TokenVerifier` | Verifica refresh tokens (el `JwtVerifier` con `TokenType.REFRESH`) |

Devuelve `None`. Guarda cada parámetro en un atributo con `_` delante (`self._uow_factory`, `self._hasher`, `self._access_signer`, `self._refresh_signer`, `self._refresh_verifier`), uno por línea. El orden de los parámetros debe ser exactamente este: es el orden en que lo llamará `app.py` (Archivo 5).

**4. Método privado `_issue_tokens`.** El guion bajo inicial indica "uso interno de la clase".

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `uow: UnitOfWork`, `user_id: int`, `role: str` | `TokenDTO` | `ConflictError` (solo si el `jti` se repitiera) |

Por qué recibe `uow`: así el token se guarda en **la misma transacción** que el resto del caso de uso. Quien lo llama (`login` o `refresh`) es quien hace el `commit`.

Llamadas nuevas:

| Llamada | Argumentos | Devuelve |
|---|---|---|
| `self._access_signer.encode(payload)` | Un `dict` con los datos propios del token | El JWT como `str` |
| `self._refresh_verifier.decode(token)` | El refresh token como `str` | Un `dict` con los claims, entre ellos `jti` (`str`) y `exp` (`int`, segundos desde 1970) |
| `datetime.fromtimestamp(segundos, tz=timezone.utc)` | `segundos` posicional; `tz=` **por nombre** | Un `datetime` con zona UTC. Sin `tz=` quedaría sin zona horaria y la columna `expires_at` (`DateTime(timezone=True)`) lo rechazaría o lo interpretaría mal |

Escríbelo en este orden:

1. `access_token = self._access_signer.encode({"sub": str(user_id), "role": role})`. **`sub` debe ser `str`:** PyJWT rechaza un número al verificar (por eso `str(user_id)`).
2. `refresh_token = self._refresh_signer.encode({"sub": str(user_id)})`. El refresh token no lleva `role`: así un cambio de rol no queda congelado en un token de 7 días.
3. `claims = self._refresh_verifier.decode(refresh_token)`. Se decodifica el token recién firmado solo para leer su `jti` y su `exp`, que `encode` agregó dentro.
4. `expira = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)`.
5. `registro = RefreshToken(jti=claims["jti"], user_id=user_id, expires_at=expira)`. Solo se guarda el `jti`, nunca el token.
6. `uow.refresh_tokens.create(registro)`.
7. **Devuelve** `TokenDTO(access_token=access_token, refresh_token=refresh_token)`. `token_type` no se pasa: el DTO ya trae `"Bearer"` por defecto (sección 5).

Este método no hace `commit`.

**5. Método `login`.**

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `data: UserLoginDTO` | `TokenDTO` | `InvalidCredentialsError` |

Escríbelo en este orden:

1. Abre `with self._uow_factory() as uow:`.
2. Abre un `try:` y, dentro, `user = uow.users.get_by_username(data.username)`.
3. `except NotFoundError:` y, dentro, `raise InvalidCredentialsError()`. El repositorio solo informa "no existe"; **este servicio** decide que eso significa "credenciales inválidas".
4. Fuera del `try/except`: `if not self._hasher.verify(data.password, user.password):` y, dentro, `raise InvalidCredentialsError()`. Orden de argumentos de `verify`: primero la contraseña en texto plano, luego el hash guardado (el protocolo de la sección 6; la inversión que viste en la sección 7 ocurre dentro de la implementación, no aquí).
5. `tokens = self._issue_tokens(uow, user.id, user.role)`.
6. `uow.commit()`: guarda el `jti` del refresh token.
7. **Devuelve** `tokens`.

Los pasos 3 y 4 lanzan **la misma** excepción con el mismo mensaje genérico: quien ataca no puede saber si falló el usuario o la contraseña.

**6. Método `logout`.**

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `data: RefreshTokenDTO` | `None` | `InvalidTokenError` (token malformado, vencido o de otro tipo) |

Primero entiende el esquema: el método tiene **dos partes**. La primera (paso 1) no usa la base de datos y va **fuera** del `with`. La segunda (pasos 2 a 7) va **dentro** del `with`, con una sangría más.

```
método logout
│
├─ Parte A (sin base de datos, sin sangría extra)
│     1. claims = decodificar el token
│
└─ Parte B (dentro del with)
      2. abrir el with
      │    3. try:  buscar el token guardado
      │    4. except NotFoundError:  return        ← sale del método sin hacer nada
      │    5. marcar el token como revocado       ← solo se llega si el try funcionó
      │    6. commit
      │    7. (sin return)
```

Escríbelo en este orden, una acción por paso:

1. **Parte A.** Escribe `claims = self._refresh_verifier.decode(data.refresh_token)`. Va **antes** del `with` y sin sangría extra: no necesita la base. Si el token es inválido, `decode` lanza `InvalidTokenError` y el método termina aquí (el `with` ni se abre).
2. **Parte B.** Abre `with self._uow_factory() as uow:`. Los pasos 3 a 6 van **dentro** (con sangría).
3. Dentro del `with`, escribe `try:` y, con una sangría más, **una sola** línea: `guardado = uow.refresh_tokens.get_by_jti(claims["jti"])`. (`claims["jti"]` es el id del token que leíste en el paso 1.)
4. Debajo del `try`, al **mismo nivel que el `try`**, escribe `except NotFoundError:` y, con una sangría más, **una sola** línea: `return` (sin valor). Significa "no había nada que revocar": un `jti` desconocido no es un error y `logout` es **idempotente** (repetirlo no cambia nada). Este `return` sale del método; los pasos 5 y 6 no se ejecutan.
5. Debajo del `except`, al **mismo nivel que el `try`** (no dentro de él): `uow.refresh_tokens.update(guardado.id, {"revoked": True})`. Aquí `guardado` ya existe porque, si no hubiera existido, el paso 4 habría salido del método. El segundo argumento es un `dict` entre llaves.
6. En la línea siguiente, mismo nivel: `uow.commit()`. Sin esta línea la revocación se descarta al salir del `with` y no hay error que avise.
7. No escribas `return` al final: el método devuelve `None`.

Errores de orden típicos: poner el paso 1 dentro del `with` (funciona, pero abre una transacción inútil); poner el paso 5 **dentro** del `try` (si `update` lanzara `NotFoundError` se confundiría con el caso "no existe"); olvidar el `return` del paso 4 (entonces `guardado` no existe y falla con `UnboundLocalError`).

**7. Método `refresh` (rotación).** Cada refresh token sirve **una sola vez**: al usarlo se revoca y se entrega un par nuevo.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `data: RefreshTokenDTO` | `TokenDTO` | `InvalidTokenError` |

**Antes de escribirlo, entiende un punto:** el paso 4 hace **dos cosas seguidas** y luego lanza un error. Es lo único raro del método.

- **Qué es "reutilización":** el token ya estaba revocado, es decir, alguien lo usó antes. Si ahora llega otra vez, se asume que fue robado.
- **Qué hay que hacer entonces:** (a) revocar **todos** los tokens de ese usuario y (b) responder con error 401.
- **El problema:** el error se lanza con `raise`, y en cuanto una excepción sale del `with`, `UnitOfWork.__exit__` hace `rollback` y **deshace todo lo pendiente**. Si revocas y lanzas el error directamente, la revocación se deshace y el robo no se castiga.
- **La solución:** entre la revocación y el `raise` va un `uow.commit()`. El `commit` guarda la revocación **antes** de que el `raise` active el `rollback`; el `rollback` ya no tiene nada que deshacer.

| Orden de las 3 líneas del paso 4 | Qué queda en la base |
|---|---|
| revocar → `raise` (sin `commit`) | **Nada**: el `rollback` deshizo la revocación |
| revocar → `commit` → `raise` | **Todos los tokens revocados**: correcto |

Esquema del método (cada línea numerada es un paso):

```
método refresh
│
├─ 1. claims = decodificar el token                      (fuera del with)
│
└─ with (paso 2)
     ├─ 3. buscar el token guardado
     │      └─ si no existe → raise InvalidTokenError
     ├─ 4. ¿el token ya estaba revocado?
     │      └─ sí → 4.1 revocar todos del user
     │              4.2 commit
     │              4.3 raise InvalidTokenError          ← fin: no sigue
     ├─ 5. buscar al user
     │      └─ si no existe → raise InvalidTokenError
     ├─ 6. revocar este token
     ├─ 7. emitir el par nuevo
     ├─ 8. commit
     └─ 9. devolver el par nuevo
```

Escríbelo en este orden, una acción por paso:

1. **Parte A (fuera del `with`).** `claims = self._refresh_verifier.decode(data.refresh_token)`. Si el token es inválido, lanza `InvalidTokenError` y el método termina.
2. Abre `with self._uow_factory() as uow:`. Los pasos 3 a 9 van **dentro**.
3. **Buscar el token guardado:**
   1. Escribe `try:` y, con una sangría más, `guardado = uow.refresh_tokens.get_by_jti(claims["jti"])`.
   2. Al mismo nivel que el `try`: `except NotFoundError:`.
   3. Dentro del `except`: `raise InvalidTokenError()`. Token firmado por nosotros pero que no está en la base: se rechaza.
4. **Detectar la reutilización.**
   Escribe `if guardado.revoked:`. Las tres líneas siguientes van **dentro del `if`** (una sangría más), una debajo de otra y en este orden:
   1. `uow.refresh_tokens.revoke_all_for_user(guardado.user_id)`: revoca todos los tokens del usuario.
   2. `uow.commit()`. Guarda esa revocación. **Debe ir justo antes del 4.3**, por la razón explicada arriba.
   3. `raise InvalidTokenError()`. Termina el método: los pasos 5 a 9 no se ejecutan en este caso.

   Si el token **no** estaba revocado, el `if` no se cumple y el método continúa en el paso 5 (sin sangría extra).
5. **Buscar al usuario:**
   1. Escribe `try:` y, con una sangría más, `user = uow.users.get_by_id(guardado.user_id)`.
   2. Al mismo nivel que el `try`: `except NotFoundError:`.
   3. Dentro del `except`: `raise InvalidTokenError()`.
6. **Revocar este token** (ya se usó): `uow.refresh_tokens.update(guardado.id, {"revoked": True})`. Va al mismo nivel que el `with` interno, no dentro de ningún `try` ni `if`.
7. **Emitir el par nuevo:** `tokens = self._issue_tokens(uow, user.id, user.role)`. Usa el rol **actual** del usuario, así un cambio de rol se aplica al renovar.
8. `uow.commit()`: confirma a la vez la revocación del paso 6 y el token nuevo del paso 7.
9. **Devuelve** `tokens`.

---

### Archivo 4: `services/document_service.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Biblioteca estándar:

- `from collections.abc import Callable`

Módulos propios:

- `from dtos.document_dto import DocumentCreateDTO, DocumentDTO`
- `from exceptions import NotFoundError`: se lanza en `get_by_id`.
- `from models.document_line_model import DocumentLine`
- `from models.document_model import Document`
- `from repositories.unit_of_work import UnitOfWork`

(`Decimal` no hace falta importarlo: los precios y montos ya son `Decimal` porque las columnas son `Numeric`.)

**2. La clase `DocumentService`.** Quién la llama: `routes/document_routes.py` (sección 11). Los documentos son **inmutables a propósito**: no hay `update` ni `delete`. Piezas, en orden de aprendizaje: constructor, tres lecturas y, al final, `create`.

**3. Constructor `__init__(self, uow_factory: Callable[[], UnitOfWork]) -> None`.** Una línea: `self._uow_factory = uow_factory`.

**4. Método `get_all(self) -> list[DocumentDTO]`.** Mismos pasos que `ItemService.get_all`: abre el `with`, `documentos = uow.documents.get_all()`, devuelve `[DocumentDTO.model_validate(d) for d in documentos]`. Las líneas llegan cargadas porque `DocumentRepository.load_options` usa `selectinload` (sección 8, Archivo 5).

**5. Método `get_all_by_user_id(self, user_id: int) -> list[DocumentDTO]`.** Igual que el anterior pero con `uow.documents.get_by_user_id(user_id)`. Una lista vacía es válido (no lanza error).

**6. Método `get_by_id`.**

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `document_id: int`, `user_id: int \| None = None` | `DocumentDTO` | `NotFoundError` |

`user_id: int | None = None` significa: es opcional; si no se pasa, vale `None`.

Escríbelo en este orden:

1. Abre el `with`.
2. `documento = uow.documents.get_by_id(document_id)`.
3. `if user_id is not None and documento.user_id != user_id:` y, dentro, `raise NotFoundError()`. **404 y no 403**: así no se revela que el documento existe a quien no es su dueño.
4. **Devuelve** `DocumentDTO.model_validate(documento)`.

`user_id=None` omite la comprobación (lo usa el administrador). El servicio **no conoce roles**: la ruta (sección 11) decide qué `user_id` pasar.

**7. Método `create`.** El más largo; reutiliza lo aprendido. **Una sola transacción:** si algo falla (por ejemplo un ítem inexistente), no se guarda nada.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self`, `user_id: int`, `data: DocumentCreateDTO` | `DocumentDTO` | `NotFoundError` (un `item_id` no existe), `ConflictError` |

El `user_id` llega como argumento aparte porque **sale del token**, nunca del body (el DTO de entrada no lo tiene).

Llamada nueva:

| Llamada | Argumentos | Devuelve |
|---|---|---|
| `sum(generador)` | Una secuencia de `Decimal` | Su suma como `Decimal` (empieza en `0` entero, que se puede sumar con `Decimal`). Con la lista vacía devolvería `int` `0`, pero el DTO exige `min_length=1` |

Escríbelo en este orden:

1. Abre el `with`.
2. `lineas = []` (una lista vacía).
3. Un `for linea_dto in data.document_lines:`. Dentro del `for`, en este orden:
   1. `item = uow.items.get_by_id(linea_dto.item_id)`: si no existe, lanza `NotFoundError` y todo se descarta.
   2. `precio = item.price`: es la **copia** (*snapshot*) del precio de hoy; si el ítem cambia de precio mañana, esta línea no cambia.
   3. `monto = precio * linea_dto.quantity`.
   4. `linea = DocumentLine(item_id=linea_dto.item_id, quantity=linea_dto.quantity, price=precio, amount=monto)`. **No pases `document_id`:** SQLAlchemy lo asigna solo cuando la línea se agrega a `document_lines` del documento (paso 5).
   5. `lineas.append(linea)`.
4. Fuera del `for`: `total = sum(linea.amount for linea in lineas)`.
5. `documento = Document(number=data.number, created_date=data.created_date, description=data.description, total_amount=total, user_id=user_id, document_lines=lineas)`.
6. `guardado = uow.documents.create(documento)`: el `flush` inserta el documento y, en cascada, sus líneas.
7. `uow.commit()`.
8. **Devuelve** `DocumentDTO.model_validate(guardado)`, dentro del `with` (las líneas ya están en memoria porque las acabas de crear).

---

### Archivo 5: `app.py` (ya existe; se amplía)

Solo se instancian los servicios; todavía nada los usa. Va **dentro** de `if __name__ == "__main__":` (4 espacios), no en el margen izquierdo.

**1. Agrega estos imports** (los que ya estén, no los repitas):

- `from services.user_service import UserService`
- `from services.authentication_service import AuthenticationService`
- `from services.document_service import DocumentService`
- `from services.item_service import ItemService`

**2. Debajo de `uow_factory`** (sección 8) y **encima de `app.run(...)`**, crea estas variables, en este orden:

| Variable | Se crea con |
|---|---|
| `item_service` | `ItemService(uow_factory)` |
| `user_service` | `UserService(uow_factory, hasher)` |
| `authentication_service` | `AuthenticationService(uow_factory, hasher, access_signer, refresh_signer, refresh_verifier)` (cinco argumentos, en ese orden) |
| `document_service` | `DocumentService(uow_factory)` |

---

### Validaciones de esta sección

#### General

**Cómo se prueba cada paso (patrón común de `check_services.py`).** Se crea en el Archivo 1, y desde el Archivo 2 solo se le agregan líneas. Todo lo que sigue va al principio del script, de arriba hacia abajo:

1. **Imports:** `import os`, `from decimal import Decimal`, `from functools import partial`, `from dotenv import load_dotenv`, `from infrastructure.db import create_db_engine, create_session_factory` y `from repositories.unit_of_work import UnitOfWork`.
2. `load_dotenv()`.
3. `engine = create_db_engine(os.getenv("DATABASE_URL"))`.
4. `session_factory = create_session_factory(engine)`.
5. `uow_factory = partial(UnitOfWork, session_factory)`.

Cada paso de métodos indica qué línea agregar y qué debe imprimir. Ejecuta con `python check_services.py` desde la raíz con el `.venv` activo.

#### Archivo 1: `services/item_service.py`

_Paso: 3. Constructor `__init__`_

**Verificación:** agrega a `check_services.py` el import `from services.item_service import ItemService` y la línea `item_service = ItemService(uow_factory)`. Ejecuta: no imprime nada y no da error.

_Paso: 4. Método `get_all`_

**Verificación:** agrega `print(item_service.get_all())`. Debe imprimir `[]`.

_Paso: 5. Método `get_by_id`_

**Verificación:** agrega, envuelta en `try/except`, `item_service.get_by_id(999999)` que imprima `NotFoundError` en el `except`. (Importa `NotFoundError` desde `exceptions`.) Debe imprimir `NotFoundError`.

_Paso: 6. Método `create`_

**Verificación:** agrega `from dtos.item_dto import ItemCreateDTO, ItemUpdateDTO` y:

1. `creado = item_service.create(ItemCreateDTO(name="svc-item", price=Decimal("10.50")))`.
2. `print(type(creado).__name__, creado.name, creado.id is not None)`.

Debe imprimir `ItemDTO svc-item True`. Guarda `item_id = creado.id`.

_Paso: 7. Método `update`_

**Verificación:** `actualizado = item_service.update(item_id, ItemUpdateDTO(name="svc-renamed"))` e imprime `actualizado.name` y `actualizado.price`. Debe imprimir `svc-renamed 10.50` (el precio no cambió porque no se envió).

_Paso: 8. Método `delete`_

**Verificación:** `item_service.delete(item_id)`; después, `item_service.get_by_id(item_id)` dentro de `try/except NotFoundError` debe imprimir `NotFoundError`. (Más abajo necesitarás ítems para las pruebas del Archivo 4; los crearás de nuevo allí.)

#### Archivo 2: `services/user_service.py`

_Paso: 3. Constructor `__init__`_

**Verificación:** agrega a `check_services.py`: `from services.user_service import UserService`, `from infrastructure.password_hasher import WerkzeugPasswordHasher` y `user_service = UserService(uow_factory, WerkzeugPasswordHasher())`. No imprime nada ni da error. (En la aplicación real, el `hasher` lo crea `app.py`.)

_Paso: 4. Método `get_all`_

**Verificación:** `print(user_service.get_all())` imprime `[]`.

_Paso: 5. Método `get_by_id_

**Verificación:** `user_service.get_by_id(999999)` dentro de `try/except NotFoundError` imprime `NotFoundError`.

_Paso: 6. Método `create_

**Verificación:**

1. `creado = user_service.create(UserCreateDTO(username="svc-user", password="secreto123"))` (importa `UserCreateDTO` y `UserUpdateDTO` desde `dtos.user_dto`).
2. `print(creado.username, creado.role)` imprime `svc-user user`.
3. En `psql`: `SELECT password FROM "user" WHERE username = 'svc-user';` debe mostrar un texto que empieza por `scrypt:`, **no** `secreto123`.
4. Repite el `create` con el mismo `username` dentro de `try/except ConflictError`: imprime `ConflictError`. Guarda `user_id = creado.id`.

_Paso: 7. Método `update_

**Verificación:** `user_service.update(user_id, UserUpdateDTO(password="nuevaclave123"))`. En `psql`, el `password` del usuario debe ser **otro** texto que empieza por `scrypt:` (distinto del que viste en el paso 6).

_Paso: 8. Método `delete_

**Verificación:** se hace en la limpieza final del Archivo 4 (necesitas el usuario para las pruebas siguientes). **No lo borres todavía.**

#### Archivo 3: `services/authentication_service.py`

_Paso: 3. Constructor `__init__`_

**Verificación:** agrega a `check_services.py` el import de `AuthenticationService` y deja pendiente crear el objeto: necesita firmantes y verificadores que se construyen en `app.py`. Para las pruebas, **crea las piezas en el script** (las variables de la sección 7 viven dentro del `if` de `app.py` y no se pueden importar): `from app import read_key, get_int_env, JWT_ISSUER, JWT_AUDIENCE` (esas sí están fuera del `if`), `from infrastructure.jwt_provider import JwtSigner, JwtVerifier`, `from infrastructure.password_hasher import WerkzeugPasswordHasher`, `from token_type import TokenType` y `from datetime import timedelta`. Luego crea, en este orden: `hasher = WerkzeugPasswordHasher()`, `private_key = read_key("JWT_PRIVATE_KEY_PATH")`, `public_key = read_key("JWT_PUBLIC_KEY_PATH")`, `access_signer`, `refresh_signer` y `refresh_verifier` con los mismos argumentos de la sección 7 (`JwtSigner(private_key, JWT_ISSUER, JWT_AUDIENCE, TokenType.ACCESS, timedelta(minutes=15))`, etc.), y `auth_service = AuthenticationService(uow_factory, hasher, access_signer, refresh_signer, refresh_verifier)`. No imprime nada ni da error. (`read_key` necesita que el script haya llamado antes a `load_dotenv()`.)

_Paso: 4. Método privado `_issue_tokens`_

**Verificación:** todavía no se prueba solo: lo ejercita `login` en el paso siguiente.

_Paso: 5. Método `login`_

**Verificación:** agrega `from dtos.user_dto import UserLoginDTO` y:

1. `tokens = auth_service.login(UserLoginDTO(username="svc-user", password="nuevaclave123"))` (la contraseña que dejó el `update` del Archivo 2).
2. `print(type(tokens).__name__, tokens.token_type, len(tokens.access_token) > 20)` imprime `TokenDTO Bearer True`.
3. Contraseña incorrecta (`"mala"`) y usuario inexistente (`"nadie"`), cada uno dentro de `try/except InvalidCredentialsError` (importa la excepción desde `exceptions`): ambos imprimen `InvalidCredentialsError`.
4. En `psql`: `SELECT jti, revoked FROM refresh_token;` debe mostrar una fila con `revoked = f`.

_Paso: 6. Método `logout`_

**Verificación:**

1. Con el `tokens` de la verificación anterior: `auth_service.logout(RefreshTokenDTO(refresh_token=tokens.refresh_token))` (importa `RefreshTokenDTO` desde `dtos.auth_dto`). No imprime nada.
2. En `psql`: `SELECT jti, revoked FROM refresh_token;` debe mostrar `revoked = t`.
3. Repite el `logout`: tampoco imprime nada ni da error.
4. `auth_service.logout(RefreshTokenDTO(refresh_token="abc"))` dentro de `try/except InvalidTokenError` imprime `InvalidTokenError`.

_Paso: 7. Método `refresh`_

**Verificación:**

1. `t1 = auth_service.login(UserLoginDTO(username="svc-user", password="nuevaclave123"))`.
2. `t2 = auth_service.refresh(RefreshTokenDTO(refresh_token=t1.refresh_token))` e imprime `t2.refresh_token != t1.refresh_token`: debe imprimir `True`.
3. Repite `auth_service.refresh(RefreshTokenDTO(refresh_token=t1.refresh_token))` dentro de `try/except InvalidTokenError`: imprime `InvalidTokenError` (reutilización).
4. Ahora el **token nuevo** también debe estar revocado: `auth_service.refresh(RefreshTokenDTO(refresh_token=t2.refresh_token))` dentro de `try/except InvalidTokenError` imprime `InvalidTokenError`.
5. En `psql`: `SELECT count(*) FROM refresh_token WHERE revoked = false;` debe devolver `0`.

#### Archivo 4: `services/document_service.py`

_Paso: 7. Método `create`_

**Verificación** (agrega los imports `from services.document_service import DocumentService`, `from dtos.document_dto import DocumentCreateDTO`, `from dtos.document_line_dto import DocumentLineCreateDTO` y `from datetime import datetime, timezone`):

1. Crea dos ítems con `item_service.create`: `ItemCreateDTO(name="svc-a", price=Decimal("10.50"))` y `ItemCreateDTO(name="svc-b", price=Decimal("5.00"))`. Guarda `a_id` y `b_id`.
2. `document_service = DocumentService(uow_factory)`.
3. `doc = document_service.create(user_id, DocumentCreateDTO(number="D-001", created_date=datetime.now(timezone.utc), description="prueba", document_lines=[DocumentLineCreateDTO(item_id=a_id, quantity=2), DocumentLineCreateDTO(item_id=b_id, quantity=1)]))`.
4. Imprime `doc.total_amount == Decimal("26.00")`, `len(doc.document_lines)` y `doc.user_id == user_id`: imprime `True`, `2`, `True`.
5. Imprime `[l.price for l in doc.document_lines] == [Decimal("10.50"), Decimal("5.00")]`: `True`.
6. Un `create` con `item_id=999999` dentro de `try/except NotFoundError` imprime `NotFoundError`. Después, `len(document_service.get_all())` sigue valiendo `1` (no se guardó nada a medias).
7. `document_service.get_by_id(doc.id, user_id=user_id).id == doc.id` → `True`.
8. `document_service.get_by_id(doc.id, user_id=user_id + 1000)` dentro de `try/except NotFoundError` → imprime `NotFoundError`.
9. `document_service.get_by_id(doc.id).id == doc.id` (sin `user_id`, como administrador) → `True`.
10. `len(document_service.get_all_by_user_id(user_id))` → `1`; con `user_id + 1000` → `0`.
11. **Prueba del problema N+1** (confirma que `DocumentRepository.load_options` hace su trabajo). Agrega el import `from sqlalchemy import event`.
    1. Crea un segundo documento con `document_service.create(user_id, DocumentCreateDTO(number="D-002", created_date=datetime.now(timezone.utc), description="n+1", document_lines=[DocumentLineCreateDTO(item_id=a_id, quantity=1)]))`. Ahora hay **2 padres** con líneas.
    2. Crea la lista `consultas = []`.
    3. Define una función `contar(*args)` que haga `consultas.append(1)`; la lista cuenta cuántas veces se ejecuta una sentencia SQL.
    4. Regístrala con `event.listen(engine, "before_cursor_execute", contar)`. El evento `before_cursor_execute` se dispara antes de **cada** sentencia SQL que el engine envía a la base; `contar` recibe varios argumentos y los ignora (por eso lleva `*args`).
    5. Vacía la lista: `consultas.clear()`.
    6. Ejecuta `documentos = document_service.get_all()`.
    7. Imprime `len(consultas)` → `2` (una consulta de documentos y **una sola** para las líneas de los dos, gracias a `selectinload`).
    8. Imprime `len(documentos)` → `2` y `[len(d.document_lines) for d in documentos]` → `[2, 1]` (el orden de las filas puede variar).
    9. **Para ver el problema real:** en el script, antes del paso 5, escribe `DocumentRepository.load_options = ()` (importa `DocumentRepository` desde `repositories.document_repository`); repite los pasos 5 a 7. Ahora `len(consultas)` imprime `3` (1 + una por cada documento) **y la lista sigue saliendo correcta**: así de silencioso es el N+1. Con 100 documentos serían 101.
    10. **Restaura** el valor original (borra esa línea o reinicia el script) para no dejar el repositorio sin carga anticipada en las pruebas siguientes.

_Paso: 7. Método `create`_

**Limpieza al terminar la sección** (por `psql`, en este orden por las FK; en `uow.documents` no hay `delete` a propósito): `DELETE FROM document_line;`, `DELETE FROM document;`, `DELETE FROM refresh_token;`, `DELETE FROM item;`, `DELETE FROM "user";`. Luego borra `check_services.py` o agrégalo al `.gitignore`.

#### Archivo 5: `app.py` (ya existe; se amplía)

_Paso: 2. Debajo de `uow_factory`**_

**Verificación:** `python app.py` arranca sin errores y `/health` responde `{"status":"ok"}`.

### Errores frecuentes de toda la sección

| Mensaje / síntoma | Archivo | Causa probable |
|---|---|---|
| `ModuleNotFoundError: No module named 'services'` | Cualquiera | Se ejecutó desde otra carpeta, o falta `services/__init__.py` |
| `TypeError: ... takes 1 positional argument but 2 were given` | Cualquiera | Falta `self` en la definición de un método |
| `AttributeError: 'NoneType' object has no attribute 'items'` | Cualquiera | Se usó `uow` fuera del `with`, o `UnitOfWork.__enter__` no devuelve `self` (sección 8) |
| El dato no queda guardado y no hay error | Cualquiera | Falta `uow.commit()` dentro del `with` |
| `ValidationError` o `DetachedInstanceError` al construir el DTO | Cualquiera | Se llamó a `model_validate` **después** de salir del `with`, o falta `selectinload` en el repositorio |
| `TypeError: ... argument after ** must be a mapping, not ItemCreateDTO` | `item_service.py` | Faltó `model_dump()` antes del `**` |
| `ConflictError` al crear un usuario | `user_service.py` | `username` repetido (comportamiento correcto) |
| La contraseña aparece en texto plano en `psql` | `user_service.py` | Se guardó `data.password` sin pasar por `self._hasher.hash(...)` (en `create` o en `update`) |
| El `login` de un usuario deja de funcionar tras el `update` | `user_service.py` | El `update` guardó la contraseña sin hashear |
| `InvalidTokenError` en `_issue_tokens` (al decodificar el refresh token recién firmado) o al usar un access token recién emitido | `authentication_service.py` | `sub` se firmó como número: falta `str(user_id)` (`encode` no se queja; `decode` sí) |
| `expires_at` guardado con una hora corrida | `authentication_service.py` | `fromtimestamp` sin `tz=timezone.utc` |
| Tras detectar reutilización los demás tokens siguen válidos | `authentication_service.py` | Falta `uow.commit()` antes del `raise` (el `rollback` de `__exit__` descartó la revocación) |
| `InvalidTokenError` en el `login` | `authentication_service.py` | Se pasó `access_verifier` donde va `refresh_verifier`, o `issuer`/`audience` distintos entre firmante y verificador |
| `ImportError: cannot import name 'InvalidCredentialsError' from 'exceptions'` | `authentication_service.py` | La clase no existe en `exceptions.py` o se escribió con otro nombre (sección 2, paso 3) |
| `ImportError: cannot import name 'access_signer' from 'app'` | `check_services.py` | Esas variables viven dentro del `if` de `app.py`: créalas en el script (ver Archivo 3, verificación) |
| `get_by_id` de otro usuario devuelve datos | `document_service.py` | Falta la comparación con `user_id` o la ruta pasó `user_id=None` a un usuario normal |
| `len(consultas)` da más de 2 al listar con relaciones anidadas | Servicios de cualquier entidad | El repositorio de esa entidad no define `load_options` con `selectinload` (N+1, sección 8); cada padre lanza su propia consulta |

---

## 10. Guard de autenticación/autorización (`routes/decorators.py`)

**Objetivo:** proteger rutas. Un *decorador* es una función que **envuelve** a otra para ejecutar algo antes (aquí: validar el token) y decidir si la función original se ejecuta o no.

**Antes de empezar:**

- Secciones 2, 6 y 7 terminadas: existen `roles.py`, `exceptions.py` (con `InvalidTokenError` y `AuthorizationError`), `services/protocols.py` y el `JwtVerifier`.
- Existe `routes/__init__.py` (aunque esté vacío).

**Qué vas a crear:** el archivo `routes/decorators.py`, con una clase `AuthenticationGuard`. La usará `app.py` (sección 12) para crear **un** guard y pasárselo a cada `register_*_routes` (sección 11), que lo usan como decorador.

**Tres ideas que necesitas para entender el código (léelas una vez):**

- **Qué es un decorador:** escribir `@guard.require_authentication` encima de una función es lo mismo que escribir, justo debajo, `funcion = guard.require_authentication(funcion)`: reemplaza la función por otra que hace una comprobación y, si todo va bien, llama a la original.
- **`wrapper(*args, **kwargs)`:** la función que reemplaza a la original. `*args` y `**kwargs` recogen cualquier argumento que Flask le pase (por ejemplo `item_id` de una URL `/items/<int:item_id>`) para reenviarlo tal cual a la función original.
- **`g` de Flask:** un objeto que existe **solo durante una petición**. El guard guarda ahí el contenido del token (`g.current_user`) para que la ruta lo lea y no tenga que decodificarlo otra vez.

**Referencias exactas**

| Símbolo | Se importa desde | Uso |
|---|---|---|
| `wraps` | `functools` | `@wraps(view)` dentro de cada decorador |
| `g` | `flask` | Objeto que vive durante un request; se guarda `g.current_user` |
| `request` | `flask` | `request.headers.get("Authorization", "")` |
| `InvalidTokenError`, `AuthorizationError` | `exceptions` | Se lanzan; el manejador de errores (sección 11) los convierte en 401 / 403 |
| `TokenVerifier` | `services.protocols` | Solo para tipar el verificador inyectado |
| `Role` | `roles` | Solo para tipar los parámetros de `require_role` |

**Reglas de la carpeta `routes/`** (aplican también a la sección 11): solo traduce HTTP ↔ servicios; no contiene lógica de negocio; puede importar de `services/`, `dtos/`, `exceptions.py` y `roles.py`; nunca de `repositories/`, `models/` ni `infrastructure/`.

---

### Archivo: `routes/decorators.py`

Crea el archivo vacío. Escribe, de arriba hacia abajo:

**1. Imports:**

Biblioteca estándar:

- `from functools import wraps`

Librerías externas:

- `from flask import g, request`

Módulos propios:

- `from exceptions import AuthorizationError, InvalidTokenError`
- `from roles import Role`
- `from services.protocols import TokenVerifier`

**2. La clase `AuthenticationGuard`.** Sin clase padre. Cuatro piezas, en orden de aprendizaje: constructor, `_authenticate` (la comprobación común), `require_authentication` (la usa) y `require_role` (la usa y agrega el rol).

**3. Constructor `__init__`.**

| Parámetros | Devuelve |
|---|---|
| `self`, `verifier: TokenVerifier` | `None` |

Una sola línea: `self._verifier = verifier`. Recibe **solo** el verificador de **access tokens**; si recibiera el de refresh, un refresh token serviría como access token.

**4. Método privado `_authenticate`.** Comprueba el header, decodifica el token y guarda el contenido en `g`.

| Parámetros | Devuelve | Lanza |
|---|---|---|
| `self` | `dict` (el contenido del token) | `InvalidTokenError` |

Llamadas nuevas:

| Llamada | Argumentos | Devuelve |
|---|---|---|
| `request.headers.get("Authorization", "")` | Nombre del header (posicional) y valor por defecto (posicional) | El texto del header, o `""` si no vino |
| `texto.split()` | ninguno | Lista de las palabras separadas por espacios. `"".split()` da `[]`; `"Bearer".split()` da `["Bearer"]`; `"Bearer abc"` da `["Bearer", "abc"]` |
| `self._verifier.decode(token)` | El token como `str` | `dict` con los claims; lanza `InvalidTokenError` si algo falla (sección 7) |

Escríbelo en este orden:

1. `cabecera = request.headers.get("Authorization", "")`.
2. `partes = cabecera.split()`.
3. `if len(partes) != 2 or partes[0] != "Bearer":` y, dentro, `raise InvalidTokenError()`. Cubre de una vez: header ausente (`[]`), sin token (`["Bearer"]`), esquema distinto (`Basic ...`) y token con espacios de más.
4. `payload = self._verifier.decode(partes[1])`.
5. `g.current_user = payload`. Es el contenido del token (`sub`, `role`, ...), **no** un `User` de la base: no se consulta la base en cada petición. Consecuencia: un cambio de rol surte efecto cuando expira el access token.
6. **Devuelve** `payload`.

**5. Método `require_authentication` (decorador).**

| Parámetros | Devuelve |
|---|---|
| `self`, `view` (la función de la ruta que se quiere proteger) | Una función nueva (`wrapper`) que reemplaza a `view` |

**Sin anotación de retorno.** Escribe la firma solo con los parámetros: `def require_authentication(self, view):`. **No escribas `-> wrapper`**: en ese momento `wrapper` todavía no existe (se define dentro del método) y falla con `NameError: name 'wrapper' is not defined`. La columna "Devuelve" dice qué objeto sale, no un tipo para anotar.

**Qué hace este método, en lenguaje llano.** Recibe la función de una ruta (`view`) y devuelve **otra función** (`wrapper`) que:
1. primero comprueba el token (`self._authenticate()`), y
2. si el token es válido, ejecuta la función original.

Flask guarda en la ruta esa función nueva, no la original. Por eso, cada petición pasa primero por la comprobación.

**Los dos momentos (no los mezcles):**

| Momento | Qué se ejecuta | Cuántas veces |
|---|---|---|
| Al **arrancar** la app (cuando Python lee `@guard.require_authentication`) | El cuerpo de `require_authentication`: **define** `wrapper` y lo **devuelve**. No comprueba ningún token | Una vez por ruta |
| En **cada petición** a esa ruta | El cuerpo de `wrapper`: comprueba el token y llama a `view` | Cada petición |

**Estructura (qué va dentro de qué).** Cada nivel del esquema es **una sangría más** que el anterior:

```
def require_authentication(self, view):          ← nivel 0 (dentro de la clase)
│
├─ @wraps(view)                                  ← nivel 1, encima de def wrapper
├─ def wrapper(*args, **kwargs):                 ← nivel 1
│    ├─ self._authenticate()                     ← nivel 2 (se ejecuta en cada petición)
│    └─ return view(*args, **kwargs)             ← nivel 2
│
└─ return wrapper                                ← nivel 1, SIN paréntesis
```

Escríbelo en este orden, una acción por paso:

1. Escribe la firma del método: `def require_authentication(self, view):` (con `self` primero y sin `->`).
2. Dentro del método (una sangría), escribe la línea `@wraps(view)`. Es un decorador de `functools` (ya lo importaste). Va **encima** del `def wrapper` del paso 3, sin líneas en blanco entre ellos. Para qué sirve: hace que `wrapper` conserve el nombre de la función original. Sin él, todas las rutas protegidas se llamarían `wrapper` y Flask lanza `AssertionError: View function mapping is overwriting an existing endpoint function: wrapper` al registrar la segunda.
3. Debajo, al mismo nivel, escribe `def wrapper(*args, **kwargs):`. `*args` y `**kwargs` recogen cualquier argumento que Flask le pase (por ejemplo `item_id` de la URL) para reenviarlo tal cual a la función original.
4. Dentro de `wrapper` (una sangría más), escribe `self._authenticate()`. Si el token no es válido, esta línea lanza `InvalidTokenError` y la línea siguiente **no se ejecuta**: la ruta original nunca corre.
5. Debajo, mismo nivel, escribe `return view(*args, **kwargs)`. Llama a la función original con los mismos argumentos y devuelve su respuesta.
6. Al **final del método**, un nivel menos de sangría (al mismo nivel que `@wraps` y `def wrapper`, **no** dentro de `wrapper`), escribe `return wrapper`. **Sin paréntesis:** se devuelve la función misma. Con paréntesis, `wrapper()` la ejecutaría ahora y devolvería su resultado.

**6. Método `require_role` (fábrica de decorador).** Se usa **con argumentos** (`@guard.require_role(Role.ADMIN)`), y eso agrega un nivel: primero se llama a `require_role(Role.ADMIN)`, que devuelve un decorador (`decorator`); después Python aplica ese `decorator` a la función de la ruta, igual que en el paso 5.

| Parámetros | Devuelve |
|---|---|
| `self`, `*roles: Role` (uno o más roles permitidos; el `*` los recoge en una tupla) | Una función (`decorator`) que, al recibir la ruta, devuelve su `wrapper` |

**Igual que en el paso 5: sin anotación de retorno** (nada de `-> decorator`).

**Estructura (tres niveles):**

```
def require_role(self, *roles):                       ← nivel 0 (dentro de la clase)
│
├─ def decorator(view):                               ← nivel 1
│    │
│    ├─ @wraps(view)                                  ← nivel 2
│    ├─ def wrapper(*args, **kwargs):                 ← nivel 2
│    │    ├─ payload = self._authenticate()           ← nivel 3 (en cada petición)
│    │    ├─ if payload.get("role") not in roles:     ← nivel 3
│    │    │     └─ raise AuthorizationError()         ← nivel 4
│    │    └─ return view(*args, **kwargs)             ← nivel 3
│    │
│    └─ return wrapper                                ← nivel 2, sin paréntesis
│
└─ return decorator                                   ← nivel 1, sin paréntesis
```

Escríbelo en este orden, una acción por paso:

1. Escribe la firma: `def require_role(self, *roles):`. El `*` delante de `roles` hace que acepte uno o varios roles; dentro del método, `roles` es una tupla (ej. `(Role.ADMIN,)`). Puedes anotar `*roles: Role`.
2. Dentro (una sangría), escribe `def decorator(view):`.
3. Dentro de `decorator` (otra sangría), escribe `@wraps(view)` y, justo debajo, `def wrapper(*args, **kwargs):`.
4. Dentro de `wrapper` (otra sangría), escribe `payload = self._authenticate()`. Guarda el contenido del token (el método lo devuelve) y, si es inválido, lanza `InvalidTokenError`.
5. Debajo, escribe `if payload.get("role") not in roles:` y, una sangría más adentro, `raise AuthorizationError()`. `.get("role")` devuelve `None` si el token no trae rol, y eso también da 403. La comparación funciona porque `Role` es `StrEnum`: `"admin" in (Role.ADMIN,)` es `True`.
6. Debajo del `if` (mismo nivel que el `if`), escribe `return view(*args, **kwargs)`. Solo se llega aquí si el rol es permitido.
7. Un nivel menos (al mismo nivel que `@wraps`), escribe `return wrapper`, sin paréntesis.
8. Otro nivel menos (al mismo nivel que `def decorator`), escribe `return decorator`, sin paréntesis.

`require_role` ya autentica: **no** apiles `require_role` y `require_authentication` sobre la misma ruta.

**Cómo se usa** (se escribe en la sección 11): `@app.route(...)` arriba, luego `@guard.require_authentication` o `@guard.require_role(Role.ADMIN)`, y debajo la función. `@app.route` siempre es el decorador **más externo**: si queda dentro, Flask registra la función sin protección.

### Validaciones de esta sección

#### Archivo: `routes/decorators.py`

_Paso: 6. Método `require_role`_

**Pruébalo ahora.** Crea `check_guard.py` en la **raíz**. De arriba hacia abajo:

1. **Imports:** `from datetime import timedelta`, `from pathlib import Path`, `from flask import Flask, g`, `from infrastructure.jwt_provider import JwtSigner, JwtVerifier`, `from roles import Role`, `from routes.decorators import AuthenticationGuard`, `from token_type import TokenType`.
2. **Preparación:**
   1. `private_key = Path("infrastructure/keys/private.pem").read_text()` y `public_key = Path("infrastructure/keys/public.pem").read_text()`.
   2. `access_signer = JwtSigner(private_key, "i", "a", TokenType.ACCESS, timedelta(minutes=5))` y `refresh_signer = JwtSigner(private_key, "i", "a", TokenType.REFRESH, timedelta(minutes=5))`.
   3. `guard = AuthenticationGuard(JwtVerifier(public_key, "i", "a", TokenType.ACCESS))`.
   4. `app = Flask(__name__)`.
   5. Dos vistas sin ruta: `vista_auth` decorada con `@guard.require_authentication` que devuelve `"ok1"`, y `vista_admin` decorada con `@guard.require_role(Role.ADMIN)` que devuelve `"ok2"`.
   6. Tokens: `t_user = access_signer.encode({"sub": "1", "role": "user"})`, `t_admin = access_signer.encode({"sub": "2", "role": "admin"})`, `t_sin_rol = access_signer.encode({"sub": "1"})` y `t_refresh = refresh_signer.encode({"sub": "1"})`.
   7. Función auxiliar `llamar(vista, cabecera)`: dentro de `with app.test_request_context(headers=...)` (un diccionario con `Authorization` si `cabecera` no es `None`; vacío si lo es), hace `try: return vista()` y `except Exception as e: return type(e).__name__`.
3. **Pruebas:**

| # | Qué imprimes | Resultado esperado |
|---|---|---|
| 1 | `vista_auth.__name__, vista_admin.__name__` | `vista_auth vista_admin` (`@wraps` conservó los nombres) |
| 2 | `llamar(vista_auth, None)` | `InvalidTokenError` |
| 3 | `llamar(vista_auth, "Basic x")` | `InvalidTokenError` |
| 4 | `llamar(vista_auth, "Bearer")` | `InvalidTokenError` |
| 5 | `llamar(vista_auth, "Bearer abc")` | `InvalidTokenError` |
| 6 | `llamar(vista_auth, "Bearer " + t_refresh)` | `InvalidTokenError` (un refresh token no sirve como access token) |
| 7 | `llamar(vista_auth, "Bearer " + t_user)` | `ok1` |
| 8 | `llamar(vista_admin, "Bearer " + t_user)` | `AuthorizationError` |
| 9 | `llamar(vista_admin, "Bearer " + t_sin_rol)` | `AuthorizationError` |
| 10 | `llamar(vista_admin, None)` | `InvalidTokenError` |
| 11 | `llamar(vista_admin, "Bearer " + t_admin)` | `ok2` |
| 12 | Dentro de `with app.test_request_context(headers={"Authorization": "Bearer " + t_admin}):`, llama a `vista_auth()` e imprime `g.current_user["role"], g.current_user["sub"]` | `admin 2` |

Ejecuta `python check_guard.py` desde la raíz. Cuando las doce sean correctas, borra el script.

**Errores frecuentes**

| Mensaje / síntoma | Causa probable |
|---|---|
| `AssertionError: View function mapping is overwriting an existing endpoint function: wrapper` | Falta `@wraps(view)` en un `wrapper` |
| La ruta responde sin pedir token | `@app.route` quedó **debajo** del guard (orden invertido) |
| `TypeError: decorator() missing 1 required positional argument: 'view'` al llamar la ruta | Se escribió `@guard.require_role` sin paréntesis y sin roles |
| `TypeError: The view function for '...' did not return a valid response` | Falta `return view(*args, **kwargs)` en el `wrapper` |
| `RuntimeError: Working outside of application context` | Se leyó `g.current_user` fuera de un request (o de `test_request_context`) |
| 403 para un administrador | El access token trae otro `role` (cambio de rol reciente: vuelve a hacer `login`) o `login` no puso `role` en el payload |
| Un refresh token entra como access token | Se pasó `refresh_verifier` al guard |

---

## 11. Capa de rutas (`routes/`)

**Objetivo:** traducir HTTP a llamadas al servicio. **Cada handler hace solo cuatro cosas:** leer el JSON, validarlo con el DTO de entrada, llamar al servicio y devolver la respuesta. Cero lógica de negocio.

**Qué vas a crear en esta sección** (en este orden; cada archivo se escribe completo y se prueba antes de pasar al siguiente):

| Orden | Archivo | Qué contiene |
|---|---|---|
| 1 | `routes/error_handlers.py` | Función `register_error_handlers` |
| 2 | `routes/user_routes.py` | Función `register_user_routes` |
| 3 | `routes/authentication_routes.py` | Función `register_authentication_routes` |
| 4 | `routes/item_routes.py` | Función `register_item_routes` |
| 5 | `routes/document_routes.py` | Función `register_document_routes` |
| 6 | `app.py` (ya existe; se amplía) | `guard` y las llamadas a los `register_*` (Archivo 6, antes de las validaciones) |

**Antes de empezar:**

- Secciones 5 a 10 terminadas y `app.py` con los cuatro servicios (sección 9, Archivo 5).
- Un cliente HTTP: Postman o Insomnia (más cómodo con JSON). Las pruebas dan el método, la URL, el body y la respuesta exacta.

**Cuatro ideas que necesitas para entender el código (léelas una vez):**

- **Una función `register_*_routes`, no clases ni blueprints:** cada archivo define una función que recibe `app`, el servicio y el guard, y dentro registra las rutas con `@app.route(...)`. `app.py` la llama una vez. Así el archivo no importa ni crea servicios (principio D).
- **`@app.route(ruta, methods=[...])`:** decorador que asocia una URL y un método HTTP a la función que está debajo. Si omites `methods`, solo responde a `GET` (el resto da `405`).
- **Parámetros de URL:** `"/api/v1/items/<int:item_id>"` captura el número de la URL y lo pasa a la función como argumento `item_id`. Con `<int:...>` un valor no numérico da `404` sin entrar a la función.
- **Excepciones = respuestas:** los handlers **no** capturan errores de dominio. Dejan subir `NotFoundError`, `InvalidTokenError`, etc.; el manejador de `error_handlers.py` las convierte en JSON con su `status_code`.

**Convenciones:**

- Prefijo versionado: `/api/v1/<recurso>`, escrito en una constante de módulo `_BASE_URL` por archivo.
- Una vista devuelve una tupla `(cuerpo, status)`. Códigos: 200 lectura/actualización, 201 creación, 204 sin contenido, 400 validación, 401, 403, 404, 409.
- Se responde con `jsonify(...)`.

**Patrón de un handler que recibe body** (se repite en todas las rutas con entrada). Escríbelo en este orden:

1. `cuerpo = request.get_json()`.
2. `dto = XDTO.model_validate(cuerpo)`.
3. `resultado = servicio.metodo(dto)` (con los argumentos que correspondan).
4. `return jsonify(resultado.model_dump(mode="json")), <status>`.

**Referencias exactas** (verificadas con Flask 3.1 y Pydantic 2.14):

| Llamada | Argumentos | Devuelve | Lanza |
|---|---|---|---|
| `request.get_json()` | ninguno | El body como `dict`/`list` | `415 Unsupported Media Type` si falta `Content-Type: application/json` (incluso con body vacío); `400 Bad Request` si el JSON está mal formado. **No** devuelve `None` |
| `jsonify(objeto)` | Un `dict` o `list` | Una respuesta JSON | `TypeError` si hay tipos no serializables |
| `dto.model_dump(mode="json")` | `mode=` **por nombre** | `dict` solo con tipos JSON: `Decimal` sale como texto (`"26.00"`) y `datetime` como ISO 8601 (`"2026-01-15T10:00:00Z"`). Sin `mode="json"`, `jsonify` serializa las fechas en formato HTTP (`"Thu, 15 Jan 2026 ..."`), poco útil | nada |
| `[d.model_dump(mode="json") for d in lista]` | — | Lista para `jsonify` | — |
| `return "", 204` | — | Respuesta sin cuerpo | — |
| `app.register_error_handler(Excepcion, funcion)` | La clase de excepción (posicional) y la función manejadora (posicional) | `None` | — |

---

### Archivo 1: `routes/error_handlers.py`

Crea el archivo vacío dentro de `routes/`. Contiene **una función**, `register_error_handlers`, que le enseña a Flask qué responder cuando una excepción sale de una ruta. Quién la llama: `app.py` (una sola vez, justo después de `app = Flask(__name__)`; sección 12).

**Qué problema resuelve.** Los servicios y el guard lanzan excepciones (`NotFoundError`, `InvalidTokenError`...), pero Flask, por defecto, responde a cualquier excepción con una página HTML de error 500. Un manejador de errores es una función que dice: "cuando salga **esta** excepción, responde **este** JSON con **este** código HTTP". Gracias a eso, las rutas no tienen `try/except`: lanzan, y el manejador responde.

```
 Cliente ──petición──► ruta ──► servicio ──► repositorio
                                                │
                                      raise NotFoundError()
                                                │
 Cliente ◄── 404 {"error": "..."} ◄── manejador de errores ◄──┘
```

**Cuatro manejadores, del más específico al más general** (Flask siempre elige el de la clase más específica; el orden en que los registres no importa):

| Si sale esta excepción... | ...responde | Por qué existe |
|---|---|---|
| `AppError` (y todas sus hijas: `NotFoundError`, `InvalidTokenError`...) | El `status_code` y el `message` de la propia excepción | Errores de dominio esperados |
| `ValidationError` (de Pydantic) | 400 con la lista de campos inválidos | El body no cumple el DTO |
| `HTTPException` (de Werkzeug) | El código y la descripción que ya trae (404, 405, 415...) | Errores propios de Flask |
| `Exception` | 500 con mensaje genérico | Cualquier error inesperado |

Por qué hace falta el de `HTTPException`: los 404 y 405 de Flask también son excepciones. Sin este manejador, el de `Exception` los atraparía y los convertiría en 500.

**1. Imports** (con una línea en blanco entre grupos):

Biblioteca estándar:

- `import logging`: para registrar los errores inesperados.

Librerías externas:

- `from flask import Flask, jsonify`: `Flask` solo para tipar el parámetro; `jsonify` construye la respuesta JSON.
- `from pydantic import ValidationError`: la excepción que lanza Pydantic al validar un DTO.
- `from werkzeug.exceptions import HTTPException`: base de los errores propios de Flask (404, 405...).

Módulos propios:

- `from exceptions import AppError`: base de las excepciones de dominio (sección 2).

**2. El logger.** Debajo de los imports, sin sangría: `logger = logging.getLogger(__name__)`. Es el objeto con el que se escribe en el log.

**3. La función `register_error_handlers`.**

| Parámetros | Devuelve |
|---|---|
| `app: Flask` | `None` |

Escribe la firma `def register_error_handlers(app: Flask) -> None:`. Todo lo que sigue (pasos 4 a 8) va **dentro** de esta función, con una sangría.

**Estructura del archivo** (cada nivel es una sangría más):

```
logger = ...                                   ← nivel 0
def register_error_handlers(app):              ← nivel 0
│
├─ def handle_app_error(exc): ...              ← nivel 1  (paso 4)
├─ def handle_validation_error(exc): ...       ← nivel 1  (paso 5)
├─ def handle_http_error(exc): ...             ← nivel 1  (paso 6)
├─ def handle_unexpected_error(exc): ...       ← nivel 1  (paso 7)
│
└─ 4 líneas app.register_error_handler(...)    ← nivel 1  (paso 8)
```

Cada manejadora recibe **un parámetro**, `exc` (la excepción que ocurrió), y devuelve una **tupla de dos elementos**: la respuesta JSON y el código HTTP. Se escriben una por paso.

**4. Manejadora `handle_app_error(exc: AppError)`.** Cuerpo, una sola línea: `return jsonify({"error": exc.message}), exc.status_code`.

| Parte | De dónde sale |
|---|---|
| `exc.message` | Atributo `message` de la excepción (lo definiste en la sección 2, paso 3) |
| `exc.status_code` | Atributo `status_code` de la excepción (404 para `NotFoundError`, 401 para `InvalidTokenError`...) |

**5. Manejadora `handle_validation_error(exc: ValidationError)`.** Cuerpo, en este orden:

1. `detalles = exc.errors(include_input=False, include_context=False, include_url=False)`.
2. `return jsonify({"error": "Datos inválidos", "details": detalles}), 400`.

Qué es `exc.errors(...)`: devuelve una lista con un diccionario por cada campo inválido (con las claves `type`, `loc` y `msg`). Los **tres argumentos, por nombre**, son obligatorios:

| Argumento | Qué evita si lo pones en `False` |
|---|---|
| `include_input` | Que la respuesta devuelva lo que escribió el cliente (por ejemplo, su contraseña) |
| `include_context` | Que quede un objeto `ValueError` dentro de la lista y `jsonify` falle con `TypeError: Object of type ValueError is not JSON serializable` (el cliente recibiría un 500 en lugar de un 400) |
| `include_url` | Que cada error lleve un enlace a la documentación de Pydantic |

**6. Manejadora `handle_http_error(exc: HTTPException)`.** Cuerpo, una sola línea: `return jsonify({"error": exc.description}), exc.code`. `description` es el texto y `code` es el número (404, 405, 415...) que Flask ya puso en la excepción.

**7. Manejadora `handle_unexpected_error(exc: Exception)`.** Cuerpo, en este orden:

1. `logger.exception("Error no controlado")`. Escribe en el log el mensaje **y el traceback completo**, para que tú puedas depurar.
2. `return jsonify({"error": "Error interno"}), 500`. Al cliente solo le llega un mensaje genérico: nunca le muestres detalles internos.

**8. Registrar las cuatro** (después de definirlas, con una sangría, dentro de `register_error_handlers`). Una línea por manejadora, con la forma `app.register_error_handler(ClaseDeExcepcion, funcion)`: **dos argumentos posicionales**, primero la clase y luego la función (sin paréntesis: se pasa la función, no su resultado).

| Línea | Clase | Función |
|---|---|---|
| 1 | `AppError` | `handle_app_error` |
| 2 | `ValidationError` | `handle_validation_error` |
| 3 | `HTTPException` | `handle_http_error` |
| 4 | `Exception` | `handle_unexpected_error` |

Si defines una manejadora pero olvidas registrarla, Flask la ignora sin avisar.

**9. Conectarla en `app.py`.**

1. Agrega el import `from routes.error_handlers import register_error_handlers`.
2. Justo debajo de `app = Flask(__name__)` (fuera del `if`, margen izquierdo), escribe `register_error_handlers(app)`. Va **antes** de las rutas.

**Verificación:** en "Validaciones de esta sección" (más abajo), archivo `routes/error_handlers.py`.

---

### Archivo 2: `routes/user_routes.py`

Crea el archivo vacío. Contiene **una función**, `register_user_routes`, y dentro de ella **cinco funciones** (una por ruta). Quién la llama: `app.py` (una vez; sección 12).

**Concepto.** Una *ruta* es una función de Python que Flask ejecuta cuando llega una petición a una URL y un método HTTP concretos. Se le asocia con el decorador `@app.route(...)`. Un *guard* es un segundo decorador, escrito debajo, que revisa el token antes de que la función se ejecute (sección 10). La ruta **no** valida contraseñas, no consulta la base de datos ni captura errores: solo traduce HTTP ↔ servicio.

```
petición HTTP → @app.route → guard (¿token y rol válidos?) → tu función → service.método(...) → jsonify → respuesta
                                  └─ si falla: lanza excepción → error_handlers.py la convierte en JSON
```

**Cómo queda la sangría** (todo lo de las cinco rutas va **dentro** de `register_user_routes`; si las escribes en el margen izquierdo, `app` y `service` no existen y da `NameError`):

```
imports
_BASE_URL = ...
def register_user_routes(app, service, guard):
    @app.route(...)            ← 4 espacios
    def create_user():        ← 4 espacios
        cuerpo del handler     ← 8 espacios
    @app.route(...)
    def get_all_users():
        ...
```

#### Paso 1. Imports

Librerías externas:

| Import | Quién lo usa |
|---|---|
| `from flask import Flask, g, jsonify, request` | `Flask`: solo la anotación del parámetro `app`. `g`: ahí el guard dejó el contenido del token (`g.current_user`); `update_user` lo lee. `jsonify`: convierte el resultado en respuesta JSON. `request`: da acceso al body (`request.get_json()`) |

Módulos propios:

| Import | Quién lo usa |
|---|---|
| `from dtos.user_dto import UserCreateDTO, UserUpdateDTO` | Validan el body de `create_user` y `update_user` |
| `from exceptions import AuthorizationError` | `update_user` la lanza cuando el usuario no es el dueño ni admin (403) |
| `from roles import Role` | `Role.ADMIN` en los guards y en `update_user`. Nunca escribas `"admin"` a mano |
| `from routes.decorators import AuthenticationGuard` | Solo la anotación del parámetro `guard` |
| `from services.user_service import UserService` | Solo la anotación del parámetro `service` |

Error típico: olvidar `g` o `AuthorizationError` → `NameError` al llamar a `PUT`. Olvidar `UserUpdateDTO` → `NameError: name 'UserUpdateDTO' is not defined` al llamar a `PUT`.

#### Paso 2. Constante

Escribe `_BASE_URL = "/api/v1/users"` (en el margen izquierdo, debajo de los imports). Las rutas la usan para no repetir el prefijo.

#### Paso 3. La función contenedora

Escribe `def register_user_routes(app: Flask, service: UserService, guard: AuthenticationGuard) -> None:`

| Parámetro | Tipo | De dónde sale |
|---|---|---|
| `app` | `Flask` | La crea `app.py` |
| `service` | `UserService` | Lo construye `app.py` (sección 9, Archivo 5) |
| `guard` | `AuthenticationGuard` | Lo construye `app.py` (sección 10) |

Devuelve `None`: no hay `return`. Todo lo que sigue (pasos 4 a 8) va con 4 espacios de sangría, dentro de esta función. Las rutas usan `service` y `guard` **del parámetro**; no importes ni crees otros.

**Regla para los pasos 4 a 8:** cada ruta se escribe **de arriba hacia abajo, línea por línea, en el mismo orden en que aparece en el archivo**: primero `@app.route`, luego el guard (si lleva), luego `def`, luego el cuerpo. Todo con 4 espacios de sangría (el cuerpo, con 8).

#### Paso 4. Ruta `create_user` (la más simple: no lleva guard)

Es pública a propósito (el usuario aún no tiene token) y segura porque el rol lo fija el servidor, no el cliente.

Escribe, en este orden:

1. `@app.route(_BASE_URL, methods=["POST"])`
2. `def create_user():` (sin parámetros: no hay nada en la URL)
3. `cuerpo = request.get_json()` (el JSON enviado)
4. `dto = UserCreateDTO.model_validate(cuerpo)` (si es inválido lanza `ValidationError` y el manejador responde 400)
5. `user = service.create(dto)`
6. `return jsonify(user.model_dump(mode="json")), 201`

#### Paso 5. Ruta `get_all_users` (solo admin)

Escribe, en este orden:

1. `@app.route(_BASE_URL, methods=["GET"])`
2. `@guard.require_role(Role.ADMIN)`
3. `def get_all_users():`
4. `usuarios = service.get_all()` (lista de `UserDTO`)
5. `return jsonify([a.model_dump(mode="json") for a in usuarios]), 200` (hay que convertir cada elemento: `jsonify` no serializa DTOs)

Error típico: invertir las líneas 1 y 2 → la ruta se registra **sin** guard y queda abierta.

#### Paso 6. Ruta `get_user` (solo admin, con parámetro de URL)

Escribe, en este orden:

1. `@app.route(_BASE_URL + "/<int:user_id>", methods=["GET"])`
2. `@guard.require_role(Role.ADMIN)`
3. `def get_user(user_id: int):`
4. `user = service.get_by_id(user_id)` (lanza `NotFoundError` → 404 si no existe)
5. `return jsonify(user.model_dump(mode="json")), 200`

El nombre dentro de `<int:...>` (línea 1) y el parámetro (línea 3) deben ser idénticos (`user_id`); si no, `TypeError` al llamar a la ruta.

#### Paso 7. Ruta `update_user` (el dueño o un admin)

**Qué problema resuelve.** `require_authentication` solo comprueba que el token es válido; no dice **de quién** es. Sin más, cualquier usuario con token podría hacer `PUT /api/v1/users/<id de otro>` y cambiarle la contraseña. Por eso la ruta compara el usuario del token con el `user_id` de la URL:

| Quién llama | `user_id` de la URL | Resultado |
|---|---|---|
| Ana (`sub` = `"5"`) | `5` (ella misma) | Permitido |
| Ana (`sub` = `"5"`) | `7` (otro) | 403 |
| Admin | cualquiera | Permitido |

Dos datos salen de `g.current_user` (el contenido del token, sección 10): `g.current_user["sub"]` es el id del usuario **como `str`** (por eso `int(...)`), y `g.current_user["role"]` es su rol. La decisión se toma **en la ruta**, no en el servicio: el servicio no conoce roles ni tokens (mismo criterio que en `document_routes.py`).

Escribe, en este orden:

1. `@app.route(_BASE_URL + "/<int:user_id>", methods=["PUT"])`
2. `@guard.require_authentication` (**sin paréntesis**: es un decorador directo, no una fábrica como `require_role`)
3. `def update_user(user_id: int):`
4. `es_admin = g.current_user["role"] == Role.ADMIN`
5. `es_dueno = int(g.current_user["sub"]) == user_id`
6. `if not es_admin and not es_dueno:` (se lee: "ni admin ni dueño")
7. Una sangría más adentro: `raise AuthorizationError()` (el manejador de errores responde 403)
8. Ya fuera del `if`, de vuelta al nivel del cuerpo: `cuerpo = request.get_json()`
9. `dto = UserUpdateDTO.model_validate(cuerpo)`
10. `user = service.update(user_id, dto)` (dos argumentos, primero el id)
11. `return jsonify(user.model_dump(mode="json")), 200`

Por qué el `if` va **antes** de leer el body: si no tiene permiso, no hay motivo para validar ni tocar nada. Errores frecuentes:

| Síntoma | Causa |
|---|---|
| Ana puede cambiar a otro y no recibe 403 | Olvidaste el `if` o el `raise` está al nivel del `if` (sin sangría adentro) |
| Ana recibe 403 sobre **sí misma** | Compararon `str` con `int`: falta `int(...)` en la línea 5 (`"5" == 5` es `False`) |
| `NameError: name 'g' is not defined` | Falta `g` en el import de `flask` |

#### Paso 8. Ruta `delete_user` (solo admin)

Escribe, en este orden:

1. `@app.route(_BASE_URL + "/<int:user_id>", methods=["DELETE"])`
2. `@guard.require_role(Role.ADMIN)`
3. `def delete_user(user_id: int):`
4. `service.delete(user_id)` (no hay nada que guardar)
5. `return "", 204` (204 = sin contenido; el cuerpo va vacío)

#### Resumen de rutas (para revisar, no para escribir de aquí)

| Función | URL y método | Guard | Responde |
|---|---|---|---|
| `create_user` | `POST /api/v1/users` | ninguno | 201 + usuario |
| `get_all_users` | `GET /api/v1/users` | `require_role(Role.ADMIN)` | 200 + lista |
| `get_user` | `GET /api/v1/users/<id>` | `require_role(Role.ADMIN)` | 200 |
| `update_user` | `PUT /api/v1/users/<id>` | `require_authentication` + dueño o admin (si no, 403) | 200 |
| `delete_user` | `DELETE /api/v1/users/<id>` | `require_role(Role.ADMIN)` | 204 |

**Verificación:** en "Validaciones de esta sección" (más abajo), archivo `routes/user_routes.py`.

---

### Archivo 3: `routes/authentication_routes.py`

Crea el archivo vacío. Contiene **una función**, `register_authentication_routes`, y dentro **tres funciones** (una por ruta): `login`, `refresh` y `logout`. Quién la llama: `app.py` (una vez; sección 12).

**Concepto.** Estas tres rutas son el "mostrador" del flujo de tokens (sección 9, Archivo 3):

| Ruta | Para qué sirve | Qué recibe | Qué devuelve |
|---|---|---|---|
| `login` | Cambiar usuario y contraseña por un par de tokens | `{"username": ..., "password": ...}` | `access_token` + `refresh_token` |
| `refresh` | Cambiar un refresh token por un par **nuevo** (el viejo queda revocado) | `{"refresh_token": ...}` | un par nuevo |
| `logout` | Revocar un refresh token para cerrar sesión | `{"refresh_token": ...}` | nada (204) |

**Por qué ninguna lleva guard.** El guard exige un access token en el header `Authorization`. En `login` todavía no hay token (para eso se llama). En `refresh` y `logout` el access token puede haber **expirado** (dura 15 minutos): justamente por eso se usa el refresh token, que va **en el body** y lo valida el servicio, no el guard. Si les pusieras guard, un usuario con el access token vencido no podría renovar ni cerrar sesión.

**Qué NO hace la ruta:** no compara contraseñas, no firma tokens ni toca la base de datos. Eso es del servicio. La ruta solo lee el JSON, lo valida con el DTO y llama al servicio. Los errores (contraseña mala, token revocado) los lanza el servicio y `error_handlers.py` los convierte en 401.

```
POST /api/v1/login → login() → UserLoginDTO.model_validate → service.login(dto) → TokenDTO → JSON 200
                                     └─ body inválido: ValidationError → 400
                                                          └─ credenciales malas: InvalidCredentialsError → 401
```

**Cómo queda la sangría** (las tres rutas van **dentro** de `register_authentication_routes`):

```
imports
_BASE_URL = ...
def register_authentication_routes(app, service):
    @app.route(...)            ← 4 espacios
    def login():               ← 4 espacios
        cuerpo del handler     ← 8 espacios
    @app.route(...)
    def refresh():
        ...
```

#### Paso 1. Imports

Librerías externas:

| Import | Quién lo usa |
|---|---|
| `from flask import Flask, jsonify, request` | `Flask`: solo la anotación del parámetro `app`. `jsonify`: arma la respuesta JSON. `request`: da acceso al body (`request.get_json()`) |

Módulos propios:

| Import | Quién lo usa |
|---|---|
| `from dtos.user_dto import UserLoginDTO` | Valida el body de `login` (`username` y `password`) |
| `from dtos.auth_dto import RefreshTokenDTO` | Valida el body de `refresh` y `logout` (`refresh_token`) |
| `from services.authentication_service import AuthenticationService` | Solo la anotación del parámetro `service` |

No importes `TokenDTO`: las rutas nunca lo construyen; lo devuelve el servicio.

#### Paso 2. Constante

Escribe `_BASE_URL = "/api/v1"` (margen izquierdo, debajo de los imports). Aquí **no** lleva el nombre de un recurso: las URLs quedan `/api/v1/login`, `/api/v1/refresh` y `/api/v1/logout`.

#### Paso 3. La función contenedora

Escribe `def register_authentication_routes(app: Flask, service: AuthenticationService) -> None:`

| Parámetro | Tipo | De dónde sale |
|---|---|---|
| `app` | `Flask` | La crea `app.py` |
| `service` | `AuthenticationService` | Lo construye `app.py` (sección 9, Archivo 5) |

**No recibe `guard`** (ver arriba). Devuelve `None`: no hay `return`. Los pasos 4 a 6 van con 4 espacios de sangría, dentro de esta función.

**Regla para los pasos 4 a 6:** cada ruta se escribe de arriba hacia abajo, línea por línea, en el orden del archivo: `@app.route`, `def` y el cuerpo (con 8 espacios).

#### Paso 4. Ruta `login`

Escribe, en este orden:

1. `@app.route(_BASE_URL + "/login", methods=["POST"])`
2. `def login():` (sin parámetros: no hay nada en la URL)
3. `cuerpo = request.get_json()`
4. `dto = UserLoginDTO.model_validate(cuerpo)` (si falta un campo o no es texto, lanza `ValidationError` → 400)
5. `tokens = service.login(dto)` (si el usuario no existe **o** la contraseña es mala, lanza `InvalidCredentialsError` → 401, siempre el mismo mensaje)
6. `return jsonify(tokens.model_dump(mode="json")), 200`

#### Paso 5. Ruta `refresh`

Escribe, en este orden:

1. `@app.route(_BASE_URL + "/refresh", methods=["POST"])`
2. `def refresh():`
3. `cuerpo = request.get_json()`
4. `dto = RefreshTokenDTO.model_validate(cuerpo)`
5. `tokens = service.refresh(dto)` (token inválido, expirado, de otro tipo o ya usado → `InvalidTokenError` → 401)
6. `return jsonify(tokens.model_dump(mode="json")), 200`

Cuidado con el nombre: la función se llama `refresh` y el servicio también tiene un método `refresh`; no chocan porque uno es `refresh()` suelto y el otro es `service.refresh(...)`. Pero **no** pongas `refresh = service.refresh(dto)`: sería una variable con el mismo nombre que la función.

#### Paso 6. Ruta `logout`

Escribe, en este orden:

1. `@app.route(_BASE_URL + "/logout", methods=["POST"])`
2. `def logout():`
3. `cuerpo = request.get_json()`
4. `dto = RefreshTokenDTO.model_validate(cuerpo)`
5. `service.logout(dto)` (no hay resultado que guardar)
6. `return "", 204` (204 = sin contenido; el cuerpo va vacío)

Un refresh token desconocido **no** da error: `logout` es idempotente (llamarlo dos veces da 204 las dos), sección 9.

#### Resumen de rutas (para revisar, no para escribir de aquí)

| Función | URL y método | Entrada | Llama a | Responde |
|---|---|---|---|---|
| `login` | `POST /api/v1/login` | `UserLoginDTO` | `service.login(dto)` | 200 + `TokenDTO` |
| `refresh` | `POST /api/v1/refresh` | `RefreshTokenDTO` | `service.refresh(dto)` | 200 + `TokenDTO` |
| `logout` | `POST /api/v1/logout` | `RefreshTokenDTO` | `service.logout(dto)` | 204 |

#### Errores frecuentes

| Síntoma | Causa |
|---|---|
| `TypeError: register_authentication_routes() missing 1 required positional argument` o `takes 2 positional arguments but 3 were given` | `app.py` la llama con `guard` (o sin `service`). Debe ser `register_authentication_routes(app, authentication_service)` |
| `login` responde 401 con "Token inválido" en vez de credenciales | Pusiste guard a `login` |
| `405 Method Not Allowed` | Falta `methods=["POST"]` (sin él, solo responde a `GET`) o llamas con otro método |
| `415 Unsupported Media Type` | La petición no lleva `Content-Type: application/json` |
| `AssertionError: View function mapping is overwriting an existing endpoint function: refresh` | Dos funciones con el mismo nombre dentro de la app (por ejemplo, repetiste `def refresh`) |

**Verificación:** en "Validaciones de esta sección" (más abajo), archivo `routes/authentication_routes.py`.

---

### Archivo 4: `routes/item_routes.py`

Crea el archivo vacío. Contiene **una función**, `register_item_routes`, y dentro **cinco funciones** (una por ruta). Quién la llama: `app.py` (una vez; sección 12). Es el mismo patrón de `user_routes.py` (Archivo 2); cambian los nombres, los guards y los códigos.

**Concepto: quién puede hacer qué.** Leer ítems lo puede hacer cualquier usuario con sesión; crear, cambiar y borrar solo un administrador:

| Operación | Guard | Qué pasa sin permiso |
|---|---|---|
| Leer (`GET`) | `guard.require_authentication` | Sin token válido: 401 |
| Escribir (`POST`, `PUT`, `DELETE`) | `guard.require_role(Role.ADMIN)` | Sin token: 401. Token de un usuario sin rol admin: 403 |

Los errores de datos (ítem inexistente, borrar un ítem que ya está en un documento) los lanza el servicio y `error_handlers.py` los convierte en 404 / 409. Las rutas no tienen `try/except`.

**Sangría:** las cinco rutas van **dentro** de `register_item_routes`; el `@app.route` y el `def` con 4 espacios, el cuerpo con 8.

#### Paso 1. Imports

Librerías externas:

| Import | Quién lo usa |
|---|---|
| `from flask import Flask, jsonify, request` | `Flask`: anotación de `app`. `jsonify`: respuesta JSON. `request`: el body (`request.get_json()`) |

Módulos propios:

| Import | Quién lo usa |
|---|---|
| `from dtos.item_dto import ItemCreateDTO, ItemUpdateDTO` | Validan el body de `create_item` y `update_item` |
| `from roles import Role` | `Role.ADMIN` en los guards de escritura |
| `from routes.decorators import AuthenticationGuard` | Anotación de `guard` |
| `from services.item_service import ItemService` | Anotación de `service` |

#### Paso 2. Constante

Escribe `_BASE_URL = "/api/v1/items"` (margen izquierdo, debajo de los imports).

#### Paso 3. La función contenedora

Escribe `def register_item_routes(app: Flask, service: ItemService, guard: AuthenticationGuard) -> None:`

| Parámetro | Tipo | De dónde sale |
|---|---|---|
| `app` | `Flask` | La crea `app.py` |
| `service` | `ItemService` | Lo construye `app.py` (sección 9, Archivo 5) |
| `guard` | `AuthenticationGuard` | Lo construye `app.py` (sección 10) |

Devuelve `None`. Los pasos 4 a 8 van con 4 espacios de sangría, dentro de esta función.

**Regla para los pasos 4 a 8:** cada ruta se escribe de arriba hacia abajo, línea por línea, en el orden del archivo: `@app.route`, el guard, `def` y el cuerpo (8 espacios). Si inviertes `@app.route` y el guard, la ruta queda registrada **sin** guard.

#### Paso 4. Ruta `get_all_items` (cualquier autenticado)

1. `@app.route(_BASE_URL, methods=["GET"])`
2. `@guard.require_authentication` (**sin paréntesis**)
3. `def get_all_items():`
4. `items = service.get_all()` (lista de `ItemDTO`)
5. `return jsonify([i.model_dump(mode="json") for i in items]), 200`

#### Paso 5. Ruta `get_item` (cualquier autenticado, con parámetro de URL)

1. `@app.route(_BASE_URL + "/<int:item_id>", methods=["GET"])`
2. `@guard.require_authentication`
3. `def get_item(item_id: int):`
4. `item = service.get_by_id(item_id)` (si no existe: `NotFoundError` → 404)
5. `return jsonify(item.model_dump(mode="json")), 200`

El nombre dentro de `<int:...>` y el parámetro de `def` deben ser idénticos (`item_id`); si no, `TypeError` al llamar a la ruta.

#### Paso 6. Ruta `create_item` (solo admin)

1. `@app.route(_BASE_URL, methods=["POST"])`
2. `@guard.require_role(Role.ADMIN)` (**con paréntesis y el rol**: es una fábrica de decoradores)
3. `def create_item():`
4. `cuerpo = request.get_json()`
5. `dto = ItemCreateDTO.model_validate(cuerpo)` (inválido → `ValidationError` → 400)
6. `item = service.create(dto)`
7. `return jsonify(item.model_dump(mode="json")), 201` (201 = creado)

#### Paso 7. Ruta `update_item` (solo admin)

1. `@app.route(_BASE_URL + "/<int:item_id>", methods=["PUT"])`
2. `@guard.require_role(Role.ADMIN)`
3. `def update_item(item_id: int):`
4. `cuerpo = request.get_json()`
5. `dto = ItemUpdateDTO.model_validate(cuerpo)` (todos sus campos son opcionales: se cambia solo lo que el cliente envía)
6. `item = service.update(item_id, dto)` (dos argumentos, primero el id)
7. `return jsonify(item.model_dump(mode="json")), 200`

#### Paso 8. Ruta `delete_item` (solo admin)

1. `@app.route(_BASE_URL + "/<int:item_id>", methods=["DELETE"])`
2. `@guard.require_role(Role.ADMIN)`
3. `def delete_item(item_id: int):`
4. `service.delete(item_id)` (si el ítem ya está en un documento: `ConflictError` → 409)
5. `return "", 204`

#### Resumen de rutas (para revisar, no para escribir de aquí)

| Función | URL y método | Guard | Responde |
|---|---|---|---|
| `get_all_items` | `GET /api/v1/items` | `require_authentication` | 200 + lista |
| `get_item` | `GET /api/v1/items/<id>` | `require_authentication` | 200 |
| `create_item` | `POST /api/v1/items` | `require_role(Role.ADMIN)` | 201 |
| `update_item` | `PUT /api/v1/items/<id>` | `require_role(Role.ADMIN)` | 200 |
| `delete_item` | `DELETE /api/v1/items/<id>` | `require_role(Role.ADMIN)` | 204 |

#### Errores frecuentes

| Síntoma | Causa |
|---|---|
| `TypeError: ... missing 1 required positional argument: 'view'` | Escribiste `@guard.require_role` sin `(Role.ADMIN)` |
| Un usuario normal puede crear ítems | Pusiste `require_authentication` en la ruta de escritura, o invertiste `@app.route` y el guard |
| `404` en `/api/v1/items/abc` sin entrar a la función | Normal: `<int:...>` rechaza lo que no es número |
| `TypeError: update_item() got an unexpected keyword argument 'item_id'` | El nombre en `<int:...>` y el del parámetro no coinciden |

**Verificación:** en "Validaciones de esta sección" (más abajo), archivo `routes/item_routes.py`.

---

### Archivo 5: `routes/document_routes.py`

Crea el archivo vacío. Contiene **una función**, `register_document_routes`, y dentro **tres funciones**: `get_all_documents`, `get_document` y `create_document`. Quién la llama: `app.py` (una vez; sección 12).

**Concepto: la ruta usa quién eres.** A diferencia de las demás, aquí lo que se responde depende del **usuario del token**. El guard (sección 10) deja el contenido del token en `g.current_user`; la ruta lo lee:

| Dato | Cómo se lee | Qué es |
|---|---|---|
| Id del usuario | `int(g.current_user["sub"])` | `sub` es `str` (así se firmó el token, sección 9); el servicio espera `int`. Sin `int(...)`, la consulta compara un texto con una columna numérica |
| Rol | `g.current_user["role"]` | `"admin"` o `"user"`; se compara con `Role.ADMIN` |

| Ruta | Admin | Usuario normal |
|---|---|---|
| `get_all_documents` | Todos los documentos | Solo los suyos |
| `get_document` | Cualquiera | Solo uno suyo; uno ajeno da 404 (no 403, para no revelar que existe) |
| `create_document` | Crea a su nombre | Crea a su nombre |

**La ruta decide, el servicio no sabe roles:** el `if` del rol está aquí solo para elegir qué argumento pasar al servicio. Por eso los **tres** endpoints llevan `guard.require_authentication` (cualquier usuario con sesión) y no `require_role`.

**El `user_id` del documento sale del token, nunca del body.** Si el cliente pudiera enviarlo, podría crear documentos a nombre de otro. `DocumentCreateDTO` ni siquiera tiene ese campo.

**No hay `PUT` ni `DELETE`:** los documentos son inmutables (`PUT`/`DELETE` dan 405).

**Sangría:** las tres rutas van **dentro** de `register_document_routes`; `@app.route` y `def` con 4 espacios, el cuerpo con 8 (y el contenido de un `if`, con 12).

#### Paso 1. Imports

Librerías externas:

| Import | Quién lo usa |
|---|---|
| `from flask import Flask, g, jsonify, request` | `Flask`: anotación de `app`. `g`: ahí el guard dejó el token (`g.current_user`). `jsonify`: respuesta JSON. `request`: el body |

Módulos propios:

| Import | Quién lo usa |
|---|---|
| `from dtos.document_dto import DocumentCreateDTO` | Valida el body de `create_document` |
| `from roles import Role` | `Role.ADMIN` para comparar el rol del token |
| `from routes.decorators import AuthenticationGuard` | Anotación de `guard` |
| `from services.document_service import DocumentService` | Anotación de `service` |

Error típico: olvidar `g` → `NameError: name 'g' is not defined` en la primera petición.

#### Paso 2. Constante

Escribe `_BASE_URL = "/api/v1/documents"` (margen izquierdo, debajo de los imports).

#### Paso 3. La función contenedora

Escribe `def register_document_routes(app: Flask, service: DocumentService, guard: AuthenticationGuard) -> None:`

| Parámetro | Tipo | De dónde sale |
|---|---|---|
| `app` | `Flask` | La crea `app.py` |
| `service` | `DocumentService` | Lo construye `app.py` (sección 9, Archivo 5) |
| `guard` | `AuthenticationGuard` | Lo construye `app.py` (sección 10) |

Devuelve `None`. Los pasos 4 a 6 van con 4 espacios de sangría, dentro de esta función.

**Regla para los pasos 4 a 6:** cada ruta se escribe de arriba hacia abajo, línea por línea, en el orden del archivo: `@app.route`, el guard, `def` y el cuerpo.

#### Paso 4. Ruta `get_all_documents`

1. `@app.route(_BASE_URL, methods=["GET"])`
2. `@guard.require_authentication`
3. `def get_all_documents():`
4. `if g.current_user["role"] == Role.ADMIN:` (admin)
5. Una sangría más adentro: `documentos = service.get_all()`
6. Escribe una línea nueva con `else:` (en la misma columna que el `if`, 8 espacios, **no** más adentro) y termínala con dos puntos. Es la segunda mitad del `if`: "si **no** es admin". No lleva condición.
7. Una sangría más adentro (12 espacios, bajo el `else`): `documentos = service.get_all_by_user_id(int(g.current_user["sub"]))`
8. Fuera del `if`/`else`, al nivel del cuerpo: `return jsonify([d.model_dump(mode="json") for d in documentos]), 200`

Por qué `documentos` se define en las dos ramas: así el `return` del paso 8 funciona sea cual sea el rol. Si lo pones dentro de una sola rama, el otro rol da `UnboundLocalError`.

#### Paso 5. Ruta `get_document` (un documento por su id)

**Qué hace esta ruta.** Devuelve **un** documento. Cuál, lo dice la URL: `GET /api/v1/documents/7` pide el documento con `id` 7.

**Concepto nuevo: parámetro de URL.** En `@app.route(_BASE_URL + "/<int:document_id>", ...)`, la parte `<int:document_id>` es un hueco:

| Parte | Significa |
|---|---|
| `<` y `>` | Aquí va un valor que cambia en cada petición |
| `int:` | Solo acepta números; `/documents/abc` da 404 sin entrar a la función |
| `document_id` | El nombre con el que Flask le pasa ese valor a tu función |

Con la petición `GET /api/v1/documents/7`, Flask ejecuta `get_document(document_id=7)`. Por eso el `def` lleva el parámetro `document_id: int` y el nombre debe ser **idéntico** al de la URL; si no, `TypeError: get_document() got an unexpected keyword argument 'document_id'`.

**El problema que resuelve el `if`.** Cualquier usuario con sesión puede llamar a esta ruta con cualquier id, incluido el de un documento ajeno. El servicio recibe `user_id` para decidir:

| Quién llama | Qué pasa la ruta como `user_id` | Qué hace el servicio | Resultado |
|---|---|---|---|
| Admin | `None` ("no compruebes el dueño") | Devuelve el documento sin más | 200 |
| Usuario normal, documento **suyo** | Su id (el del token) | El dueño coincide | 200 |
| Usuario normal, documento **ajeno** | Su id (el del token) | El dueño no coincide: lanza `NotFoundError` | 404 |
| Cualquiera, id que no existe | — | Lanza `NotFoundError` | 404 |

Las dos últimas filas dan el mismo 404 a propósito: con un 403 un usuario podría descubrir qué ids existen.

```
get_document(document_id)
  ├─ ¿el rol del token es admin?
  │     ├─ sí → user_id = None
  │     └─ no → user_id = id del usuario del token
  └─ service.get_by_id(document_id, user_id) → documento → JSON 200
```

**Cómo se ve el `if`/`else`** (el `else` no existe hasta que tú lo escribes en el paso 6; es parte del mismo `if`, no una instrucción aparte). Python ejecuta **una sola** de las dos ramas:

```
        if g.current_user["role"] == Role.ADMIN:     ← 8 espacios, termina en ":"
            user_id = None                           ← 12 espacios: solo si ES admin
        else:                                        ← 8 espacios (misma columna que el if), termina en ":"
            user_id = int(g.current_user["sub"])     ← 12 espacios: solo si NO es admin
        documento = service.get_by_id(...)           ← 8 espacios: se ejecuta siempre
```

Errores frecuentes: `else:` con más sangría que el `if` → `IndentationError`; `else:` sin los dos puntos → `SyntaxError`; `else:` suelto sin un `if` encima → `SyntaxError`.

Escribe, en este orden (cada línea con su sangría: el `if`/`else` a 8 espacios, su contenido a 12):

1. `@app.route(_BASE_URL + "/<int:document_id>", methods=["GET"])`
2. `@guard.require_authentication`
3. `def get_document(document_id: int):`
4. `if g.current_user["role"] == Role.ADMIN:` (¿es admin?)
5. Una sangría más adentro: `user_id = None`
6. Escribe una línea nueva con `else:` (en la misma columna que el `if`, 8 espacios, **no** más adentro) y termínala con dos puntos. Es la segunda mitad del `if`: significa "en cualquier otro caso", o sea, "si **no** es admin". No lleva condición.
7. Una sangría más adentro (12 espacios, bajo el `else`): `user_id = int(g.current_user["sub"])` (el id del usuario que hizo la petición, sacado del token; `int(...)` porque `sub` es texto)
8. Fuera del `if`/`else`, al nivel del cuerpo (8 espacios): `documento = service.get_by_id(document_id, user_id)` (dos argumentos: primero el id del documento, después el `user_id` del paso 5 o 7)
9. `return jsonify(documento.model_dump(mode="json")), 200`

Por qué `user_id` se asigna en las dos ramas: así la línea 8 funciona sea cual sea el rol. Si la escribes dentro de una sola rama, el otro rol da `UnboundLocalError`.

#### Paso 6. Ruta `create_document`

1. `@app.route(_BASE_URL, methods=["POST"])`
2. `@guard.require_authentication`
3. `def create_document():`
4. `cuerpo = request.get_json()`
5. `dto = DocumentCreateDTO.model_validate(cuerpo)` (inválido → 400; por ejemplo `document_lines` vacío o `quantity` ≤ 0)
6. `documento = service.create(int(g.current_user["sub"]), dto)`: **primero** el `user_id` (del token), **después** el DTO
7. `return jsonify(documento.model_dump(mode="json")), 201`

Si algún `item_id` de las líneas no existe, el servicio lanza `NotFoundError` → 404 y no se guarda nada (una sola transacción).

#### Resumen de rutas (para revisar, no para escribir de aquí)

| Función | URL y método | Guard | Responde |
|---|---|---|---|
| `get_all_documents` | `GET /api/v1/documents` | `require_authentication` | 200 + lista |
| `get_document` | `GET /api/v1/documents/<id>` | `require_authentication` | 200 (404 si no es tuyo) |
| `create_document` | `POST /api/v1/documents` | `require_authentication` | 201 |

#### Errores frecuentes

| Síntoma | Causa |
|---|---|
| `NameError: name 'g' is not defined` | Falta `g` en el import de `flask` |
| `500` con `ValueError: invalid literal for int()` | `g.current_user` no trae `sub` numérico: revisa el payload en `login` |
| `UnboundLocalError` en `get_all_documents` o `get_document` | La variable (`documentos` / `user_id`) se asigna solo en una rama del `if` |
| Un usuario normal ve documentos de otros | Pasaste `None` como `user_id` siempre, o comparaste mal el rol (`"admin"` escrito a mano con otra mayúscula, en vez de `Role.ADMIN`) |
| El documento se crea a nombre de otro usuario | Tomaste el `user_id` del body en vez del token |
| `405 Method Not Allowed` en `PUT`/`DELETE` | Es lo esperado: los documentos son inmutables |

**Verificación:** en "Validaciones de esta sección" (más abajo), archivo `routes/document_routes.py`.

---

### Archivo 6: `app.py` (ya existe; se amplía)

Los cinco archivos de rutas solo **definen** funciones `register_*`; ninguna se ejecuta hasta que `app.py` las llama. Sin este paso, `python app.py` arranca sin errores pero **todas las URLs dan 404**. Abre `app.py` y haz estos cambios (el orden final completo está en la sección 12):

| Qué agregas | Dónde va en `app.py` | De dónde sale lo que pasas |
|---|---|---|
| Imports de las rutas (paso 1) | Con los demás imports propios, arriba | — |
| `register_error_handlers(app)` (paso 2) | **Fuera del `if`**, justo debajo de `app = Flask(__name__)` | `app` |
| `guard = ...` (paso 3) | **Dentro del `if`**, debajo de los cuatro servicios y encima de `app.run(...)` | `access_verifier` (sección 7) |
| Las cuatro llamadas `register_*_routes(...)` (paso 4) | **Dentro del `if`**, debajo del `guard` y encima de `app.run(...)` | `app`, los servicios y `guard` |

#### Paso 1. Imports

En el bloque de imports propios, agrega:

| Import | Lo usa |
|---|---|
| `from routes.error_handlers import register_error_handlers` | Paso 2 (si ya lo hiciste en el Archivo 1, no lo repitas) |
| `from routes.decorators import AuthenticationGuard` | Paso 3 |
| `from routes.user_routes import register_user_routes` | Paso 4 |
| `from routes.authentication_routes import register_authentication_routes` | Paso 4 |
| `from routes.item_routes import register_item_routes` | Paso 4 |
| `from routes.document_routes import register_document_routes` | Paso 4 |

#### Paso 2. Manejadores de errores (fuera del `if`)

Si no lo hiciste en el Archivo 1: debajo de `app = Flask(__name__)`, en el margen izquierdo, escribe `register_error_handlers(app)`. Va **antes** de las rutas.

#### Paso 3. Crear el guard (dentro del `if`)

Dentro de `if __name__ == "__main__":`, con 4 espacios, debajo de los servicios, escribe `guard = AuthenticationGuard(access_verifier)`. Recibe **solo** el verificador de access (sección 10). Si lo escribes antes de que existan `access_verifier` (sección 7), da `NameError`.

#### Paso 4. Registrar las rutas (dentro del `if`)

Debajo del `guard`, con 4 espacios, una llamada por línea, en este orden y **encima de `app.run(...)`**:

1. `register_user_routes(app, user_service, guard)`
2. `register_authentication_routes(app, authentication_service)` (sin `guard`: sus rutas son públicas)
3. `register_item_routes(app, item_service, guard)`
4. `register_document_routes(app, document_service, guard)`

Puedes agregar cada línea justo después de terminar su archivo (así lo hace "Pruébalo ahora" en las validaciones) o las cuatro al final de esta sección.

**Verificación:** arranca con `F5`. La consola no debe mostrar `ImportError` ni `NameError`. Luego `GET /api/v1/items` sin header `Authorization` debe responder `401` (si responde `404`, falta una llamada del paso 4 o quedó debajo de `app.run(...)`).

#### Errores frecuentes

| Síntoma | Causa |
|---|---|
| Todas las URLs dan `404` | Falta el paso 4, `register_*` está importado pero no llamado, o la llamada quedó **debajo** de `app.run(...)` (nunca se ejecuta) o **fuera** del `if` |
| `NameError: name 'guard' is not defined` | El paso 3 está debajo de las llamadas del paso 4 |
| `NameError: name 'access_verifier' is not defined` | El paso 3 va antes de crear los verificadores (sección 7) |
| `TypeError: register_authentication_routes() takes 2 positional arguments but 3 were given` | Le pasaste `guard`; esa función solo recibe `app` y el servicio |
| `AssertionError: View function mapping is overwriting an existing endpoint function` | Llamaste dos veces la misma `register_*` |

---

### Validaciones de esta sección

#### Archivo 1: `routes/error_handlers.py`

_Paso: 3. Función `register_error_handlers_

**Pruébalo ahora** (todavía sin rutas de dominio). En `app.py`:

1. Agrega `from routes.error_handlers import register_error_handlers`.
2. Justo debajo de `app = Flask(__name__)` (fuera del `if`, margen izquierdo), escribe `register_error_handlers(app)`. Va **antes** de las rutas.

Ejecuta con `F5` y prueba:

| Petición | Respuesta esperada |
|---|---|
| `GET /health` | 200 `{"status":"ok"}` |
| `GET /no-existe` | 404 con `{"error": "..."}` (JSON, no la página HTML de Flask) |
| `POST /health` | 405 con `{"error": "..."}` |

#### Archivo 2: `routes/user_routes.py`

_Paso: 3. Función `register_user_routes_

**Pruébalo ahora.** En `app.py`: agrega `from routes.user_routes import register_user_routes` y, **dentro del `if`**, debajo de los servicios y encima de `app.run(...)`, `register_user_routes(app, user_service, guard)`. Para que exista `guard`, agrega el import `from routes.decorators import AuthenticationGuard` y, dentro del `if` **antes** de esa llamada (debajo de los servicios), `guard = AuthenticationGuard(access_verifier)`. Ejecuta con `F5`:

| # | Petición | Respuesta esperada |
|---|---|---|
| 1 | `POST /api/v1/users` con `{"username":"ana","password":"secreto123"}` | 201 con `id`, `username` = `ana` y `role` = `user`; **sin** `password` |
| 2 | El mismo body otra vez | 409 con `{"error": "<mensaje de ConflictError>"}` |
| 3 | Body con `"role": "admin"` añadido | 400 con `{"error": "Datos inválidos", "details": [{"loc": ["role"], "msg": "Extra inputs are not permitted", "type": "extra_forbidden"}]}` (el orden de las claves puede variar; no aparece lo que escribiste) |
| 4 | `{"username":"x","password":"corta"}` | 400 con `details` que nombran `username` y `password` |
| 5 | `POST` con el body pero sin el header `Content-Type: application/json` | 415 |
| 6 | `GET /api/v1/users` sin header | 401 |

#### Archivo 3: `routes/authentication_routes.py`

_Paso: 3. Función `register_authentication_routes_

**Pruébalo ahora.** En `app.py`: agrega `from routes.authentication_routes import register_authentication_routes` y, dentro del `if` y encima de `app.run(...)`, `register_authentication_routes(app, authentication_service)`. Ejecuta con `F5`:

| # | Petición | Respuesta esperada |
|---|---|---|
| 1 | `POST /api/v1/login` con `{"username":"ana","password":"secreto123"}` | 200 con `access_token`, `refresh_token` y `token_type` = `Bearer` |
| 2 | Contraseña mala | 401 |
| 3 | Usuario inexistente | 401 con el **mismo** `error` que en la fila 2 |
| 4 | `GET /api/v1/users` con `Authorization: Bearer <access_token de ana>` | 403 (rol `user`) |
| 5 | `GET /api/v1/users` sin header | 401 |
| 6 | `POST /api/v1/refresh` con `{"refresh_token": "<el de la fila 1>"}` | 200 con un par nuevo |
| 7 | La fila 6 otra vez con el mismo refresh token | 401 |
| 8 | Crea otro usuario (`POST /api/v1/users`, `{"username":"beto","password":"secreto123"}`) y anota su `id` (`<id_beto>`). Luego `PUT /api/v1/users/<id_beto>` con el access token de ana y `{"password":"nueva12345"}` | 403 (ana no es beto ni admin) |
| 9 | `PUT /api/v1/users/<id_de_ana>` con el access token de ana y `{"password":"nueva12345"}` | 200 (puede cambiar la suya) |
| 10 | `PUT /api/v1/users/<id_beto>` sin header `Authorization` | 401 |
| 8 | `POST /api/v1/logout` con el refresh token **nuevo** de la fila 6 | 204 sin cuerpo |

#### Archivo 4: `routes/item_routes.py`

**Pruébalo ahora.** En `app.py`: `from routes.item_routes import register_item_routes` y, dentro del `if` y encima de `app.run(...)`, `register_item_routes(app, item_service, guard)`. Las rutas de administrador necesitan un admin: haz primero la sección 13 y vuelve.

| # | Petición | Respuesta esperada |
|---|---|---|
| 1 | `GET /api/v1/items` sin header | 401 |
| 2 | `GET /api/v1/items` con el access token de `ana` | 200 `[]` |
| 3 | `POST /api/v1/items` con el token de `ana` | 403 |
| 4 | `POST /api/v1/items` con el token del admin y `{"name":"Mouse","price":10.5}` | 201 con `id`, `name`, `price` |
| 5 | `PUT /api/v1/items/<id>` con admin y `{"price":12}` | 200; `name` sin cambios |
| 6 | `GET /api/v1/items/999999` con cualquier token válido | 404 |
| 7 | `GET /api/v1/items` usando el **refresh** token como access | 401 |
| 8 | `DELETE /api/v1/items/<id>` con admin | 204 |

#### Archivo 5: `routes/document_routes.py`

**Pruébalo ahora.** En `app.py`: `from routes.document_routes import register_document_routes` y, dentro del `if` y encima de `app.run(...)`, `register_document_routes(app, document_service, guard)`. Las pruebas completas están en la sección 14.

### Patrón: recurso con dueño que se edita y se borra (`PUT` / `DELETE`)

`Document` es inmutable, pero casi cualquier otra entidad con dueño (contactos, direcciones, pedidos...) se edita y se borra. Este patrón sirve para **todas**, sea cual sea su nombre: llámala `Recurso` (su tabla tiene una columna `user_id` con el dueño). Se implementa en dos archivos que deben decir **lo mismo** (servicio, sección 9; rutas, esta sección).

**Paso 0. Decide la tabla de permisos antes de programar.** Una fila por operación; nada se "da por entendido":

| Operación | Dueño | Admin | Otro usuario normal |
|---|---|---|---|
| Leer uno (`GET`) | Sí | Sí, de cualquiera | 404 |
| Editar (`PUT`) | Sí | **Se decide aquí** (sí o no) | 404 |
| Borrar (`DELETE`) | Sí | **Se decide aquí** (sí o no) | 404 |

- La columna "Admin" no se asume: sale del requisito del ejercicio. Si el requisito dice que el admin administra los datos de todos, es "sí" en las tres filas; si dice que solo ve, "no" en `PUT`. Si el requisito no lo dice, pregúntalo antes de escribir.
- Un recurso ajeno da **404** y no 403, para no revelar que existe (igual que `get_document`).
- Esta guía deja a `admin` con "sí" en las tres filas. Si tu tabla dice "no" en alguna, esa operación **no** pasa `None` para el admin: pasa también su propio `sub` (así se comporta como cualquier dueño) o la ruta lleva `require_role`.

**Paso 1. Servicio: método `update(self, recurso_id: int, data: RecursoUpdateDTO, user_id: int | None = None) -> RecursoDTO`.** Escríbelo con la misma regla que `get_by_id`:

1. Abre `with self._uow_factory() as uow:`.
2. `recurso = uow.recursos.get_by_id(recurso_id)` (lanza `NotFoundError` si no existe).
3. `if user_id is not None and recurso.user_id != user_id:` y, una sangría más adentro, `raise NotFoundError()`. `user_id=None` significa "no compruebes el dueño" (lo usa el admin); el servicio **no conoce roles**.
4. `actualizado = uow.recursos.update(recurso_id, data.model_dump(exclude_unset=True))`.
5. `uow.commit()`.
6. `return RecursoDTO.model_validate(actualizado)` (dentro del `with`).

**Paso 2. Servicio: método `delete(self, recurso_id: int, user_id: int | None = None) -> None`.**

1. Abre el `with`.
2. `recurso = uow.recursos.get_by_id(recurso_id)`.
3. Misma comparación del paso 1.3.
4. `uow.recursos.delete(recurso_id)`.
5. `uow.commit()`.

**Por qué la comprobación va en el servicio y no en la ruta:** si la ruta pregunta "¿es tuyo?" con una llamada y luego llama a `update` con otra, hay dos transacciones separadas, y cualquier ruta nueva que olvide la pregunta deja el hueco abierto. Con la comparación dentro del servicio, **ningún** camino puede saltársela.

**Paso 3. Ruta `update_recurso` (`PUT /api/v1/recursos/<int:recurso_id>`).** Decoradores: `@app.route(..., methods=["PUT"])` y `@guard.require_authentication` (**no** `require_role`: los dueños también entran).

1. Si `g.current_user["role"] == Role.ADMIN`: `user_id = None`.
2. `else:` (misma columna que el `if`): `user_id = int(g.current_user["sub"])`.
3. `req = request.get_json()`.
4. `data = RecursoUpdateDTO.model_validate(req)`.
5. `recurso = service.update(recurso_id, data, user_id)`.
6. `return jsonify(recurso.model_dump(mode="json")), 200`.

**Paso 4. Ruta `delete_recurso` (`DELETE`).** Mismos decoradores y los mismos pasos 1 y 2 del paso 3; luego:

1. `service.delete(recurso_id, user_id)`.
2. **`return "", 204`**. No lo omitas: la función sin `return` devuelve `None`, Flask lanza `TypeError: The view function for 'delete_recurso' did not return a valid response. The function either returned None or ended without a return statement.` y el cliente recibe un **500 aunque el borrado ya se hizo y está confirmado** (el `commit` ocurrió dentro del servicio, antes del error). Toda ruta, también las que "no devuelven nada", termina en `return`.

**Verificación** (con dos usuarios normales `ana` y `beto`, un admin, y un recurso de `ana`):

| # | Qué haces | Resultado esperado |
|---|---|---|
| 1 | `PUT` del recurso de `ana` con su token | 200 con los datos cambiados |
| 2 | `PUT` del mismo recurso con el token de `beto` | 404; el dato **no** cambió |
| 3 | `PUT` con el token del admin | 200 (si tu tabla del paso 0 dice "sí") |
| 4 | `PUT` sin token | 401 |
| 5 | `DELETE` del recurso con el token de `beto` | 404; el recurso sigue existiendo |
| 6 | `DELETE` con el token de `ana` | 204 sin cuerpo; un `GET` posterior da 404 |
| 7 | `DELETE` con el token del admin sobre un recurso de `ana` (créalo de nuevo) | 204 (si tu tabla dice "sí") |

### Errores frecuentes de toda la sección

| Mensaje / síntoma | Archivo | Causa probable |
|---|---|---|
| `500` con `TypeError: The view function for '...' did not return a valid response` aunque el dato sí se borró/cambió | Cualquier ruta (típico: `DELETE`) | Falta el `return` al final de la función de la ruta (`return "", 204`) |
| Un usuario normal edita o borra datos de otro | Rutas y servicios del recurso con dueño | La ruta pasó `user_id=None` a un usuario normal, o el servicio no compara `recurso.user_id` con `user_id` |
| El admin no puede editar/borrar (o sí puede y no debería) | Rutas del recurso con dueño | La rama del admin no coincide con la tabla del paso 0: revisa qué `user_id` pasa cada rol |
| `404` en una ruta que sí escribiste | Cualquiera | Falta llamar `register_*_routes(app, ...)` en `app.py`, o la URL no coincide (barra final, prefijo `/api/v1`) |
| `415 Unsupported Media Type` | Rutas con body | La petición no lleva `Content-Type: application/json` |
| `400` sin `details` y mensaje genérico de Flask | Rutas con body | El JSON está mal formado (comas, comillas) |
| `405 Method Not Allowed` | Cualquiera | `@app.route` no incluye ese método en `methods=[...]` |
| Los 404/405 salen como 500 | `error_handlers.py` | Falta el manejador de `HTTPException` |
| Los errores de dominio salen como 500 | `error_handlers.py` | No se llamó `register_error_handlers(app)` en `app.py`, o la clase registrada no es `AppError` |
| `TypeError: Object of type ValueError is not JSON serializable` al validar | `error_handlers.py` | Falta `include_context=False` en `errors(...)` |
| La respuesta de un 400 incluye la contraseña | `error_handlers.py` | Falta `include_input=False` |
| `TypeError: Object of type XDTO is not JSON serializable` | Cualquiera | Se pasó el DTO directo a `jsonify`: usa `dto.model_dump(mode="json")` |
| Fechas con formato `Thu, 15 Jan 2026 ...` | Cualquiera | Falta `mode="json"` en `model_dump` |
| `AssertionError: ... overwriting an existing endpoint function` | Cualquiera | Falta `@wraps` en el guard, o dos funciones de ruta con el mismo nombre en el mismo archivo |
| La ruta no pide token | Cualquiera | El guard quedó **encima** de `@app.route` (orden invertido) |
| `500` con `ValueError: invalid literal for int()` en una ruta | `document_routes.py` | `g.current_user` no trae `sub` numérico: revisa el payload en `login` |

---

## 12. Composition root (`app.py`): versión final

**Qué es:** el **único** archivo que conoce las clases concretas. Crea las piezas y se las pasa a las capas inferiores (inyección de dependencias). No contiene lógica de negocio.

**Qué vas a hacer:** nada nuevo. `app.py` lo fuiste construyendo en las secciones 1, 3, 7, 8, 9 y 11. Aquí se **revisa el orden** y se comprueba que funciona.

**Cómo está dividido (sección 1):** una zona de **definiciones** fuera del `if` y una zona de **armado** dentro de `if __name__ == "__main__":`. Esta es la versión final de arriba hacia abajo (si tu `app.py` la respeta, funciona; cada línea indica de qué sección viene):

**Zona 1: fuera del `if` (margen izquierdo)**

| # | Bloque | Sección |
|---|---|---|
| 1 | Imports (biblioteca estándar, externas, propias) | 1 a 11 |
| 2 | `BASE_DIR`, `JWT_ISSUER`, `JWT_AUDIENCE` y las funciones `get_int_env` y `read_key` | 7 |
| 3 | `app = Flask(__name__)` | 1 |
| 4 | `register_error_handlers(app)` | 11 |
| 5 | La ruta `/health` | 1 |

**Zona 2: dentro de `if __name__ == "__main__":` (4 espacios)**

| # | Bloque | Sección |
|---|---|---|
| 6 | `load_dotenv()` | 1 |
| 7 | `hasher`, `private_key`, `public_key` | 7 |
| 8 | `access_signer`, `refresh_signer`, `access_verifier`, `refresh_verifier` (dos pares sobre el mismo par de llaves: access corto, refresh largo) | 7 |
| 9 | `engine = create_db_engine(os.getenv("DATABASE_URL"))`, `session_factory = create_session_factory(engine)` y `uow_factory = partial(UnitOfWork, session_factory)` | 8 |
| 10 | Los cuatro servicios: `item_service`, `user_service`, `authentication_service`, `document_service` | 9 |
| 11 | `guard = AuthenticationGuard(access_verifier)` | 11 |
| 12 | `register_user_routes(app, user_service, guard)`, `register_authentication_routes(app, authentication_service)`, `register_item_routes(app, item_service, guard)`, `register_document_routes(app, document_service, guard)` | 11 |
| 13 | `app.run(debug=True, use_reloader=False)` (siempre la **última** línea) | 1 |

**Reglas:**

- **Qué va dentro del `if` y por qué:** todo lo que lee el `.env`, abre la base de datos, lee las llaves o crea objetos con ellas. Así, importar `app.py` desde otro archivo (por ejemplo, un script de comprobación) no ejecuta nada de eso. Lo que va fuera son solo definiciones (constantes, funciones) y la `app` con su manejo de errores.
- **Orden dentro del `if`:** cada línea usa variables de las anteriores (`guard` necesita `access_verifier`; las rutas necesitan los servicios y el `guard`). Si una está debajo de quien la usa, da `NameError`.
- **`app.run` va al final:** no devuelve hasta que paras el servidor; lo que escribas debajo no se ejecuta.
- El guard recibe **solo** el verificador de access; el servicio de autenticación recibe el firmador de access, y el firmador y el verificador de refresh. Así un refresh token no sirve como access token y viceversa.
- Con este diseño las rutas solo existen al arrancar con `python app.py` o `F5`. Otros arranques (`flask run`, `gunicorn app:app`) no ejecutan el `if` y todas las URLs darían 404.
- `/health` puede quedarse aquí (es habitual en producción para balanceadores y monitores).

### Validaciones de esta sección

#### General

**Verificación:**

1. Ejecuta con `F5`: arranca con `Running on http://127.0.0.1:5000` y `GET /health` responde `{"status":"ok"}`.
2. Con el servidor en marcha, `GET /api/v1/items` sin header `Authorization` responde `401` (si da `404`, esa ruta no se registró: revisa la zona 2).
3. En una consola de Python, `import app` no debe imprimir nada, no debe conectarse a la base ni dar error, aunque borres temporalmente el `.env`: confirma que nada pesado quedó fuera del `if`.

**Errores frecuentes**

| Mensaje / síntoma | Causa probable |
|---|---|
| `NameError: name 'guard' is not defined` | `guard` se crea **después** de usarlo en un `register_*` (orden de la zona 2) |
| `NameError: name 'uow_factory' is not defined` | Los servicios se crean antes que la `uow_factory` |
| Una ruta da `404` | Su `register_*` falta, quedó **debajo** de `app.run(...)` o **fuera** del `if __name__ == "__main__":` |
| `ImportError` circular al arrancar | Alguna capa importa de una capa superior (revisa la regla de dependencias de la sección 0) |

---

## 13. Bootstrap del primer admin

**Problema:** los usuarios nuevos siempre reciben el rol `user` (el cliente no puede elegirlo). Pero alguien debe ser el primer administrador. El camino seguro es hacerlo **fuera** de la API.

**Antes de empezar:** sección 11 (Archivo 2) terminada y el servidor en marcha.

**Forma más simple (SQL):**

1. Crea el usuario normalmente: `POST /api/v1/users` con `{"username":"admin","password":"clave-segura-123"}`. Responde 201 con `role` = `user`.
2. Abre `psql` conectado a tu base.
3. Promuévelo: `UPDATE "user" SET role = 'admin' WHERE username = 'admin';`. Debe responder `UPDATE 1`; si dice `UPDATE 0`, el `username` no coincide.
4. Comprueba: `SELECT username, role FROM "user" WHERE username = 'admin';` debe mostrar una fila con `admin` en las dos columnas.
5. **Vuelve a hacer `login`** con ese usuario: el access token anterior conserva el rol viejo hasta que expire (y el refresh ya usado no sirve: usa el par nuevo del `login`).
6. Comprueba con el access token nuevo: `GET /api/v1/users` debe responder **200** (con `ana` y `admin` en la lista), no 403.

**Alternativa: script `create_admin.py` en la raíz**, ejecutado a mano una sola vez. Escríbelo en este orden:

1. Imports: `os`, `functools.partial`, `dotenv.load_dotenv`, `infrastructure.db` (`create_db_engine`, `create_session_factory`), `infrastructure.password_hasher.WerkzeugPasswordHasher`, `repositories.unit_of_work.UnitOfWork`, `dtos.user_dto.UserCreateDTO`, `services.user_service.UserService` y `roles.Role`.
2. `load_dotenv()`, y crea `engine`, `session_factory` y `uow_factory` como en `app.py`.
3. `service = UserService(uow_factory, WerkzeugPasswordHasher())`.
4. `service.create(UserCreateDTO(username="admin", password=<la clave>))`. Lee la clave de una variable de entorno o `input()`; nunca la escribas en el archivo.
5. `with uow_factory() as uow:` y, dentro: `user = uow.users.get_by_username("admin")`, `user.role = Role.ADMIN.value` y `uow.commit()`. Se asigna el atributo directamente porque `role` **no** está en `updatable` del repositorio (a propósito): SQLAlchemy detecta el cambio en el objeto y lo guarda en el `commit`.

**Regla:** nunca expongas una ruta pública que cree administradores.

---

## 14. Verificación y orden de pruebas manuales

**Antes de empezar:**

- Base **vacía** (si hiciste las pruebas anteriores, aplica la limpieza de la sección 9).
- Servidor en marcha (`F5`) y Postman o Insomnia con una variable para cada token.
- Para las rutas protegidas, envía el header `Authorization: Bearer <access_token>`.
- Dos ítems de ejemplo de precio `10.50` y `5.00` (los creas en la fila 11).

Cada fila: **qué enviar** y **qué debe responder**. Hazlas en orden: las siguientes usan datos de las anteriores.

| # | Petición | Respuesta esperada |
|---|---|---|
| 1 | `GET /health` | 200 `{"status":"ok"}` |
| 2 | `POST /api/v1/users` `{"username":"ana","password":"secreto123"}` | 201 (`UserDTO` sin `password`, con `role` = `user`) |
| 3 | Repetir la 2 | 409 |
| 4 | `POST /api/v1/users` con `"role":"admin"` añadido | 400 |
| 5 | `POST /api/v1/login` correcto | 200 con `access_token` y `refresh_token` |
| 6 | `POST /api/v1/login` con contraseña mala **y** con usuario inexistente | 401 con el **mismo** mensaje |
| 7 | `GET /api/v1/items` sin header | 401 |
| 8 | `GET /api/v1/items` con el access token de `ana` | 200 `[]` |
| 9 | `GET /api/v1/items` usando el **refresh** token como access | 401 |
| 10 | `POST /api/v1/items` con el token de `ana` | 403 |
| 11 | Promover un admin (sección 13), login, y con su token: `POST /api/v1/items` con `{"name":"A","price":10.5}` y con `{"name":"B","price":5}` | 201 las dos |
| 12 | `POST /api/v1/refresh` con el refresh token de `ana` | 200 (par nuevo) |
| 13 | `POST /api/v1/refresh` con el **mismo** refresh otra vez | 401 |
| 14 | `POST /api/v1/refresh` con el refresh **nuevo** de la fila 12 | 401 (la reutilización revocó todos los del usuario) |
| 15 | Login de `ana` otra vez; `POST /api/v1/logout` con su refresh; repetirlo | 204 las dos veces |
| 16 | `POST /api/v1/logout` con `{"refresh_token":"abc"}` | 401 |
| 17 | Como `ana`: `POST /api/v1/documents` con `{"number":"D-001","created_date":"2026-01-15T10:00:00Z","description":"prueba","document_lines":[{"item_id":<A>,"quantity":2},{"item_id":<B>,"quantity":1}]}` | 201; `total_amount` = `"26.00"`; las dos líneas con `price` `"10.50"` y `"5.00"`, `amount` `"21.00"` y `"5.00"`; `user_id` = el id de `ana` |
| 18 | La 17 con `"user_id"`, `"total_amount"` o `"price"` (en una línea) añadido | 400 |
| 19 | La 17 con `"document_lines": []` | 400 |
| 20 | La 17 con un `item_id` inexistente | 404 (y `GET /api/v1/documents` como admin sigue mostrando solo 1 documento) |
| 21 | Cambia el precio del ítem A (admin, `PUT`) y consulta el documento de la 17 | El `price` de la línea sigue siendo `"10.50"` (snapshot) |
| 22 | Crea un segundo usuario `beto`, haz login y pide `GET /api/v1/documents/<id de la 17>` | 404 (no 403) |
| 23 | `GET /api/v1/documents` como admin / como `ana` / como `beto` | 1 documento / 1 documento / `[]` |
| 24 | `GET /api/v1/documents/<id>` como admin | 200 |
| 25 | `PUT` o `DELETE` sobre `/api/v1/documents/<id>` | 405 |

Cuando todo funcione, automatiza con `pytest` (fixtures para la app, una base de datos de prueba y los tokens; el cliente de pruebas se obtiene con `app.test_client()`) y agrega linting (ruff) y tipado (mypy o pyright).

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
- [ ] Lo que el servidor puede decidir (rol, `user_id`, totales, precios) nunca se acepta del body.
- [ ] Los errores de validación no devuelven lo que escribió el cliente.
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
9. Servicios (ítems → usuarios → autenticación → documentos).
10. Guard de autenticación/autorización.
11. Manejadores de error + rutas.
12. `app.py` (composición).
13. Bootstrap del admin.
14. Pruebas manuales → tests automáticos.
