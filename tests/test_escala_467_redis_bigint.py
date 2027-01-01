"""Pruebas de PR 1/3 (#467): Redis multi-réplica en limitador + monitoreo INT4/BIGINT."""

from __future__ import annotations

import asyncio
import json
import math
import time
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from app import limitador, monitoreo_escala, pii
from app.database import SessionLocal
from app.models import ROLE_ADMIN, ROLE_SUPERADMIN, User
from scripts import migrar_bigint


class FakeRedisLua:
    """Simulador determinista en memoria de los 4 scripts Lua de `app/limitador.py`."""

    def __init__(self, *, fallar: bool = False) -> None:
        self.fallar = fallar
        self.llamadas = 0
        self.zsets: dict[str, dict[str, float]] = {}
        self.strings: dict[str, tuple[str, float]] = {}
        self.hashes: dict[str, tuple[dict[str, str], float]] = {}
        self.ttls_ms: dict[str, int] = {}

    def _limpiar_expiradas(self, ahora_ms: float) -> None:
        for k in list(self.strings):
            if self.strings[k][1] <= ahora_ms:
                del self.strings[k]
        for k in list(self.hashes):
            if self.hashes[k][1] <= ahora_ms:
                del self.hashes[k]

    def eval(self, script: str, numkeys: int, *keys_and_args):
        self.llamadas += 1
        if self.fallar:
            raise ConnectionError("redis timeout simulado")
        keys = list(keys_and_args[:numkeys])
        args = list(keys_and_args[numkeys:])

        if script == limitador._LUA_VERIFICAR_INTENTOS:
            key = keys[0]
            ahora = float(args[0])
            ventana = float(args[1])
            maximo = int(args[2])
            limite = ahora - ventana
            zs = self.zsets.get(key, {})
            zs = {m: s for m, s in zs.items() if s > limite}
            self.zsets[key] = zs
            if not zs:
                return 0
            if len(zs) >= maximo:
                menor = min(zs.values())
                espera = int(math.ceil((menor + ventana - ahora) / 1000.0))
                return max(1, espera)
            return 0

        if script == limitador._LUA_REGISTRAR_INTENTO:
            key = keys[0]
            ahora = float(args[0])
            max_ventana = int(args[1])
            max_eventos = int(args[2])
            miembro = str(args[3])
            zs = self.zsets.setdefault(key, {})
            zs = {m: s for m, s in zs.items() if s > ahora - max_ventana}
            zs[miembro] = ahora
            if len(zs) > max_eventos:
                ordenados = sorted(zs.items(), key=lambda par: par[1])
                zs = dict(ordenados[-max_eventos:])
            self.zsets[key] = zs
            self.ttls_ms[key] = max_ventana
            return 1

        if script == limitador._LUA_RESERVAR_CORREO:
            ahora = float(args[0])
            tiene_cd = int(args[1])
            cd_ms = int(args[2])
            max_eventos = int(args[3])
            max_ventana = int(args[4])
            miembro_base = str(args[5])
            self._limpiar_expiradas(ahora)

            espera_ms = 0.0
            idx_clave = 0
            if tiene_cd == 1:
                cd_key = keys[0]
                idx_clave = 1
                if cd_key in self.strings:
                    inicio = float(self.strings[cd_key][0])
                    trans = ahora - inicio
                    if trans < cd_ms:
                        espera_ms = max(espera_ms, cd_ms - trans)

            arg_i = 6
            for k_idx in range(idx_clave, len(keys)):
                key = keys[k_idx]
                maximo = int(args[arg_i])
                ventana = int(args[arg_i + 1])
                arg_i += 2
                zs = self.zsets.get(key, {})
                zs = {m: s for m, s in zs.items() if s > ahora - ventana}
                self.zsets[key] = zs
                if len(zs) >= maximo:
                    menor = min(zs.values())
                    espera_ms = max(espera_ms, menor + ventana - ahora)

            if espera_ms > 0:
                return max(1, int(math.ceil(espera_ms / 1000.0)))

            if tiene_cd == 1:
                self.strings[keys[0]] = (str(ahora), ahora + cd_ms)
                self.ttls_ms[keys[0]] = cd_ms

            arg_i = 6
            for k_idx in range(idx_clave, len(keys)):
                key = keys[k_idx]
                ventana = int(args[arg_i + 1])
                arg_i += 2
                zs = self.zsets.setdefault(key, {})
                zs[f"{miembro_base}:{k_idx + 1}"] = ahora
                if len(zs) > max_eventos:
                    ordenados = sorted(zs.items(), key=lambda par: par[1])
                    zs = dict(ordenados[-max_eventos:])
                self.zsets[key] = zs
                self.ttls_ms[key] = max(ventana, max_ventana)
            return 0

        if script == limitador._LUA_CONSUMIR_GLOBAL:
            key = keys[0]
            ahora = float(args[0])
            capacidad = float(args[1])
            ventana_ms = int(args[2])
            self._limpiar_expiradas(ahora)
            tasa = capacidad / (ventana_ms / 1000.0)
            entrada = self.hashes.get(key)
            if entrada is None:
                tokens = capacidad
                ultimo = ahora
            else:
                datos, _ = entrada
                tokens = float(datos["tokens"])
                ultimo = float(datos["ultimo"])
                delta = max(0.0, (ahora - ultimo) / 1000.0)
                tokens = min(capacidad, tokens + delta * tasa)
            if tokens < 1.0:
                espera = max(1, int(math.ceil((1.0 - tokens) / tasa)))
                self.hashes[key] = (
                    {"tokens": str(tokens), "ultimo": str(ahora)},
                    ahora + ventana_ms,
                )
                self.ttls_ms[key] = ventana_ms
                return espera
            self.hashes[key] = (
                {"tokens": str(tokens - 1.0), "ultimo": str(ahora)},
                ahora + ventana_ms,
            )
            self.ttls_ms[key] = ventana_ms
            return 0

        raise AssertionError("Script Lua inesperado")


