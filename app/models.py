import re
import unicodedata

from sqlalchemy import Boolean, CheckConstraint, Column, DateTime, Float, ForeignKey, Index, Integer, LargeBinary, Numeric, String, Text, UniqueConstraint, event, func, inspect as sa_inspect, or_, text
from sqlalchemy.orm import deferred, relationship

from app import i18n, pii
from app.contactos import MENSAJE_EMAIL_INVALIDO
from app.database import Base
from app.paises import PAIS_DEFECTO
from app.utils import utcnow

ROLE_ADMIN = "admin"
ROLE_ORG_ADMIN = "org_admin"  # administración multi-conjunto dentro de una misma Organización (#467)
ROLES = (ROLE_ADMIN, "guarda", "residente", "piscina")
ROLE_SUPERADMIN = "superadmin"  # plataforma: crea organizaciones, conjuntos y admins; sin datos operativos
ROLES_ADMIN_CONJUNTO = frozenset({ROLE_ADMIN, ROLE_ORG_ADMIN})
ROLES_2FA_OBLIGATORIO = frozenset({ROLE_ADMIN, ROLE_ORG_ADMIN, ROLE_SUPERADMIN})
CODIGO_PLATAFORMA = "plataforma"  # código reservado del login del superadministrador
HORAS_INVITACION = 72  # vigencia del enlace de un solo uso que define la clave del admin invitado


def generar_codigo_organizacion(nombre: str, org_id: int) -> str:
    """Genera un código único estable `org-<slug>-<id>` para login de `org_admin`."""
    norm = normalizar_busqueda_institucional(nombre)
    slug = re.sub(r"[^a-z0-9]+", "-", norm).strip("-")
    sufijo = f"-{int(org_id)}"
    prefijo = "org-"
    max_slug = 40 - len(prefijo) - len(sufijo)
    slug = slug[:max_slug].strip("-")
    if not slug:
        return f"org-{int(org_id)}"
    return f"{prefijo}{slug}{sufijo}"