def _req(ip: str = "198.51.100.10", path: str = "/login") -> Request:
    scope = {
        "type": "http",
        "method": "POST",
        "path": path,
        "headers": [],
        "client": (ip, 50000),
    }
    return Request(scope)


@pytest.fixture
def estado_limitador_limpio(monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_MAX", 600)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_VENTANA", 60)
    limitador.reiniciar()
    limitador.configurar_redis(
        url="",
        cliente=None,
        politica="fail_closed",
        prefijo="vie:rl",
        timeout_seg=0.5,
        global_fail_closed=False,
    )
    try:
        yield
    finally:
        limitador.reiniciar()
        limitador.configurar_redis(
            url="",
            cliente=None,
            politica="fail_closed",
            prefijo="vie:rl",
            timeout_seg=0.5,
            global_fail_closed=False,
        )


def test_redactar_url_redis_y_pii_ocultan_credenciales():
    assert (
        limitador.redactar_url_redis("rediss://default:s3cr3t-pass@redis.example.com:6379/0")
        == "rediss://***@redis.example.com:6379/0"
    )
    assert (
        limitador.redactar_url_redis("redis://redis.railway.internal:6379/0")
        == "redis://redis.railway.internal:6379/0"
    )
    linea = "Fallo conectando a rediss://admin:claveSecreta99@cache.vie.co:6379/1"
    redactada = pii.redactar_pii(linea)
    assert "claveSecreta99" not in redactada
    assert "rediss://***@cache.vie.co:6379/1" in redactada

    linea_pg = "Error en postgresql+psycopg://vie_user:superClave88@db.vie.co:5432/vie"
    redactada_pg = pii.redactar_pii(linea_pg)
    assert "superClave88" not in redactada_pg
    assert "vie_user" not in redactada_pg
    assert "postgresql+psycopg://***@db.vie.co:5432/vie" in redactada_pg


def test_validar_configuracion_redis_exige_tls_en_produccion():
    with pytest.raises(RuntimeError, match="TLS"):
        limitador.validar_configuracion_redis(
            {
                "VIE_ENV": "production",
                "VIE_REDIS_URL": "redis://user:pass@public-redis.example.com:6379/0",
            }
        )
    # rediss:// en producción pasa
    limitador.validar_configuracion_redis(
        {
            "VIE_ENV": "production",
            "VIE_REDIS_URL": "rediss://user:pass@public-redis.example.com:6379/0",
        }
    )
    # host interno Railway sin TLS pasa
    limitador.validar_configuracion_redis(
        {
            "VIE_ENV": "production",
            "VIE_REDIS_URL": "redis://default:pass@redis.railway.internal:6379/0",
        }
    )
    # esquema inválido falla
    with pytest.raises(RuntimeError, match="inválido"):
        limitador.validar_configuracion_redis(
            {"VIE_REDIS_URL": "http://localhost:6379"}
        )
    # puerto o URL malformada no filtra contraseña ni propaga ValueError crudo
    assert limitador.redactar_url_redis("rediss://user:claveSecreta@host:badport/0") == "rediss://***"
    assert limitador.redactar_url_redis("rediss://user:claveSecreta@[::1") == "***"
    with pytest.raises(RuntimeError, match="inválido") as exc_url:
        limitador.validar_configuracion_redis(
            {"VIE_REDIS_URL": "rediss://user:claveSecreta@host:badport/0"}
        )
    assert "claveSecreta" not in str(exc_url.value)


def test_redis_intentos_compartidos_y_ttl(estado_limitador_limpio):
    fake = FakeRedisLua()
    limitador.configurar_redis(url="rediss://fake:6379/0", cliente=fake, politica="fail_closed")
    req = _req("203.0.113.5", "/login")

    limitador.verificar_limite(req, "login", 2, 600)
    limitador.registrar_intento(req, "login")
    limitador.verificar_limite(req, "login", 2, 600)
    limitador.registrar_intento(req, "login")

    with pytest.raises(HTTPException) as exc:
        limitador.verificar_limite(req, "login", 2, 600)
    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) >= 1
    # Verifica que todas las claves escritas en Redis tienen TTL fijado.
    assert all(ttl > 0 for ttl in fake.ttls_ms.values())


def test_redis_fail_closed_responde_503_en_rutas_criticas_y_abre_circuito(estado_limitador_limpio):
    fake = FakeRedisLua(fallar=True)
    limitador.configurar_redis(url="rediss://fake:6379/0", cliente=fake, politica="fail_closed")
    req = _req("203.0.113.6", "/login")

    # 3 fallos abren el circuit breaker; todas responden 503 traducible.
    for _ in range(3):
        with pytest.raises(HTTPException) as exc:
            limitador.verificar_limite(req, "login", 10, 600)
        assert exc.value.status_code == 503
        assert exc.value.detail == "error.api.limitador_no_disponible"
        assert exc.value.headers["Retry-After"] == "30"

    assert limitador.estado_redis()["circuito_abierto"] is True
    llamadas_antes = fake.llamadas
    # Cuarta llamada falla rápido sin golpear Redis mientras el circuito está abierto.
    with pytest.raises(HTTPException) as exc:
        limitador.verificar_limite(req, "login-2fa", 5, 300)
    assert exc.value.status_code == 503
    assert fake.llamadas == llamadas_antes

    # Envío de correo bajo fail_closed retiene (no dispara spam).
    espera_correo = limitador.reservar_envio_correo(
        [("correo-u:1", 5, 600)], cooldown_clave="cd:1", cooldown_seg=60
    )
    assert espera_correo == 30


def test_redis_fail_open_degrada_a_memoria_sin_desactivar_limite(estado_limitador_limpio):
    fake = FakeRedisLua(fallar=True)
    limitador.configurar_redis(url="rediss://fake:6379/0", cliente=fake, politica="fail_open")
    req = _req("203.0.113.7", "/login")

    limitador.verificar_limite(req, "login", 2, 600)
    limitador.registrar_intento(req, "login")
    limitador.registrar_intento(req, "login")
    # Aun con Redis caído en fail_open, el limitador local sigue frenando fuerza bruta.
    with pytest.raises(HTTPException) as exc:
        limitador.verificar_limite(req, "login", 2, 600)
    assert exc.value.status_code == 429


def test_redis_reservar_envio_correo_atomico_y_cooldown(estado_limitador_limpio):
    fake = FakeRedisLua()
    limitador.configurar_redis(url="rediss://fake:6379/0", cliente=fake, politica="fail_closed")
    base = 1_700_000_000.0

    assert (
        limitador.reservar_envio_correo(
            [("u:1", 2, 600), ("c:1", 5, 600)],
            cooldown_clave="ent:1",
            cooldown_seg=60,
            ahora=base,
        )
        is None
    )
    # Cooldown activo a +10 s no debe consumir el segundo cupo de u:1 ni c:1.
    espera = limitador.reservar_envio_correo(
        [("u:1", 2, 600), ("c:1", 5, 600)],
        cooldown_clave="ent:1",
        cooldown_seg=60,
        ahora=base + 10,
    )
    assert espera is not None and espera >= 50
    assert len(fake.zsets["vie:rl:mail:u:1"]) == 1

    # Tras 61 s el segundo envío entra, y el tercero se bloquea por tope u:1=2 sin consumir c:1.
    assert (
        limitador.reservar_envio_correo(
            [("u:1", 2, 600), ("c:1", 5, 600)],
            cooldown_clave="ent:1",
            cooldown_seg=60,
            ahora=base + 61,
        )
        is None
    )
    espera2 = limitador.reservar_envio_correo(
        [("u:1", 2, 600), ("c:1", 5, 600)],
        cooldown_clave="ent:2",
        cooldown_seg=60,
        ahora=base + 130,
    )
    assert espera2 is not None and espera2 >= 1
    assert len(fake.zsets["vie:rl:mail:c:1"]) == 2