# Nombre de usuario en snake_case: minúsculas y dígitos, palabras separadas por
# un único guion bajo, sin guiones bajos al inicio, al final ni seguidos.
USUARIO_RE = re.compile(r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$")


MENSAJES_ERROR_USUARIO = {
    "clave_corta": "error.usuario.clave_corta",
    "nombres_obligatorios": "error.usuario.nombres_obligatorios",
    "nombres_largos": "error.usuario.nombres_largos",
    "ubicacion_larga": "error.usuario.ubicacion_larga",
    "conjunto_invalido": "error.usuario.conjunto_invalido",
    "rol_invalido": "error.usuario.rol_invalido",
    "residente_ubicacion": "error.usuario.residente_ubicacion",
    "username_longitud": "error.usuario.username_longitud",
    "username_formato": "error.usuario.username_formato",
    "username_duplicado": "error.usuario.username_duplicado",
    "email_invalido": MENSAJE_EMAIL_INVALIDO,
}


class UsuarioInvalido(ValueError):
    """Error de validación con un código estable para traducirlo en la API."""

    def __init__(
        self,
        codigo: str,
        *,
        clave: str | None = None,
        parametros: dict | None = None,
    ):
        clave = clave or MENSAJES_ERROR_USUARIO.get(codigo, "error.usuario.generico")
        super().__init__(clave)
        self.codigo = codigo
        self.clave = clave
        self.parametros = parametros or {}


def validar_usuario(valor: str) -> str:
    """Normaliza a minúsculas y valida el snake_case; levanta UsuarioInvalido."""
    usuario = (valor or "").strip().lower()
    if not 3 <= len(usuario) <= 50:
        raise UsuarioInvalido("username_longitud")
    if not USUARIO_RE.fullmatch(usuario):
        raise UsuarioInvalido("username_formato")
    return usuario


VISITOR_ROLES = (
    "visitante",
    "familiar",
    "domiciliario",
    "trabajador",
    "servicio",
    "proveedor",
    "salud",
    "mascotas",
    "otro",
)


def etiqueta_rol_visitante(rol: str | None, otro: str | None = None) -> str:
    """Etiqueta legible del rol; «Otro» conserva el detalle escrito."""
    if rol == "otro" and otro:
        return i18n.t("visitante.rol.otro_detalle", texto=otro)
    if rol in VISITOR_ROLES:
        return i18n.t(f"visitante.rol.{rol}")
    return rol or ""
VISIT_STATUS = ("pendiente", "dentro", "finalizada", "cancelada")
ESTADOS_VISITA_FILTRO = VISIT_STATUS + ("vencida",)
VALID_HOURS = (1, 2, 4, 8, 12, 24, 48, 168, 360, 720)  # hasta 30 días: visitas extendidas
PACKAGE_STATUS = ("en_porteria", "entregado", "confirmado", "disputa", "cancelado")
DIAS_FOTO_ENTREGADA = 30
DIAS_FOTO_DOCUMENTO = 365  # 12 meses de retención para fotos de soporte de identidad
DIAS_AUTOCONFIRMACION = 30  # entregado sin confirmar tras 30 días se confirma solo (y dispara recordatorios)
MESES_RETENCION_VISITAS = 12  # SOC2/CC + habeas data: terminales y pendientes vencidas se purgan tras 12 meses
MINUTOS_GRACIA_EDICION = 60  # el guarda puede editar lo suyo durante 1 hora
HORAS_VISITA_MANUAL = 1  # el pase del ingreso manual vale 1 hora; más tiempo = registro del residente


def normalizar_busqueda_institucional(texto: str | None) -> str:
    """Normaliza nombres/códigos institucionales (no PII) para búsqueda indexada (#466)."""
    limpio = " ".join((texto or "").split())
    if not limpio:
        return ""
    return "".join(
        c
        for c in unicodedata.normalize("NFKD", limpio)
        if not unicodedata.combining(c)
    ).lower()


class Organization(Base):
    """Operador de uno o varios conjuntos residenciales (una empresa de seguridad, p. ej.).

    El dueño o administrador del conjunto es su cliente: la empresa de vigilancia
    opera la portería y atiende varios conjuntos en el mismo despliegue de VIE."""

    __tablename__ = "organizations"

    id = Column(Integer, primary_key=True)
    name = Column(String(120), unique=True, nullable=False)
    # Código dedicado para el inicio de sesión de administradores multi-conjunto
    # (`org_admin`, #467). Es único y disjunto de `Conjunto.code` y `plataforma`.
    code = Column(String(40), unique=True, nullable=True, index=True)
    # Nombre normalizado (minúsculas sin tildes, no PII) para búsqueda indexada.
    name_norm = Column(String(200), nullable=True, index=True)
    # Marca base de la organización: aplica a todos sus Conjuntos (pasados,
    # presentes y futuros) mientras el Conjunto no tenga override propio.
    # NULL es la marca VIE por defecto; los slugs válidos se validan en la API.
    tema = Column(String(32), nullable=True)
    logo_sha256 = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    conjuntos = relationship("Conjunto", back_populates="organization")
    org_admins = relationship(
        "User",
        back_populates="organization",
        foreign_keys="User.organization_id",
    )
    marca_logos = relationship(
        "MarcaLogo",
        back_populates="organization",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Conjunto(Base):
    """Unidad operativa y frontera de datos: una portería con sus torres/edificios.

    `code` es lo que se digita al entrar; `tower` sigue siendo la etiqueta interna
    de cada torre dentro del conjunto, no el tenant."""

    __tablename__ = "conjuntos"
    __table_args__ = (
        UniqueConstraint("organization_id", "name", name="uq_conjuntos_org_name"),
        Index("ix_conjuntos_org_name_norm_id", "organization_id", "name_norm", "id"),
    )

    id = Column(Integer, primary_key=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    name_norm = Column(String(200), nullable=True, index=True)
    code = Column(String(40), nullable=False)
    code_norm = Column(String(80), nullable=True, index=True)
    # Código ISO 3166-1 alfa-2 del país donde opera el conjunto. Las reglas
    # dependientes del territorio (celular, documentos, zona horaria) se leen
    # de app/paises.py con este código; los conjuntos existentes quedan en CO.
    # Sin CHECK/validador en el modelo a propósito: la API valida al escribir y
    # un código histórico o deshabilitado debe poder leerse degradando a CO.
    pais = Column(
        String(2),
        nullable=False,
        default=PAIS_DEFECTO,
        server_default=text(f"'{PAIS_DEFECTO}'"),
    )
    # Zona horaria IANA del conjunto (#258). NULL hereda la zona del perfil del
    # país (`Conjunto.pais`). La API valida contra el catálogo curado de
    # app/paises.py; un valor histórico válido se respeta al leer.
    zona_horaria = Column(String(64), nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    # Interruptores por conjunto: WhatsApp nace apagado (tiene costo) y correo
    # nace encendido (sin costo por mensaje); los maestros globales viven en
    # IntegrationSetting. Si el maestro o las credenciales faltan, no se envía.
    whatsapp_habilitado = Column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    email_habilitado = Column(
        Boolean, default=True, server_default=text("true"), nullable=False
    )
    # Configuración de residencia (#227): si el conjunto usa torre y cómo se
    # llaman los campos de torre y apartamento en la interfaz.
    usa_torre = Column(Boolean, default=True, server_default=text("true"), nullable=False)
    etiqueta_torre = Column(
        String(40), default="Torre", server_default="Torre", nullable=False
    )
    etiqueta_apartamento = Column(
        String(40), default="Apartamento", server_default="Apartamento", nullable=False
    )
    # Formato de los pases de visita y reclamos de paquete del conjunto (#248).
    # La administración lo elige en /cuenta; aplica a todos los roles.
    # Los valores válidos ('qr'/'barras') se validan en la API y en formato_efectivo;
    # no hay CHECK de base para mantener paridad entre SQLite y PostgreSQL.
    formato_codigo = Column(
        String(10), default="barras", server_default="barras", nullable=False
    )
    # Override opcional de la marca de Organización: NULL hereda la base de
    # Organización (y si tampoco hay base, la marca VIE por defecto).
    tema = Column(String(32), nullable=True)
    logo_sha256 = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    # lazy="joined": el header y el login leen siempre nombre y organización;
    # sin esto cada request pagaba una consulta extra para pintar el conjunto.
    organization = relationship("Organization", back_populates="conjuntos", lazy="joined")
    marca_logos = relationship(
        "MarcaLogo",
        back_populates="conjunto",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    # La ausencia de suscripción significa conjunto legado o creado por
    # plataforma: queda exento. Los conjuntos del flujo de venta siempre tienen
    # una fila y solo operan con el periodo vigente o dentro de la gracia.
    suscripcion = relationship(
        "Suscripcion",
        back_populates="conjunto",
        uselist=False,
        cascade="all, delete-orphan",
    )


# El login busca con `lower(code)`: la unicidad tiene que ser la misma. En una
# base nueva `create_all` crea este índice. En una existente `create_all` no
# toca la tabla; lo asegura `_ensure_schema`, que retira el índice anterior y
# crea el funcional en una sola transacción.
Index("uq_conjuntos_code_lower", func.lower(Conjunto.code), unique=True)


def _sincronizar_org_norm(_mapper, _connection, target: Organization) -> None:
    target.name_norm = normalizar_busqueda_institucional(target.name)


def _sincronizar_conjunto_norm(_mapper, _connection, target: Conjunto) -> None:
    target.name_norm = normalizar_busqueda_institucional(target.name)
    target.code_norm = normalizar_busqueda_institucional(target.code)


event.listen(Organization, "before_insert", _sincronizar_org_norm)
event.listen(Organization, "before_update", _sincronizar_org_norm)
event.listen(Conjunto, "before_insert", _sincronizar_conjunto_norm)
event.listen(Conjunto, "before_update", _sincronizar_conjunto_norm)


class MarcaLogo(Base):
    """Logo binario de una Organización o de un Conjunto.

    El blob vive fuera de las filas que se leen en cada render: Organización y
    Conjunto solo guardan `logo_sha256`, la versión que se usa para construir la
    URL. `imagen` es diferida para no arrastrarla en consultas de página.
    El servidor siempre re-codifica a PNG y sirve `image/png` con `nosniff`.
    """

    __tablename__ = "marca_logos"
    __table_args__ = (
        CheckConstraint(
            "(organization_id IS NOT NULL) <> (conjunto_id IS NOT NULL)",
            name="ck_marca_logos_un_ambito",
        ),
        # El CheckConstraint garantiza que cada fila tiene un solo ámbito:
        # en filas de Organización aplica uq_marca_logos_org_sha y en las de
        # Conjunto aplica uq_marca_logos_conjunto_sha; el NULL de la otra
        # columna no pertenece a este ámbito. `_guardar_logo` también elimina
        # el logo anterior del ámbito antes de insertar.
        UniqueConstraint("organization_id", "sha256", name="uq_marca_logos_org_sha"),
        UniqueConstraint("conjunto_id", "sha256", name="uq_marca_logos_conjunto_sha"),
    )

    id = Column(Integer, primary_key=True)
    organization_id = Column(
        Integer, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True
    )
    conjunto_id = Column(
        Integer, ForeignKey("conjuntos.id", ondelete="CASCADE"), nullable=True, index=True
    )
    sha256 = Column(String(64), nullable=False)
    mime = Column(String(20), nullable=False, default="image/png")
    ancho = Column(Integer, nullable=False)
    alto = Column(Integer, nullable=False)
    tamano = Column(Integer, nullable=False)
    imagen = deferred(Column(LargeBinary, nullable=False))
    storage_key = Column(String(255), nullable=True)
    creado_por_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    creado_at = Column(DateTime, default=utcnow, nullable=False)

    organization = relationship("Organization", back_populates="marca_logos")
    conjunto = relationship("Conjunto", back_populates="marca_logos")


class AuditoriaMarcaOrganizacion(Base):
    """Historial persistente de cambios de marca en Organización.

    `EditLog` exige un `conjunto_id` y se purga con el Conjunto; la marca base
    de Organización puede cambiar sin Conjuntos y debe sobrevivir a la
    retención pagada. Nunca guarda bytes de imagen, solo hashes y slugs.
    """

    __tablename__ = "auditoria_marca_organizacion"

    id = Column(Integer, primary_key=True)
    organization_id = Column(
        Integer,
        ForeignKey("organizations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    actor_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    actor_username = Column(pii.PiiText, nullable=False)
    accion = Column(String(20), nullable=False)  # tema | logo | tema_y_logo
    tema_anterior = Column(String(32), nullable=True)
    tema_nuevo = Column(String(32), nullable=True)
    logo_anterior_sha = Column(String(64), nullable=True)
    logo_nuevo_sha = Column(String(64), nullable=True)
    detalle = Column(Text, nullable=False, default="")
    creado_at = Column(DateTime, default=utcnow, nullable=False)


class User(Base):
    __tablename__ = "users"
    # usuario único por conjunto: el mismo nombre puede existir en dos conjuntos.
    # La unicidad se define aquí para que una base nueva la cree con create_all.
    __table_args__ = (
        Index("uq_users_conjunto_username_hash", "conjunto_id", "username_hash", unique=True),
        Index("ix_users_username_hash", "username_hash"),
        Index("ix_users_conjunto_role_active", "conjunto_id", "role", "active"),
        Index("ix_users_role_conjunto", "role", "conjunto_id"),
        Index(
            "ix_users_developer_mode",
            "id",
            sqlite_where=text("developer_mode = 1"),
            postgresql_where=text("developer_mode IS TRUE"),
        ),
        # Los NULL no colisionan en el índice compuesto: superadmin y org_admin
        # tienen índices parciales separados por rol para evitar colisiones
        # entre organizaciones o contra la plataforma (#467).
        Index(
            "uq_users_superadmin_username_hash",
            "username_hash",
            unique=True,
            sqlite_where=text("role = 'superadmin' AND conjunto_id IS NULL"),
            postgresql_where=text("role = 'superadmin' AND conjunto_id IS NULL"),
        ),
        Index(
            "uq_users_org_admin_username_hash",
            "organization_id",
            "username_hash",
            unique=True,
            sqlite_where=text("role = 'org_admin' AND conjunto_id IS NULL"),
            postgresql_where=text("role = 'org_admin' AND conjunto_id IS NULL"),
        ),
    )

    id = Column(Integer, primary_key=True)
    username = Column(pii.PiiUsername, nullable=False)
    username_hash = Column(String(64), nullable=False)
    password_hash = Column(String(255), nullable=False)
    nombres = Column(pii.PiiNombres, nullable=False, default="")
    nombres_hash = Column(String(64), index=True)
    apellidos = Column(pii.PiiApellidos, nullable=False, default="")
    apellidos_hash = Column(String(64), index=True)
    role = Column(String(20), nullable=False)  # admin | org_admin | guarda | residente | piscina | superadmin
    # Frontera de datos. NULL en superadmin y en org_admin (cuyo ámbito es `organization_id`
    # y cuyo conjunto activo vive en la cookie firmada sin mutar esta columna).
    conjunto_id = Column(Integer, ForeignKey("conjuntos.id"), index=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True, index=True)
    celular = Column(pii.PiiCelular)  # opcional, con WhatsApp
    celular_hash = Column(String(64), index=True)
    email = Column(pii.PiiEmail)  # opcional, avisos de paquetes por correo
    email_hash = Column(String(64), index=True)
    # Preferencia de idioma para avisos e invitaciones (#315); NULL = sin
    # preferencia guardada, se usa el idioma del request o español.
    idioma = Column(String(5))
    tower = Column(pii.PiiText)
    apartment = Column(pii.PiiText)
    active = Column(Boolean, default=True, nullable=False)
    full_name = Column(pii.PiiText)  # legado: solo se usa para migrar datos viejos
    # 2FA TOTP (SOC2 CC6.1): obligatorio para admin, opcional para el resto
    totp_secret = Column(pii.PiiText)  # secreto base32 cifrado; None = sin 2FA
    totp_enabled = Column(Boolean, default=False, nullable=False)
    totp_backup_hashes = Column(Text)  # JSON con sha256 de códigos de respaldo de un solo uso
    # Sesión única por cuenta (#407): SHA-256 del identificador de la sesión
    # vigente. NULL rechaza las cookies previas al despliegue y las cerradas.
    sesion_hash = Column(String(64), nullable=True)
    # Modo developer (#379): lo habilita superadministración por cuenta; da acceso
    # a la captura de video/logs del restaurador experimental sin cambiar el rol.
    developer_mode = Column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    # Alta pagada de Plan Organización (#475): True únicamente mientras el
    # `org_admin` espera el primer pago aprobado/manual de su lote inicial.
    # Se consume atómicamente en ese primer pago o al intervenir desde `/plataforma`.
    pendiente_activacion_pago = Column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    # Carga perezosa a propósito: `_residente_piscina` bloquea la fila del
    # residente con db.get(..., with_for_update=True); un join externo en *esa*
    # consulta falla en Postgres. Las cargas posteriores de `conjunto` no heredan
    # el FOR UPDATE, así que el header y `etiqueta_totp` pueden leerlas.
    conjunto = relationship("Conjunto")
    organization = relationship(
        "Organization",
        back_populates="org_admins",
        foreign_keys=[organization_id],
    )

    @property
    def nombre_completo(self) -> str:
        return f"{self.nombres} {self.apellidos}".strip()


class Invitation(Base):
    """Enlace de un solo uso que define la clave de un admin: se guarda el hash.

    `used_at` marca que el invitado definió su clave; `revoked_at` marca que la
    plataforma anuló el enlace (desactivar la cuenta o regenerarlo). Son estados
    distintos: solo `used_at` garantiza que la cuenta tenga una clave conocida."""

    __tablename__ = "invitations"
    __table_args__ = (
        Index(
            "ix_invitations_vigentes",
            "user_id",
            "expires_at",
            sqlite_where=text("used_at IS NULL AND revoked_at IS NULL"),
            postgresql_where=text("used_at IS NULL AND revoked_at IS NULL"),
        ),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    used_at = Column(DateTime)
    revoked_at = Column(DateTime)

    user = relationship("User")


class Visit(Base):
    __tablename__ = "visits"
    __table_args__ = (
        Index("ix_visits_resident_id_id", "resident_id", "id"),
        Index("ix_visits_conjunto_status_expires", "conjunto_id", "status", "expires_at"),
        Index("ix_visits_conjunto_entry_at", "conjunto_id", "entry_at"),
        Index("ix_visits_conjunto_id_id", "conjunto_id", "id"),
        Index("ix_visits_status_expires", "status", "expires_at"),
        Index("ix_visits_status_created", "status", "created_at"),
        Index("ix_visits_entry_guard_id", "entry_guard_id"),
        Index("ix_visits_exit_guard_id", "exit_guard_id"),
    )

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), unique=True, nullable=False, index=True)
    short_code = Column(String(8), unique=True, index=True)  # código corto para digitar en portería
    conjunto_id = Column(Integer, ForeignKey("conjuntos.id"), nullable=False, index=True)
    visitor_name = Column(pii.PiiVisitanteNombre, nullable=False)  # "Nombres Apellidos" para mostrar y buscar
    visitor_name_hash = Column(String(64), index=True)
    visitor_nombres = Column(pii.PiiText)  # dos campos claros: nombres y apellidos por separado
    visitor_apellidos = Column(pii.PiiText)
    visitor_celular = Column(pii.PiiVisitanteCelular)  # obligatorio para crear/editar visitas activas; nullable por las históricas
    visitor_celular_hash = Column(String(64), index=True)
    visitor_email = Column(pii.PiiVisitanteEmail)  # PII cifrada; opcional con celular como alternativa de contacto
    visitor_email_hash = Column(String(64), index=True)
    subject = Column(pii.PiiText, nullable=False)
    id_number = Column(pii.PiiDocumento)
    id_number_hash = Column(String(64), index=True)
    # Documento de identidad: tipo (CC, CE, PAS), método de recepción
    # (manual, pdf417, qr, mrz) y firma HMAC del código escaneado. NULL en
    # registros anteriores equivale a cédula de ciudadanía digitada a mano.
    id_tipo = Column(String(8))
    id_metodo = Column(String(16))
    id_firma = Column(String(64))
    visitor_role = Column(String(20), nullable=False)  # uno de VISITOR_ROLES
    visitor_role_otro = Column(pii.PiiText)  # detalle editable cuando visitor_role == "otro"

    resident_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    tower = Column(pii.PiiText, nullable=False)
    apartment = Column(pii.PiiText, nullable=False)

    status = Column(String(20), default="pendiente", nullable=False)
    manual = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime, default=utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    entry_at = Column(DateTime)
    exit_at = Column(DateTime)
    salida_auto = Column(Boolean, default=False, nullable=False)  # salida marcada al expirar el QR
    entry_guard_id = Column(Integer, ForeignKey("users.id"))
    exit_guard_id = Column(Integer, ForeignKey("users.id"))


def estado_efectivo_visita(status, expires_at, ahora=None):
    """Estado visible de una visita: una `pendiente` con el pase vencido es `vencida`.

    `vencida` no se guarda en `visits.status`; se deriva de `expires_at` con el
    mismo límite `<=` que usan el pase y el escaneo.
    """
    if status == "pendiente" and expires_at is not None:
        if expires_at <= (ahora or utcnow()):
            return "vencida"
    return status


def filtro_estado_visita(query, estado, ahora=None):
    """Aplica un estado efectivo de visita a una consulta SQLAlchemy.

    `estado` debe ser uno de `ESTADOS_VISITA_FILTRO`. Aunque `Visit.expires_at`
    es NOT NULL, un NULL hipotético se trata como `pendiente` (no `vencida`),
    igual que `estado_efectivo_visita`; por eso `vencida` exige `isnot(None)`
    y `pendiente` acepta `IS NULL OR expires_at > ahora`.
    """
    if estado not in ESTADOS_VISITA_FILTRO:
        raise ValueError(f"Estado de visita no válido: {estado!r}")
    ahora = ahora or utcnow()
    if estado == "vencida":
        return query.filter(
            Visit.status == "pendiente",
            Visit.expires_at.isnot(None),
            Visit.expires_at <= ahora,
        )
    if estado == "pendiente":
        return query.filter(
            Visit.status == "pendiente",
            or_(Visit.expires_at.is_(None), Visit.expires_at > ahora),
        )
    return query.filter(Visit.status == estado)


class Package(Base):
    __tablename__ = "packages"
    __table_args__ = (
        Index(
            "uq_packages_conjunto_clave_contingencia",
            "conjunto_id",
            "clave_contingencia",
            unique=True,
        ),
        # uq_packages_contingencia_guia_porteria debe espejar la condición
        # declarada en _agregar_columnas_contingencia_paquetes (app/main.py).
        Index("ix_packages_conjunto_tercero_estado", "conjunto_id", "tercero", "status"),
        Index("ix_packages_resident_id_id", "resident_id", "id"),
        Index("ix_packages_resident_status_delivered", "resident_id", "status", "delivered_at"),
        Index("ix_packages_conjunto_status_created", "conjunto_id", "status", "created_at"),
        Index("ix_packages_conjunto_status_delivered", "conjunto_id", "status", "delivered_at"),
        Index("ix_packages_conjunto_id_id", "conjunto_id", "id"),
        Index("ix_packages_status_delivered", "status", "delivered_at"),
        Index("ix_packages_status_created", "status", "created_at"),
        Index("ix_packages_photo_delete_after", "photo_delete_after"),
        Index("ix_packages_delivered_by", "delivered_by"),
        Index(
            "uq_packages_contingencia_guia_porteria",
            "conjunto_id",
            "numero_guia",
            unique=True,
            sqlite_where=text(
                "importado_contingencia AND status = 'en_porteria' AND numero_guia IS NOT NULL"
            ),
            postgresql_where=text(
                "importado_contingencia AND status = 'en_porteria' AND numero_guia IS NOT NULL"
            ),
        ),
    )

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), unique=True, nullable=False, index=True)
    short_code = Column(String(8), unique=True, index=True)
    conjunto_id = Column(Integer, ForeignKey("conjuntos.id"), nullable=False, index=True)
    resident_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    description = Column(pii.PiiDescripcion)
    description_hash = Column(String(64), index=True)
    numero_guia = Column(String(40), index=True)  # opcional: código de barras de la etiqueta
    photo = deferred(Column(pii.PiiBinary))
    photo_storage_key = Column(String(255), nullable=True)
    photo_mime = Column(String(40))
    status = Column(String(20), default="en_porteria", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)
    delivered_at = Column(DateTime)
    delivered_by = Column(Integer, ForeignKey("users.id"))
    confirmed_at = Column(DateTime)
    # evidencia de la entrega: "qr" (reclamo firmado escaneado en portería),
    # "codigo" (código corto digitado) o "busqueda" (no registrado hallado por
    # código, nombre, destino, guía, celular o descripción).
    # NULL = entregado antes del registro de métodos (sin exoneración documentada)
    metodo_entrega = Column(String(20))
    photo_delete_after = Column(DateTime)  # la foto se borra sola 30 días tras la entrega

    # Paquete para alguien sin cuenta: se registra con el nombre del destinatario
    # (viene en la etiqueta). Al reclamar, se coteja el nombre con la cédula física
    # y se guarda el número de cédula de quien reclamó como evidencia.
    tercero = Column(Boolean, default=False, nullable=False)
    nombre_tercero = Column(pii.PiiNombreTercero)  # "Nombres Apellidos" del destinatario de la etiqueta
    nombre_tercero_hash = Column(String(64), index=True)
    tercero_nombres = Column(pii.PiiText)
    tercero_apellidos = Column(pii.PiiText)
    # móvil con WhatsApp del destinatario: obligatorio al registrar o editar un
    # tercero en portería; nullable para los paquetes históricos sin número.
    tercero_celular = Column(pii.PiiTerceroCelular)
    tercero_celular_hash = Column(String(64), index=True)
    # correo opcional para enviar el código de reclamo al destinatario sin cuenta
    tercero_email = Column(pii.PiiTerceroEmail)
    tercero_email_hash = Column(String(64), index=True)
    cedula_tercero = Column(pii.PiiCedulaTercero)  # cédula de quien reclamó, al entregar
    cedula_tercero_hash = Column(String(64), index=True)
    # Tipo, método y firma del documento de quien reclamó (misma semántica que Visit).
    tipo_doc_tercero = Column(String(8))
    metodo_doc_tercero = Column(String(16))
    firma_doc_tercero = Column(String(64))

    # Todo paquete nace con destino asociado: se copia del perfil del residente
    # o se digita de la etiqueta (terceros). Se actualiza al asignar un residente.
    tower = Column(pii.PiiText)
    apartment = Column(pii.PiiText)

    # Resolución de disputa a dos partes: portería (guarda o admin) y residente.
    # El paquete pasa a confirmado solo cuando ambas aceptan.
    resuelta_porteria = Column(Boolean, default=False, nullable=False)
    resuelta_residente = Column(Boolean, default=False, nullable=False)
    resuelta_at = Column(DateTime)

    # Contingencia (#244): el paquete se registró en un CSV durante una caída.
    # `recibido_por` conserva quién lo recibió en portería en el papel;
    # `clave_contingencia` es exclusiva de la importación CSV (marca única o
    # hash determinista) y su índice único es sobre toda la tabla;
    # `importado_contingencia` excluye los recordatorios.
    recibido_por = Column(pii.PiiText)
    importado_contingencia = Column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    clave_contingencia = Column(String(160))


class DocumentEvidencePhoto(Base):
    """Foto de soporte de un documento de identidad, cifrada y con vencimiento.

    Se guarda en una tabla aparte para no exponerla en los listados ni mezclarla
    con la foto del paquete (que tiene retención de 30 días). `entity_type` es
    ``visita`` o ``paquete``; el registro dueño se identifica por su UUID y
    conjunto. `expires_at` fija la retención de 12 meses desde la captura.
    """

    __tablename__ = "document_evidence_photos"
    __table_args__ = (
        UniqueConstraint(
            "conjunto_id", "entity_type", "entity_uuid", name="uq_document_photos_entity"
        ),
        CheckConstraint(
            "entity_type IN ('visita', 'paquete')",
            name="ck_document_photos_entity_type",
        ),
    )

    id = Column(Integer, primary_key=True)
    conjunto_id = Column(Integer, ForeignKey("conjuntos.id", ondelete="CASCADE"), nullable=False, index=True)
    entity_type = Column(String(10), nullable=False)  # visita | paquete
    entity_uuid = Column(String(36), nullable=False)
    image = deferred(Column(LargeBinary, nullable=False))  # JPEG cifrado con Fernet
    storage_key = Column(String(255), nullable=True)
    mime = Column(String(40), nullable=False, default="image/jpeg")
    created_by_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_at = Column(DateTime, default=utcnow, nullable=False)
    expires_at = Column(DateTime, nullable=False, index=True)


class StorageDeleteQueue(Base):
    """Cola transaccional (outbox) de borrados pendientes en Object Storage (#467).

    Garantiza que las purgas de retención (30 días, 6 meses, 12 meses) y
    reemplazos de fotos/logos nunca pierdan claves S3 por un fallo transitorio
    de red al borrar filas en PostgreSQL.
    """

    __tablename__ = "storage_delete_queue"

    id = Column(Integer, primary_key=True)
    storage_key = Column(String(255), nullable=False, index=True)
    intentos = Column(Integer, default=0, nullable=False)
    ultimo_error = Column(String(200), nullable=True)
    creado_at = Column(DateTime, default=utcnow, nullable=False)
    proximo_intento_at = Column(DateTime, default=utcnow, nullable=False, index=True)


class PackageDocumentCheck(Base):
    """Cotejo posterior del documento de quien reclamó un paquete (append-only).

    Cada verificación guarda quién la hizo, cuándo, con qué formato y si
    coincidió con la firma registrada en la entrega. No se sobrescribe: el
    historial completo queda disponible para auditoría y disputas.
    """

    __tablename__ = "package_document_checks"
    id = Column(Integer, primary_key=True)
    conjunto_id = Column(Integer, ForeignKey("conjuntos.id"), nullable=False, index=True)
    package_id = Column(
        Integer, ForeignKey("packages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    package_uuid = Column(String(36), nullable=False, index=True)
    verifier_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    formato = Column(String(16))
    coincide = Column(Boolean, nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)


class NotificationLog(Base):
    """Aviso de un paquete por un canal: una fila por paquete, canal y fecha Bogotá.

    `clave_unica` es la garantía contra dos instancias que intenten avisar lo
    mismo el mismo día. El estado `error` también se usa como reclamo mientras
    el envío está en curso; si el proceso cae, la fila queda así y el barrido
    siguiente puede reintentar al día siguiente. `seco` significa que el canal
    no tiene configuración y no se abrió red."""

    __tablename__ = "notification_logs"
    # Índice único, no solo restricción de tabla: `_ensure_schema` puede
    # reafirmarlo con CREATE UNIQUE INDEX IF NOT EXISTS en bases existentes.
    # El compuesto acelera la consulta de avisos del disparo inmediato.
    __table_args__ = (
        Index("uq_notification_logs_clave_unica", "clave_unica", unique=True),
        Index(
            "ix_notification_logs_paquete_canal_estado",
            "package_id",
            "canal",
            "estado",
        ),
        Index(
            "ix_notification_logs_pkg_estado_enviado",
            "package_id",
            "estado",
            "enviado_at",
        ),
    )

    id = Column(Integer, primary_key=True)
    package_id = Column(Integer, ForeignKey("packages.id", ondelete="CASCADE"), nullable=False, index=True)
    canal = Column(String(20), nullable=False)  # email | whatsapp
    destinatario = Column(pii.PiiText, nullable=False)
    enviado_at = Column(DateTime, default=utcnow, nullable=False)
    estado = Column(String(20), nullable=False)  # enviado | error | seco
    error = Column(pii.PiiText)  # detalle del fallo o del intento en curso
    clave_unica = Column(String(80), nullable=False)  # package_id:canal:YYYY-MM-DD (Bogotá)


class PoolAccess(Base):
    """Registro de piscina: una fila por persona (adulto, niño o invitado).

    El niño siempre entra y sale con su acompañante (vínculo fila-a-fila:
    acompanante_acceso_id apunta a la entrada del adulto, sea residente o
    invitado). El invitado queda ligado a un residente padrino (residente_id).
    """

    __tablename__ = "pool_access"
    __table_args__ = (
        Index("ix_pool_access_conjunto_exit_at", "conjunto_id", "exit_at"),
        Index("ix_pool_access_conjunto_entry_at", "conjunto_id", "entry_at"),
        Index("ix_pool_access_acompanante_id", "acompanante_acceso_id"),
        Index("ix_pool_access_resident_id", "resident_id"),
        Index("ix_pool_access_entry_guard_id", "entry_guard_id"),
        Index("ix_pool_access_exit_guard_id", "exit_guard_id"),
    )

    id = Column(Integer, primary_key=True)
    persona_tipo = Column(String(10), nullable=False)  # adulto | nino | invitado
    conjunto_id = Column(Integer, ForeignKey("conjuntos.id"), nullable=False, index=True)
    resident_id = Column(Integer, ForeignKey("users.id"))  # adulto: él; niño: acompañante; invitado: padrino
    acompanante_acceso_id = Column(Integer, ForeignKey("pool_access.id"))
    menor_nombre = Column(pii.PiiMenorNombre)
    menor_nombre_hash = Column(String(64), index=True)
    menor_edad = Column(Integer)
    invitado_nombre = Column(pii.PiiInvitadoNombre)
    invitado_nombre_hash = Column(String(64), index=True)
    tower = Column(pii.PiiText)  # foto del destino al entrar
    apartment = Column(pii.PiiText)
    entry_at = Column(DateTime, default=utcnow, nullable=False)
    exit_at = Column(DateTime)
    entry_guard_id = Column(Integer, ForeignKey("users.id"))
    exit_guard_id = Column(Integer, ForeignKey("users.id"))


class EditLog(Base):
    """Control de ediciones: qué cambió, quién y cuándo, en datos manuales."""

    __tablename__ = "edit_logs"
    __table_args__ = (
        Index("ix_edit_logs_conjunto_id_id", "conjunto_id", "id"),
        Index("ix_edit_logs_editor_id", "editor_id"),
    )

    id = Column(Integer, primary_key=True)
    conjunto_id = Column(Integer, ForeignKey("conjuntos.id"), nullable=False, index=True)
    entity_type = Column(String(10), nullable=False)  # visita | paquete | usuario | conjunto | csv
    # uuid de visita/paquete, username (hasta 50) o id de conjunto: 80 cubre los tres.
    entity_uuid = Column(String(80), nullable=False, index=True)
    editor_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    creado_at = Column(DateTime, default=utcnow, nullable=False)
    cambios = Column(pii.PiiText, nullable=False)  # resumen legible: "asunto: 'x' → 'y'"

    editor = relationship("User")


class DeveloperCapture(Base):
    """Captura de video/logs del restaurador experimental con IA.

    La fila guarda solo metadatos, etiqueta, logs y estados: el video no se
    persiste en el servidor ni en la base. El navegador lo conserva en el
    equipo de la persona y lo sube únicamente al enviarlo por correo a
    soporte. ``label_status`` y ``email_status`` son independientes: una
    captura puede esperar envío o reintento sin duplicar el video ni perder
    la etiqueta. ``video_key`` y ``sidecar_key`` se conservan para filas de
    versiones anteriores y ya no se escriben.
    """

    __tablename__ = "developer_captures"
    __table_args__ = (
        CheckConstraint(
            "email_status IN ('no_enviado','enviando','enviado','error','no_configurado')",
            name="ck_developer_captures_email_status",
        ),
        CheckConstraint(
            "label_status IN ('pendiente_confirmacion','confirmada','rechazada')",
            name="ck_developer_captures_label_status",
        ),
        Index("ix_developer_captures_user_creado", "user_id", "created_at"),
        Index(
            "ix_developer_captures_sha_label",
            "sha256",
            "label",
            unique=True,
            sqlite_where=text("sha256 IS NOT NULL"),
            postgresql_where=text("sha256 IS NOT NULL"),
        ),
    )

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), unique=True, nullable=False, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    username = Column(pii.PiiText, nullable=False)
    role = Column(String(20), nullable=False)
    conjunto_id = Column(
        Integer, ForeignKey("conjuntos.id", ondelete="SET NULL"), nullable=True, index=True
    )
    label = Column(String(40), nullable=False)
    # Estado de la etiqueta; queda pendiente de confirmación agéntica/curaduría.
    label_status = Column(
        String(24), default="pendiente_confirmacion",
        server_default="pendiente_confirmacion", nullable=False,
    )
    label_source = Column(
        String(16), default="humano", server_default="humano", nullable=False
    )
    label_confidence = Column(Float)
    label_notes = Column(pii.PiiText)
    label_confirmed_by_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    label_confirmed_at = Column(DateTime)
    # Columnas heredadas del almacenamiento en disco del servidor; las filas
    # nuevas las dejan vacías porque el video vive en el equipo local.
    video_key = Column(String(200), nullable=True)
    sidecar_key = Column(String(200), nullable=False, default="", server_default="")
    video_mime = Column(String(80), nullable=True)
    video_size = Column(Integer, nullable=False, default=0, server_default="0")
    sha256 = Column(String(64), nullable=True)
    duration_ms = Column(Integer, nullable=False, default=0, server_default="0")
    # Recorte no destructivo: el video guardado es el original y este rango es
    # el tramo elegido en la revisión para curaduría/ingesta.
    recorte_inicio_ms = Column(Integer)
    recorte_fin_ms = Column(Integer)
    app_version = Column(String(80), nullable=False, default="dev", server_default="dev")
    backend = Column(String(40), nullable=False, default="", server_default="")
    modelos_json = Column(Text, nullable=False, default="[]", server_default="[]")
    umbrales_json = Column(Text, nullable=False, default="{}", server_default="{}")
    # Sidecar reconstruible: logs acotados y metadatos validados del cliente;
    # se cifran en reposo como el resto de contenido de usuario.
    logs_json = Column(pii.PiiText, nullable=False, default="[]", server_default="[]")
    metadata_json = Column(pii.PiiText, nullable=False, default="{}", server_default="{}")
    consentimiento_at = Column(DateTime, nullable=False)
    email_status = Column(
        String(20), default="no_enviado", server_default="no_enviado", nullable=False
    )
    email_enviado_at = Column(DateTime)
    email_message_id = Column(String(200))
    email_error = Column(pii.PiiText)
    ingested_from = Column(
        String(16), default="app", server_default="app", nullable=False
    )
    ingestado_at = Column(DateTime)
    dataset_version = Column(String(40))
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    @property
    def tiene_video(self) -> bool:
        """La captura registra un video, aunque el archivo viva en el equipo local."""
        return bool(self.sha256 or self.video_size or self.video_key)


class DeveloperAccessAudit(Base):
    """Bitácora append-only de quién habilitó o revocó el modo developer.

    No usa ``edit_logs`` porque el superadministrador no tiene conjunto; los
    campos de usuario se guardan como PII cifrada para conservar trazabilidad
    si la cuenta se elimina después. No guarda secretos ni datos operativos.
    """

    __tablename__ = "developer_access_audit"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)
    actor_id = Column(Integer)
    actor_username = Column(pii.PiiText, nullable=False)
    target_user_id = Column(Integer, index=True)
    target_username = Column(pii.PiiText, nullable=False)
    accion = Column(String(20), nullable=False)  # habilitado | revocado
    conjunto_id = Column(Integer, index=True)


class Feedback(Base):
    """Reporte de soporte de una cuenta: error, sugerencia u otro.

    `conjunto_id` es NULL cuando lo envía el superadministrador; `user_id` puede
    quedar NULL si la cuenta se borra, pero `username` y `role` conservan la
    autoría. El estado refleja la publicación en GitHub, no la recepción: el
    reporte se guarda siempre, aunque falle el issue."""

    __tablename__ = "feedback"
    __table_args__ = (
        Index("ix_feedback_user_created", "user_id", "created_at"),
        Index("ix_feedback_created_id", "created_at", "id"),
    )

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), unique=True, nullable=False, index=True)
    conjunto_id = Column(
        Integer, ForeignKey("conjuntos.id", ondelete="SET NULL"), index=True
    )
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"))
    username = Column(pii.PiiText, nullable=False)
    role = Column(String(20), nullable=False)
    kind = Column(String(20), nullable=False)  # error | sugerencia | otro
    title = Column(pii.PiiText, nullable=False)
    description = Column(pii.PiiText, nullable=False)
    page_url = Column(pii.PiiText, nullable=False, default="")
    user_agent = Column(String(300), nullable=False, default="")
    app_version = Column(String(80), nullable=False, default="dev")
    status = Column(String(20), default="pendiente", nullable=False)  # pendiente | enviado | error
    issue_number = Column(Integer)
    issue_url = Column(String(300))
    error = Column(pii.PiiText)  # último fallo de GitHub, truncado y sin token
    created_at = Column(DateTime, default=utcnow, nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    attachments = relationship(
        "FeedbackAttachment",
        back_populates="feedback",
        cascade="all, delete-orphan",
        order_by="FeedbackAttachment.id",
    )


class FeedbackAttachment(Base):
    """Archivo de un reporte: se guarda fuera de `app/static`, con nombre aleatorio.

    `filename` es el nombre original saneado (solo para mostrar y descargar);
    `storage_key` es el nombre aleatorio real en `VIE_FEEDBACK_DIR`."""

    __tablename__ = "feedback_attachments"

    id = Column(Integer, primary_key=True)
    uuid = Column(String(36), unique=True, nullable=False, index=True)
    feedback_id = Column(
        Integer,
        ForeignKey("feedback.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    filename = Column(pii.PiiText, nullable=False)
    mime = Column(String(80), nullable=False)
    size = Column(Integer, nullable=False)
    storage_key = Column(String(200), nullable=False)
    public_url = Column(String(500))  # asset ya publicado; un reintento no lo duplica
    created_at = Column(DateTime, default=utcnow, nullable=False)

    feedback = relationship("Feedback", back_populates="attachments")


class AsistenteConfig(Base):
    """Configuración global del asistente de soporte (singleton id=1).

    `habilitado` enciende o apaga el asistente para toda la plataforma.
    `limite_diario` es el máximo global de solicitudes al modelo por día UTC;
    0 significa sin límite. `api_key_cifrada` guarda la clave del proveedor con
    Fernet (`VIE_CREDENTIALS_KEY`), igual que SMTP y Twilio; nunca se expone.

    Presupuesto y límites (#265): `presupuesto_mensual_tokens` y
    `presupuesto_mensual_usd` valen 0 cuando no hay tope; los precios por
    modelo viven en `asistente_precio`. `delay_umbral_solicitudes` y
    `delay_segundos` aplican el umbral suave sin bloquear el worker. El token
    de exportación se guarda solo como HMAC-SHA-256 (`hmac:v1:`), con
    verificación legada de SHA-256.
    """

    __tablename__ = "asistente_config"

    id = Column(Integer, primary_key=True)
    habilitado = Column(Boolean, default=True, nullable=False)
    limite_diario = Column(Integer, default=0, nullable=False)
    api_key_cifrada = Column(Text)
    presupuesto_mensual_tokens = Column(Integer, default=0, nullable=False)
    presupuesto_mensual_usd = Column(Numeric(12, 6), default=0, nullable=False)
    allowance_dinamica = Column(Boolean, default=False, nullable=False)
    margen_dinamico_pct = Column(Integer, default=0, nullable=False)
    delay_umbral_solicitudes = Column(Integer, default=0, nullable=False)
    delay_segundos = Column(Integer, default=0, nullable=False)
    presupuesto_duro = Column(Boolean, default=False, nullable=False)
    export_token_hash = Column(String(128))
    export_token_creado_at = Column(DateTime)
    export_token_ultimo_uso_at = Column(DateTime)
    actualizado_por = Column(pii.PiiText)
    actualizado_at = Column(
        DateTime,
        default=utcnow,
        onupdate=utcnow,
        server_default=func.current_timestamp(),
        nullable=False,
    )


_HASH_PII = {
    User: (
        ("username", "username_hash", "username"),
        ("nombres", "nombres_hash", "nombre"),
        ("apellidos", "apellidos_hash", "apellidos"),
        ("celular", "celular_hash", "celular"),
        ("email", "email_hash", "email"),
    ),
    Visit: (
        ("visitor_name", "visitor_name_hash", "nombre"),
        ("visitor_celular", "visitor_celular_hash", "celular"),
        ("visitor_email", "visitor_email_hash", "email"),
        ("id_number", "id_number_hash", "documento"),
    ),
    Package: (
        ("description", "description_hash", "description"),
        ("nombre_tercero", "nombre_tercero_hash", "nombre"),
        ("tercero_celular", "tercero_celular_hash", "celular"),
        ("tercero_email", "tercero_email_hash", "email"),
        ("cedula_tercero", "cedula_tercero_hash", "documento"),
    ),
    PoolAccess: (
        ("menor_nombre", "menor_nombre_hash", "nombre"),
        ("invitado_nombre", "invitado_nombre_hash", "nombre"),
    ),
}


def _sincronizar_hash_pii(modelo, pares):
    if getattr(modelo, "_pii_hash_registrado", False):
        return

    def _antes(mapper, connection, target, insertar):
        estado = None if insertar else sa_inspect(target, raiseerr=False)
        for atributo, columna, campo in pares:
            if estado is not None:
                try:
                    historial = estado.attrs[atributo].history
                except (KeyError, AttributeError):
                    historial = None
                if historial is not None and not historial.has_changes():
                    continue
            valor = getattr(target, atributo, None)
            # El atributo suele ser texto plano; si alguien asigna un token
            # enc:v1: se descifra para que el HMAC coincida con la migración.
            valor = pii.descifrar_texto(valor)
            setattr(target, columna, pii.hmac_campo(campo, valor))

    event.listen(
        modelo,
        "before_insert",
        lambda mapper, connection, target: _antes(
            mapper, connection, target, True
        ),
    )
    event.listen(
        modelo,
        "before_update",
        lambda mapper, connection, target: _antes(
            mapper, connection, target, False
        ),
    )
    modelo._pii_hash_registrado = True


for _modelo, _pares in _HASH_PII.items():
    _sincronizar_hash_pii(_modelo, _pares)


class VisitaWebHora(Base):
    """Contador agregado de páginas públicas vistas por hora y ciudad (#363).

    Una fila por hora UTC + país + ciudad; `visitas` no identifica personas ni
    guarda IP, usuario, ruta, query string ni cookie. Los valores desconocidos
    usan cadena vacía como centinela no nulo para que el upsert agrupe igual en
    SQLite y PostgreSQL. La clave compuesta ordena por hora para los rangos.
    """

    __tablename__ = "visitas_web_hora"

    hora_utc = Column(DateTime, primary_key=True)
    pais = Column(String(2), primary_key=True, default="")
    ciudad = Column(String(120), primary_key=True, default="")
    visitas = Column(Integer, default=0, nullable=False, server_default="0")


class EstadisticasWebConfig(Base):
    """Interruptor global de la versión pública de estadísticas en la landing.

    Fila única `id=1`; nace apagada (`mostrar_en_landing=False`) y solo la
    superadministración la enciende desde `/plataforma`. Guarda quién hizo el
    último cambio como PII cifrada, igual que las demás configuraciones.
    """

    __tablename__ = "estadisticas_web_config"

    id = Column(Integer, primary_key=True)
    mostrar_en_landing = Column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    actualizado_por = Column(pii.PiiText)
    actualizado_at = Column(
        DateTime, default=utcnow, onupdate=utcnow, nullable=False
    )


class AsistenteUsoDiario(Base):
    """Contador diario global de solicitudes que llegan al modelo.

    Una fila por fecha UTC (`YYYY-MM-DD`). Persiste entre reinicios y es la
    fuente de verdad del cupo; los contadores no se reinician con la sesión.
    """

    __tablename__ = "asistente_uso_diario"

    fecha = Column(String(10), primary_key=True)
    solicitudes = Column(Integer, default=0, nullable=False)


class AsistenteConfigConjunto(Base):
    """Configuración propia del asistente para un conjunto (#282).

    Mientras `api_key_cifrada` está vacía o es nula, el conjunto hereda la
    clave, el presupuesto y los límites globales de `asistente_config`. Con
    clave propia legible, las solicitudes del conjunto usan esa clave y esta
    configuración. El interruptor `habilitado` de `asistente_config` sigue
    siendo maestro. `api_key_cifrada` se guarda con Fernet
    (`VIE_CREDENTIALS_KEY`) y nunca se devuelve ni se registra.
    """

    __tablename__ = "asistente_config_conjunto"

    id = Column(Integer, primary_key=True)
    conjunto_id = Column(
        Integer, ForeignKey("conjuntos.id"), nullable=False, unique=True
    )
    api_key_cifrada = Column(Text)
    presupuesto_mensual_tokens = Column(Integer, default=0, nullable=False)
    presupuesto_mensual_usd = Column(
        Numeric(12, 6), default=0, nullable=False
    )
    allowance_dinamica = Column(Boolean, default=False, nullable=False)
    margen_dinamico_pct = Column(Integer, default=0, nullable=False)
    delay_umbral_solicitudes = Column(Integer, default=0, nullable=False)
    delay_segundos = Column(Integer, default=0, nullable=False)
    presupuesto_duro = Column(Boolean, default=False, nullable=False)
    export_token_hash = Column(String(128), index=True)
    export_token_creado_at = Column(DateTime)
    export_token_ultimo_uso_at = Column(DateTime)
    actualizado_por = Column(pii.PiiText)
    actualizado_at = Column(
        DateTime,
        default=utcnow,
        onupdate=utcnow,
        server_default=func.current_timestamp(),
        nullable=False,
    )


class AsistentePrecioConjunto(Base):
    """Override de precio por modelo para un conjunto (#282).

    Solo se guardan los modelos que el conjunto sobrescribe; los demás heredan
    `asistente_precio`. Si tampoco hay precio global, el costo es 0.
    """

    __tablename__ = "asistente_precio_conjunto"

    conjunto_id = Column(
        Integer, ForeignKey("conjuntos.id"), primary_key=True
    )
    modelo = Column(String(120), primary_key=True)
    entrada_usd_millon = Column(Numeric(12, 6), default=0, nullable=False)
    salida_usd_millon = Column(Numeric(12, 6), default=0, nullable=False)
    actualizado_por = Column(pii.PiiText)
    actualizado_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class AsistentePrecio(Base):
    """Precio configurable por modelo, en USD por millón de tokens (#265).

    Un modelo sin fila aquí tiene costo 0 y nunca se inventa un precio.
    """

    __tablename__ = "asistente_precio"

    modelo = Column(String(120), primary_key=True)
    entrada_usd_millon = Column(Numeric(12, 6), default=0, nullable=False)
    salida_usd_millon = Column(Numeric(12, 6), default=0, nullable=False)
    actualizado_por = Column(pii.PiiText)
    actualizado_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class AsistenteUsuarioPolitica(Base):
    """Override de límites por usuario (#265).

    `allowance_diaria` NULL significa sin override (se usa la dinámica o el
    cupo global); 0 bloquea al usuario. `penalizacion_hasta` en UTC activa un
    429 con `Retry-After` mientras esté vigente. La identidad de la política es
    `user_id` (una por cuenta); las filas legadas con `user_id` NULL conservan
    unicidad por `username_hash` solo si el username no es ambiguo.
    """

    __tablename__ = "asistente_usuario_politica"
    __table_args__ = (
        # Una política por cuenta; los homónimos de conjuntos distintos pueden
        # tener policies independientes. Las filas legadas sin cuenta conservan
        # unicidad por username_hash para el fallback por username.
        Index(
            "uq_asistente_usuario_politica_user_id",
            "user_id",
            unique=True,
            sqlite_where=text("user_id IS NOT NULL"),
            postgresql_where=text("user_id IS NOT NULL"),
        ),
        Index(
            "uq_asistente_usuario_politica_legacy_username_hash",
            "username_hash",
            unique=True,
            sqlite_where=text("user_id IS NULL"),
            postgresql_where=text("user_id IS NULL"),
        ),
    )

    id = Column(Integer, primary_key=True)
    username = Column(pii.PiiUsername, nullable=False)
    username_hash = Column(String(64), nullable=False)
    user_id = Column(Integer)
    allowance_diaria = Column(Integer)
    delay_segundos = Column(Integer, default=0, nullable=False)
    penalizacion_hasta = Column(DateTime)
    actualizado_por = Column(pii.PiiText)
    actualizado_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class AsistenteUsoEvento(Base):
    """Evento auditable por solicitud al asistente (#265).

    Guarda snapshots de identidad, modelo, tokens, costo y estado; nunca el
    texto de la pregunta, la respuesta, las fotos ni otro dato privado.
    """

    __tablename__ = "asistente_uso_evento"
    __table_args__ = (
        Index("ix_asistente_uso_evento_fecha_rol", "fecha_utc", "rol"),
        Index(
            "ix_asistente_uso_evento_fecha_username_hash",
            "fecha_utc",
            "username_hash",
        ),
        Index(
            "ix_asistente_uso_conjunto_origen_fecha",
            "conjunto_id",
            "clave_origen",
            "fecha_utc",
        ),
        Index(
            "ix_asistente_uso_origen_fecha_estado",
            "clave_origen",
            "fecha_utc",
            "estado",
        ),
        Index(
            "ix_asistente_uso_origen_creado_id",
            "clave_origen",
            "created_at",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)
    fecha_utc = Column(String(10), nullable=False, index=True)
    username = Column(pii.PiiUsername, nullable=False)
    username_hash = Column(String(64), nullable=False)
    user_id = Column(Integer)
    rol = Column(String(20), nullable=False, default="")
    conjunto_id = Column(Integer)
    conjunto = Column(String(120))
    modelo = Column(String(120))
    tokens_entrada = Column(Integer, default=0, nullable=False)
    tokens_salida = Column(Integer, default=0, nullable=False)
    tokens_total = Column(Integer, default=0, nullable=False)
    costo_usd = Column(Numeric(12, 6), default=0, nullable=False)
    estado = Column(String(20), default="ok", nullable=False)  # ok | rechazada | demorada | error
    latencia_ms = Column(Integer, default=0, nullable=False)
    demorada = Column(Boolean, default=False, nullable=False)
    allowance_efectiva = Column(Integer)
    retry_after = Column(Integer)
    motivo = Column(String(40), default="", nullable=False)
    # #282: "propia" si la solicitud se atendió con la clave del conjunto;
    # "plataforma" si usó la clave global o un rechazo previo a clave propia.
    clave_origen = Column(
        String(20), default="plataforma", server_default="plataforma", nullable=False
    )


class AsistenteAuditoria(Base):
    """Control de cambios de plataforma del asistente (#265).

    `edit_logs` exige `conjunto_id` y el superadministrador no pertenece a un
    conjunto; por eso los cambios de presupuesto, precios, políticas y token
    de exportación se guardan aquí con actor y fecha, además del log
    estructurado. Nunca guarda secretos ni hashes de token.

    `conjunto_id` no lleva FK a propósito, igual que `AsistenteUsoEvento`:
    la auditoría y el historial de uso se conservan si el conjunto se elimina.
    """

    __tablename__ = "asistente_auditoria"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)
    actor = Column(pii.PiiActor, nullable=False)
    actor_hash = Column(String(64), nullable=False)
    actor_id = Column(Integer)
    # #282: conjunto afectado cuando la acción es del administrador del conjunto.
    conjunto_id = Column(Integer, index=True)
    accion = Column(String(60), nullable=False)
    entidad = Column(pii.PiiText, nullable=False)
    detalle = Column(pii.PiiText, nullable=False, default="")


_HASH_PII_ASISTENTE = {
    AsistenteUsuarioPolitica: (
        ("username", "username_hash", "username"),
    ),
    AsistenteUsoEvento: (
        ("username", "username_hash", "username"),
    ),
    AsistenteAuditoria: (
        ("actor", "actor_hash", "username"),
    ),
}


for _modelo, _pares in _HASH_PII_ASISTENTE.items():
    _sincronizar_hash_pii(_modelo, _pares)


ESTADOS_SUSCRIPCION = ("pendiente", "activa", "cancelada")
PROVEEDORES_PAGO = ("mercadopago", "manual")


class SuscripcionConfig(Base):
    """Configuración global de suscripciones (singleton id=1).

    El precio, los límites y los correos se leen de aquí. `obtener_config`
    inicializa la fila con `VIE_SUSCRIPCION_*` y `VIE_*_EMAIL`; los defaults de
    columna son solo respaldo para inserciones manuales. Los secretos de
    Mercado Pago no viven en la base: se leen siempre de variables de entorno.
    """

    __tablename__ = "suscripcion_config"

    id = Column(Integer, primary_key=True)
    precio_cop = Column(Integer, default=50000, nullable=False)
    limite_usuarios = Column(Integer, default=10000, nullable=False)
    max_conjuntos_organizacion = Column(Integer, default=10, nullable=False)
    dias_gracia = Column(Integer, default=5, nullable=False)
    email_soporte = Column(String(320), default="soporte@vie-app.co", nullable=False)
    pagos_habilitados = Column(Boolean, default=True, nullable=False)
    # Prueba gratuita (#308): apagada por defecto; el switch se cambia en
    # /plataforma y se inicializa desde VIE_PRUEBA_*. La elegibilidad y la
    # baja de la prueba viven en tablas dedicadas.
    prueba_habilitada = Column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    prueba_dias = Column(Integer, default=30, server_default=text("30"), nullable=False)
    prueba_limite_usuarios = Column(
        Integer, default=25, server_default=text("25"), nullable=False
    )
    prueba_dias_aviso = Column(
        Integer, default=5, server_default=text("5"), nullable=False
    )
    actualizado_por = Column(pii.PiiText)
    actualizado_at = Column(
        DateTime, default=utcnow, onupdate=utcnow, server_default=func.now(), nullable=False
    )


class Suscripcion(Base):
    """Una suscripción mensual por Conjunto.

    `checkout_token` es el secreto público del seguimiento del primer pago:
    permite consultar y reintentar sin sesión y nunca se reutiliza como
    credencial de acceso. `periodo_fin` y `gracia_hasta` se comparan con
    `utcnow()` para derivar el estado efectivo; el estado guardado solo
    distingue pendiente, activa y cancelada en Mercado Pago.
    """

    __tablename__ = "suscripciones"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('pendiente', 'activa', 'cancelada')",
            name="ck_suscripcion_estado",
        ),
        CheckConstraint(
            "proveedor IN ('mercadopago', 'manual')",
            name="ck_suscripcion_proveedor",
        ),
        Index("ix_suscripciones_estado_periodo_fin", "estado", "periodo_fin"),
        Index("ix_suscripciones_estado_gracia", "estado", "gracia_hasta"),
        Index("ix_suscripciones_estado_cancelada", "estado", "cancelada_en"),
    )

    id = Column(Integer, primary_key=True)
    conjunto_id = Column(
        Integer,
        ForeignKey("conjuntos.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    admin_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), index=True)
    estado = Column(String(20), default="pendiente", nullable=False)
    proveedor = Column(String(20), default="mercadopago", nullable=False)
    precio_cop = Column(Integer, nullable=False)
    moneda = Column(String(3), default="COP", nullable=False)
    preapproval_id = Column(String(80), unique=True, index=True)
    payer_email = Column(pii.PiiText)
    checkout_token = Column(String(80), unique=True, nullable=False, index=True)
    periodo_inicio = Column(DateTime)
    periodo_fin = Column(DateTime)
    gracia_hasta = Column(DateTime)
    cancelar_al_final = Column(Boolean, default=False, nullable=False)
    cancelada_en = Column(DateTime)
    # Marca persistente de purga por retención de 6 meses (#466): evita
    # re-escanear y re-purgar eternamente suscripciones ya vaciadas. Se limpia
    # a NULL si el Conjunto reactiva su suscripción.
    datos_purgados_en = Column(DateTime, nullable=True, index=True)
    # Primera vez que se sirvió la confirmación pública de compra a este
    # navegador; evita contar dos veces la conversión en Google Ads (#386).
    conversion_google_en = Column(DateTime)
    ultimo_error = Column(pii.PiiText)
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime, default=utcnow, onupdate=utcnow, server_default=func.now(), nullable=False
    )

    conjunto = relationship("Conjunto", back_populates="suscripcion")
    admin = relationship("User", foreign_keys=[admin_id])
    pagos = relationship(
        "PagoSuscripcion",
        back_populates="suscripcion",
        cascade="all, delete-orphan",
        order_by="PagoSuscripcion.id",
    )
    solicitudes = relationship(
        "SolicitudPagoManual",
        back_populates="suscripcion",
        cascade="all, delete-orphan",
        order_by="SolicitudPagoManual.id",
    )
    prueba = relationship(
        "PruebaSuscripcion",
        back_populates="suscripcion",
        uselist=False,
        cascade="all, delete-orphan",
    )


class PruebaSuscripcion(Base):
    """Ventana de prueba gratuita de un Conjunto (#308).

    La suscripción conserva `estado='pendiente'` y `periodo_fin=NULL`; el
    estado efectivo (`prueba` o `prueba_vencida`) sale de `inicio_en`/`fin_en`.
    `verificada_en` guarda cuándo se confirmó el correo del alta; `purgada_en`
    marca que el Conjunto fue eliminado y una prueba convertida no se purga.
    """

    __tablename__ = "suscripciones_prueba"

    id = Column(Integer, primary_key=True)
    suscripcion_id = Column(
        Integer,
        ForeignKey("suscripciones.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    inicio_en = Column(DateTime, default=utcnow, nullable=False)
    fin_en = Column(DateTime, nullable=False, index=True)
    limite_usuarios = Column(Integer, nullable=False)
    verificada_en = Column(DateTime)
    convertida_en = Column(DateTime)
    purgada_en = Column(DateTime)
    idioma = Column(
        String(5), default="es", server_default=text("'es'"), nullable=False
    )
    recordatorio_aviso_enviado_en = Column(DateTime)
    recordatorio_final_enviado_en = Column(DateTime)
    created_at = Column(
        DateTime, default=utcnow, server_default=func.now(), nullable=False
    )

    suscripcion = relationship("Suscripcion", back_populates="prueba")
    extras = relationship(
        "PruebaConjuntoExtra",
        back_populates="prueba",
        cascade="all, delete-orphan",
        order_by="PruebaConjuntoExtra.id",
    )


class PruebaConjuntoExtra(Base):
    """Conjuntos adicionales creados en el mismo alta que una prueba (#308).

    El vínculo explícito evita borrar por heurística un Conjunto pendiente
    añadido después a la misma Organización.
    """

    __tablename__ = "prueba_conjuntos_extra"

    id = Column(Integer, primary_key=True)
    prueba_id = Column(
        Integer,
        ForeignKey("suscripciones_prueba.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    conjunto_id = Column(
        Integer,
        ForeignKey("conjuntos.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    creado_en = Column(
        DateTime, default=utcnow, server_default=func.now(), nullable=False
    )

    prueba = relationship("PruebaSuscripcion", back_populates="extras")
    conjunto = relationship("Conjunto")


class SolicitudPrueba(Base):
    """Alta pública en espera de verificar su correo (#308).

    No crea Organization, Conjunto, User ni Suscripcion hasta consumir el
    token; el correo, el token y los datos del alta se guardan cifrados y el
    índice único de ``email_hash`` reserva el buzón canónico. La limpieza
    diaria borra las solicitudes vencidas sin tocar la elegibilidad.
    """

    __tablename__ = "solicitudes_prueba"

    id = Column(Integer, primary_key=True)
    token_hash = Column(String(64), unique=True, nullable=False, index=True)
    token_cifrado = Column(pii.PiiText, nullable=False)
    email_hash = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(pii.PiiText, nullable=False)
    organizacion = Column(pii.PiiText, nullable=False)
    conjunto = Column(pii.PiiText, nullable=False)
    codigo = Column(String(40), unique=True, nullable=False, index=True)
    codigo_organizacion = Column(String(40), nullable=True, index=True)
    pais = Column(
        String(2),
        nullable=False,
        default=PAIS_DEFECTO,
        server_default=text(f"'{PAIS_DEFECTO}'"),
    )
    extras = Column(pii.PiiText, nullable=False, default="[]")
    nombres = Column(pii.PiiText, nullable=False, default="")
    apellidos = Column(pii.PiiText, nullable=False, default="")
    username = Column(pii.PiiText, nullable=False)
    password_hash = Column(String(255), nullable=False)
    idioma = Column(
        String(5), nullable=False, default="es", server_default=text("'es'")
    )
    creada_en = Column(
        DateTime, default=utcnow, server_default=func.now(), nullable=False
    )
    expira_en = Column(DateTime, nullable=False, index=True)


class PruebaElegibilidad(Base):
    """Registro antiabuso de la prueba gratuita (#308), solo con hashes.

    Nunca guarda correo, usuario ni organización en claro: las columnas son
    HMAC-SHA-256 con `VIE_PRUEBA_HMAC_KEY` si está definida o con la clave HMAC
    de PII (`VIE_PII_KEY`/`VIE_SECRET`) como respaldo. Rotar la clave invalida
    la detección de elegibilidad de pruebas ya usadas; no se re-hashea
    automáticamente porque el correo original no se conserva aquí. El índice
    único de `email_hash` bloquea en la base el segundo alta con el mismo
    correo canónico; `username_hash` y `organizacion_hash` son señales, sin
    unicidad global.
    """

    __tablename__ = "prueba_elegibilidad"

    id = Column(Integer, primary_key=True)
    email_hash = Column(String(64), unique=True, nullable=False, index=True)
    username_hash = Column(String(64), nullable=True, index=True)
    organizacion_hash = Column(String(64), nullable=True, index=True)
    pais = Column(
        String(2),
        nullable=False,
        default=PAIS_DEFECTO,
        server_default=text(f"'{PAIS_DEFECTO}'"),
    )
    creada_en = Column(DateTime, default=utcnow, nullable=False)
    purgada_en = Column(DateTime)


class PagoSuscripcion(Base):
    """Pago aprobado o registrado manualmente.

    `referencia` es única para que dos webhooks del mismo cobro (payment y
    subscription_authorized_payment) no extiendan dos veces el periodo.
    """

    __tablename__ = "pagos_suscripcion"
    __table_args__ = (
        CheckConstraint(
            "proveedor IN ('mercadopago', 'manual')",
            name="ck_pago_suscripcion_proveedor",
        ),
        Index("ix_pagos_suscripcion_proveedor_pagado_en", "proveedor", "pagado_en"),
    )

    id = Column(Integer, primary_key=True)
    suscripcion_id = Column(
        Integer,
        ForeignKey("suscripciones.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    proveedor = Column(String(20), nullable=False)
    referencia = Column(String(120), unique=True, nullable=False, index=True)
    monto_cop = Column(Integer, nullable=False)
    moneda = Column(String(3), default="COP", nullable=False)
    pagado_en = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
    periodo_inicio = Column(DateTime)
    periodo_fin = Column(DateTime)
    registrado_por = Column(pii.PiiText)
    detalle = Column(pii.PiiText)
    created_at = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)

    suscripcion = relationship("Suscripcion", back_populates="pagos")


class SolicitudPagoManual(Base):
    """Solicitud de compra o renovación por transferencia para revisar en plataforma."""

    __tablename__ = "solicitudes_pago_manual"
    __table_args__ = (
        Index(
            "ix_solicitudes_pago_manual_estado_atendida_creada",
            "estado",
            "atendida_en",
            "creada_en",
        ),
    )

    id = Column(Integer, primary_key=True)
    suscripcion_id = Column(
        Integer,
        ForeignKey("suscripciones.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    estado = Column(String(20), default="pendiente", nullable=False, index=True)
    nota = Column(pii.PiiText)
    creada_en = Column(DateTime, default=utcnow, server_default=func.now(), nullable=False)
    atendida_en = Column(DateTime)
    atendida_por = Column(pii.PiiText)

    suscripcion = relationship("Suscripcion", back_populates="solicitudes")


class IntegrationSetting(Base):
    """Configuración global de mensajería (singleton id=1).

    Las credenciales viven cifradas con VIE_CREDENTIALS_KEY; la URL pública y
    los interruptores maestros son datos operativos. Los secretos nunca se
    devuelven al cliente y los cambios quedan con autor y fecha.
    """

    __tablename__ = "integration_settings"

    id = Column(Integer, primary_key=True)
    public_url = Column(String(300), nullable=False, default="")
    email_maestro_habilitado = Column(Boolean, default=True, nullable=False)
    smtp_cifrado = Column(Text)
    smtp_heredado = Column(Boolean, default=False, nullable=False)
    whatsapp_maestro_habilitado = Column(Boolean, default=False, nullable=False)
    twilio_cifrado = Column(Text)
    twilio_heredado = Column(Boolean, default=False, nullable=False)
    whatsapp_modo = Column(String(20), default="sandbox", nullable=False)
    plantilla_invitacion_sid = Column(String(100), default="", nullable=False)
    plantilla_paquete_sid = Column(String(100), default="", nullable=False)
    actualizado_por = Column(pii.PiiText)
    actualizado_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class SchemaMigrationState(Base):
    """Marcadores persistentes de migraciones de datos idempotentes (#466).

    Evita re-escanear tablas completas en cada arranque cuando la migración
    (por ejemplo `_migrar_pii` para el esquema y clave vigentes) ya completó.
    Solo almacena huellas HMAC con separación de dominio o versiones, nunca
    claves ni PII.
    """

    __tablename__ = "schema_migration_state"

    clave = Column(String(80), primary_key=True)
    valor = Column(String(128), nullable=False)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