def test_redis_consumir_global_token_bucket(estado_limitador_limpio, monkeypatch):
    fake = FakeRedisLua()
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_MAX", 2)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_VENTANA", 60)
    limitador.configurar_redis(url="rediss://fake:6379/0", cliente=fake, politica="fail_closed")
    req = _req("203.0.113.8", "/acerca")

    assert limitador.consumir_global(req) is None
    assert limitador.consumir_global(req) is None
    espera = limitador.consumir_global(req)
    assert espera is not None and espera >= 1


def test_middleware_limite_global_usa_to_thread_con_redis(estado_limitador_limpio, monkeypatch):
    from app import main as app_main

    fake = FakeRedisLua()
    limitador.configurar_redis(url="rediss://fake:6379/0", cliente=fake, politica="fail_closed")
    llamado_to_thread = False
    original_to_thread = asyncio.to_thread

    async def spy_to_thread(fn, *args, **kwargs):
        nonlocal llamado_to_thread
        if fn is limitador.consumir_global:
            llamado_to_thread = True
        return await original_to_thread(fn, *args, **kwargs)

    monkeypatch.setattr(app_main.asyncio, "to_thread", spy_to_thread)
    req = _req("203.0.113.9", "/acerca")

    async def _call_next(_r):
        return SimpleNamespace(status_code=200)

    resp = asyncio.run(app_main.limite_global(req, _call_next))
    assert resp.status_code == 200
    assert llamado_to_thread is True


def test_clasificar_uso_secuencia_int4_umbrales():
    pct_ok, est_ok = monitoreo_escala.clasificar_uso_secuencia(100_000)
    assert est_ok == "ok" and pct_ok < 1.0

    pct_adv, est_adv = monitoreo_escala.clasificar_uso_secuencia(600_000_000)
    assert est_adv == "advertencia" and 25.0 <= pct_adv < 50.0

    pct_crit, est_crit = monitoreo_escala.clasificar_uso_secuencia(1_200_000_000)
    assert est_crit == "critico" and pct_crit >= 50.0

    pct_mig, est_mig = monitoreo_escala.clasificar_uso_secuencia(
        3_000_000_000, tipo_columna="bigint"
    )
    assert est_mig == "migrada" and pct_mig == 0.0

    pct_sd, est_sd = monitoreo_escala.clasificar_uso_secuencia(None)
    assert est_sd == "sin_datos" and pct_sd == 0.0


def test_estado_secuencias_int4_y_endpoint_plataforma_solo_superadmin(client):
    from app.auth import hash_password
    from app.models import CODIGO_PLATAFORMA, Conjunto, Organization

    # SQLite o PostgreSQL según el motor del test: ambos deben responder 200 a superadmin.
    with SessionLocal() as db:
        informe = monitoreo_escala.estado_secuencias_int4(db)
        assert "dialecto" in informe
        assert "secuencias" in informe
        if informe["dialecto"] == "postgresql":
            assert informe["soportado"] is True
            tablas = {s["tabla"] for s in informe["secuencias"]}
            assert {"visits", "packages", "notification_logs"}.issubset(tablas)
        else:
            assert informe["soportado"] is False
            assert informe["estado"] == "no_aplica"

        org = Organization(name="Org Secuencias PR1")
        db.add(org)
        db.flush()
        conj = Conjunto(
            organization_id=org.id,
            name="Conjunto Secuencias PR1",
            code="conj-sec-pr1",
            active=True,
        )
        db.add(conj)
        db.flush()
        admin = User(
            conjunto_id=conj.id,
            username="admin_sec_pr1",
            password_hash=hash_password("AdminSec123!"),
            role=ROLE_ADMIN,
            active=True,
        )
        superadmin = User(
            conjunto_id=None,
            username="super_sec_pr1",
            password_hash=hash_password("SuperSec123!"),
            role=ROLE_SUPERADMIN,
            active=True,
        )
        db.add_all([admin, superadmin])
        db.commit()
        admin_id, super_id, conj_id, org_id = admin.id, superadmin.id, conj.id, org.id

    try:
        # Admin de conjunto recibe 403; solo superadmin accede.
        r_login_admin = client.post(
            "/login",
            data={
                "conjunto": "conj-sec-pr1",
                "username": "admin_sec_pr1",
                "password": "AdminSec123!",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r_login_admin.status_code == 303
        r_admin = client.get("/api/plataforma/secuencias")
        assert r_admin.status_code == 403

        # Superadmin accede y recibe ambos bloques.
        r_login_super = client.post(
            "/login",
            data={
                "conjunto": CODIGO_PLATAFORMA,
                "username": "super_sec_pr1",
                "password": "SuperSec123!",
            },
            headers={"Origin": "http://testserver"},
            follow_redirects=False,
        )
        assert r_login_super.status_code == 303
        r_super = client.get("/api/plataforma/secuencias")
        assert r_super.status_code == 200
        datos = r_super.json()
        assert "secuencias" in datos
        assert "limitador" in datos
        assert datos["limitador"]["backend"] in ("memoria", "redis")
    finally:
        with SessionLocal() as db:
            db.query(User).filter(User.id.in_([admin_id, super_id])).delete(
                synchronize_session=False
            )
            db.query(Conjunto).filter(Conjunto.id == conj_id).delete(
                synchronize_session=False
            )
            db.query(Organization).filter(Organization.id == org_id).delete(
                synchronize_session=False
            )
            db.commit()


def test_estado_secuencias_int4_simulado_postgresql_y_plan_bigint(monkeypatch):
    class FakeResult:
        def __init__(self, rows=None, scalar_val=None):
            self._rows = rows or []
            self._scalar = scalar_val

        def fetchall(self):
            return self._rows

        def scalar(self):
            return self._scalar

    class FakePgSession:
        def get_bind(self):
            return SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))

        def execute(self, stmt, params=None):
            sql = str(stmt)
            if "information_schema.table_constraints" in sql:
                if params["tabla"] == "visits":
                    return FakeResult(
                        rows=[
                            ("notification_logs", "visit_id", "fk_notif_visit", "integer"),
                        ]
                    )
                return FakeResult(rows=[])
            if "information_schema.columns" in sql:
                return FakeResult(
                    rows=[
                        ("visits", "id", "integer"),
                        ("packages", "id", "bigint"),
                    ]
                )
            if "FROM pg_sequences" in sql:
                return FakeResult(
                    rows=[
                        ("public", "visits_id_seq", "integer", 600_000_000, 2_147_483_647),
                        ("public", "packages_id_seq", "bigint", 50_000, 9_223_372_036_854_775_807),
                    ]
                )
            if "pg_get_serial_sequence" in sql:
                tabla = params["tabla"]
                return FakeResult(scalar_val=f"public.{tabla}_id_seq")
            raise AssertionError(f"SQL no esperado: {sql}")

    fake_db = FakePgSession()
    informe = monitoreo_escala.estado_secuencias_int4(
        fake_db, tablas=(("visits", "id"), ("packages", "id"))
    )
    assert informe["soportado"] is True
    assert informe["estado"] == "advertencia"
    por_tabla = {s["tabla"]: s for s in informe["secuencias"]}
    assert por_tabla["visits"]["estado"] == "advertencia"
    assert por_tabla["packages"]["estado"] == "migrada"

    plan = migrar_bigint.construir_plan_bigint(fake_db, tablas=["visits", "packages"])
    plan_por_tabla = {p["tabla"]: p for p in plan}
    assert plan_por_tabla["packages"]["sentencias"] == []
    assert plan_por_tabla["visits"]["sentencias"] == [
        'ALTER SEQUENCE "visits_id_seq" AS bigint',
        'ALTER TABLE "visits" ALTER COLUMN "id" TYPE bigint',
        'ALTER TABLE "notification_logs" ALTER COLUMN "visit_id" TYPE bigint',
    ]


def test_script_migrar_bigint_rechaza_aplicar_sin_confirmacion(capsys):
    codigo = migrar_bigint.main(["--aplicar"])
    assert codigo == 2
    err = capsys.readouterr().err
    assert "--confirmar-ventana-mantenimiento" in err


def test_script_migrar_bigint_solo_estado_funciona(capsys):
    codigo = migrar_bigint.main(["--solo-estado"])
    assert codigo == 0
    salida = json.loads(capsys.readouterr().out)
    assert "dialecto" in salida
    assert "secuencias" in salida
