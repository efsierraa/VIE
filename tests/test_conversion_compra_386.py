"""Conversión de compra en Google Ads con confirmación pública sin token (#386)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from conftest import login
from starlette.responses import Response

from app.auth import (
    CONFIRMACION_COMPRA_COOKIE,
    create_confirmacion_compra,
    hash_password,
)
from app.database import SessionLocal
from app.main import _agregar_conversion_google_suscripcion
from app.models import Conjunto, Organization, PagoSuscripcion, Suscripcion, User
from app.utils import utcnow

ROOT = Path(__file__).resolve().parents[1]


def _cookie_de_respuesta(resp, nombre: str) -> str:
    for cabecera in resp.headers.get_list("set-cookie"):
        if cabecera.startswith(nombre + "="):
            return cabecera
    raise AssertionError(f"no se encontró la cookie {nombre}: {resp.headers}")


def _nonce_csp(resp) -> str:
    csp = resp.headers["content-security-policy"]
    coincidencia = re.search(r"script-src 'nonce-([^']+)' 'strict-dynamic'", csp)
    assert coincidencia, csp
    return coincidencia.group(1)


def _cookie_firmada(suscripcion_id: int) -> str:
    respuesta = Response()
    create_confirmacion_compra(respuesta, suscripcion_id)
    return respuesta.headers["set-cookie"].split(";")[0]


@pytest.fixture
def crear_entorno():
    creados: list[dict] = []

    def crear(
        *,
        estado: str = "activa",
        precio: int = 50000,
        moneda: str = "COP",
        periodo_inicio=None,
        periodo_fin=None,
        gracia_hasta=None,
        monto_pago: int | None = None,
    ) -> dict:
        sufijo = uuid4().hex[:6]
        codigo = f"c{sufijo}"
        username = f"admin_{sufijo}"
        with SessionLocal() as db:
            organizacion = Organization(name=f"Org Secreta {sufijo}")
            db.add(organizacion)
            db.flush()
            conjunto = Conjunto(
                organization_id=organizacion.id,
                name=f"Conjunto Secreto {sufijo}",
                code=codigo,
                pais="CO",
                active=estado == "activa",
            )
            db.add(conjunto)
            db.flush()
            admin = User(
                username=username,
                password_hash=hash_password("clave123"),
                nombres="Admin",
                apellidos="Comprador",
                role="admin",
                conjunto_id=conjunto.id,
                email=f"{username}@example.com",
                active=True,
            )
            db.add(admin)
            db.flush()
            ahora = utcnow()
            suscripcion = Suscripcion(
                conjunto_id=conjunto.id,
                admin_id=admin.id,
                estado=estado,
                proveedor="mercadopago",
                precio_cop=precio,
                moneda=moneda,
                payer_email=admin.email,
                checkout_token=f"token-{sufijo}-" + "x" * 20,
                periodo_inicio=periodo_inicio if periodo_inicio is not None else ahora,
                periodo_fin=periodo_fin if periodo_fin is not None else ahora + timedelta(days=30),
                gracia_hasta=gracia_hasta,
            )
            db.add(suscripcion)
            db.flush()
            if monto_pago is not None:
                db.add(
                    PagoSuscripcion(
                        suscripcion_id=suscripcion.id,
                        proveedor="mercadopago",
                        referencia=f"qa-{sufijo}",
                        monto_cop=monto_pago,
                        moneda="COP",
                        pagado_en=ahora,
                        periodo_inicio=ahora,
                        periodo_fin=ahora + timedelta(days=30),
                    )
                )
            db.commit()
            datos = {
                "organizacion_id": organizacion.id,
                "conjunto_id": conjunto.id,
                "organizacion": organizacion.name,
                "conjunto": conjunto.name,
                "codigo": codigo,
                "admin_id": admin.id,
                "username": username,
                "email": admin.email,
                "suscripcion_id": suscripcion.id,
                "token": suscripcion.checkout_token,
            }
            creados.append(datos)
            return datos

    yield crear

    with SessionLocal() as db:
        for datos in creados:
            db.query(PagoSuscripcion).filter(
                PagoSuscripcion.suscripcion_id == datos["suscripcion_id"]
            ).delete(synchronize_session=False)
            db.query(Suscripcion).filter(
                Suscripcion.id == datos["suscripcion_id"]
            ).delete(synchronize_session=False)
        for datos in creados:
            db.query(User).filter(User.id == datos["admin_id"]).delete(
                synchronize_session=False
            )
            db.query(Conjunto).filter(Conjunto.id == datos["conjunto_id"]).delete(
                synchronize_session=False
            )
            db.query(Organization).filter(
                Organization.id == datos["organizacion_id"]
            ).delete(synchronize_session=False)
        db.commit()


def test_retorno_pago_redirige_a_confirmacion_y_convierte_una_vez(client, crear_entorno):
    datos = crear_entorno(precio=50000, moneda="COP")
    client.cookies.clear()

    retorno = client.get(
        f"/suscripcion/estado/{datos['token']}/pago", follow_redirects=False
    )
    assert retorno.status_code == 303
    assert retorno.headers["location"] == "/suscripcion/confirmada"
    cookie = _cookie_de_respuesta(retorno, CONFIRMACION_COMPRA_COOKIE)
    assert "httponly" in cookie.lower()
    assert "path=/suscripcion" in cookie.lower()
    assert "samesite=lax" in cookie.lower()

    confirmacion = client.get("/suscripcion/confirmada")
    assert confirmacion.status_code == 200
    html = confirmacion.text
    assert "medicion.js?v=" in html
    assert 'data-gtm-contenedor="GTM-M8SMKDRH"' in html
    assert f'data-compra-valor="50000"' in html
    assert 'data-compra-moneda="COP"' in html
    assert f'data-compra-transaccion="vie-suscripcion-{datos["suscripcion_id"]}"' in html
    assert (
        'data-compra-destino="AW-18659109268/O6gYCLay1NUdEJTTrcFF"' in html
    )
    assert "Pago aprobado" in html
    assert "Tus datos personales" in html
    _nonce_csp(confirmacion)
    for secreto in (
        datos["token"],
        datos["organizacion"],
        datos["conjunto"],
        datos["codigo"],
        datos["username"],
        datos["email"],
    ):
        assert secreto not in html
    assert "data-estado-url" not in html
    with SessionLocal() as db:
        suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
        assert suscripcion.conversion_google_en is not None

    recarga = client.get("/suscripcion/confirmada")
    assert recarga.status_code == 200
    assert "medicion.js?v=" in recarga.text
    assert "Pago aprobado" in recarga.text
    assert "data-compra-valor" not in recarga.text
    assert "data-compra-transaccion" not in recarga.text
    assert "data-compra-destino" not in recarga.text

    repetido = client.get(
        f"/suscripcion/estado/{datos['token']}/pago", follow_redirects=False
    )
    assert repetido.status_code == 200
    assert "Pago aprobado" in repetido.text
    assert "medicion.js" not in repetido.text
    assert "googletagmanager" not in repetido.headers["content-security-policy"]


def test_estado_sin_retorno_de_pago_no_redirige_ni_convierte(client, crear_entorno):
    datos = crear_entorno()
    client.cookies.clear()

    estado = client.get(f"/suscripcion/estado/{datos['token']}")
    assert estado.status_code == 200
    assert "Pago aprobado" in estado.text
    assert "medicion.js" not in estado.text
    assert "script-src 'self'" in estado.headers["content-security-policy"]
    with SessionLocal() as db:
        assert db.get(Suscripcion, datos["suscripcion_id"]).conversion_google_en is None

    manual = client.get(
        f"/suscripcion/estado/{datos['token']}?manual=1", follow_redirects=False
    )
    assert manual.status_code == 200
    assert "medicion.js" not in manual.text
    assert "script-src 'self'" in manual.headers["content-security-policy"]
    with SessionLocal() as db:
        assert db.get(Suscripcion, datos["suscripcion_id"]).conversion_google_en is None


def test_manual_activa_no_redirige_a_confirmacion(client, crear_entorno):
    datos = crear_entorno(estado="pendiente", periodo_inicio=None, periodo_fin=None)
    client.cookies.clear()

    pendiente = client.get(
        f"/suscripcion/estado/{datos['token']}?manual=1", follow_redirects=False
    )
    assert pendiente.status_code == 200
    with SessionLocal() as db:
        suscripcion = db.get(Suscripcion, datos["suscripcion_id"])
        suscripcion.estado = "activa"
        suscripcion.periodo_inicio = utcnow()
        suscripcion.periodo_fin = utcnow() + timedelta(days=30)
        db.commit()

    activa = client.get(
        f"/suscripcion/estado/{datos['token']}?manual=1", follow_redirects=False
    )
    assert activa.status_code == 200
    assert "medicion.js" not in activa.text
    with SessionLocal() as db:
        assert db.get(Suscripcion, datos["suscripcion_id"]).conversion_google_en is None


def test_no_redirige_si_el_pago_es_viejo_o_no_esta_vigente(client, crear_entorno):
    viejo = crear_entorno(
        periodo_inicio=utcnow() - timedelta(days=31),
        periodo_fin=utcnow() + timedelta(days=10),
    )
    vencido = crear_entorno(
        periodo_inicio=utcnow() - timedelta(days=40),
        periodo_fin=utcnow() - timedelta(days=2),
        gracia_hasta=utcnow() - timedelta(days=1),
    )
    client.cookies.clear()

    for datos in (viejo, vencido):
        r = client.get(
            f"/suscripcion/estado/{datos['token']}/pago", follow_redirects=False
        )
        assert r.status_code == 200
        assert "medicion.js" not in r.text
        with SessionLocal() as db:
            assert (
                db.get(Suscripcion, datos["suscripcion_id"]).conversion_google_en
                is None
            )


def test_confirmada_exige_cookie_valida_y_suscripcion_vigente(client, crear_entorno):
    client.cookies.clear()
    sin_cookie = client.get("/suscripcion/confirmada", follow_redirects=False)
    assert sin_cookie.status_code == 303
    assert sin_cookie.headers["location"] == "/suscribirse"
    assert "medicion.js" not in sin_cookie.text

    falsa = client.get(
        "/suscripcion/confirmada",
        headers={"Cookie": f"{CONFIRMACION_COMPRA_COOKIE}=no-es-valido"},
        follow_redirects=False,
    )
    assert falsa.status_code == 303
    assert falsa.headers["location"] == "/suscribirse"

    datos = crear_entorno(estado="pendiente", periodo_inicio=None, periodo_fin=None)
    cookie = _cookie_firmada(datos["suscripcion_id"])
    pendiente = client.get(
        "/suscripcion/confirmada",
        headers={"Cookie": cookie},
        follow_redirects=False,
    )
    assert pendiente.status_code == 303
    assert pendiente.headers["location"] == "/suscribirse"
    assert "medicion.js" not in pendiente.text
    with SessionLocal() as db:
        assert (
            db.get(Suscripcion, datos["suscripcion_id"]).conversion_google_en is None
        )


def test_admin_con_sesion_ve_confirmacion_sin_datos_de_cuenta(client, crear_entorno):
    datos = crear_entorno()
    login(
        client,
        datos["username"],
        password="clave123",
        conjunto=datos["codigo"],
    )
    retorno = client.get(
        f"/suscripcion/estado/{datos['token']}/pago", follow_redirects=False
    )
    assert retorno.status_code == 303
    assert retorno.headers["location"] == "/suscripcion/confirmada"
    confirmacion = client.get("/suscripcion/confirmada")
    assert confirmacion.status_code == 200
    html = confirmacion.text
    assert "medicion.js?v=" in html
    assert "data-compra-valor=\"50000\"" in html
    for dato in (
        datos["username"],
        datos["conjunto"],
        datos["organizacion"],
        datos["email"],
    ):
        assert dato not in html
    assert "data-estado-url" not in html


def test_conversion_valor_y_moneda_distintos(client, crear_entorno):
    datos = crear_entorno(precio=135000, moneda="COP")
    client.cookies.clear()
    retorno = client.get(
        f"/suscripcion/estado/{datos['token']}/pago", follow_redirects=False
    )
    assert retorno.status_code == 303
    confirmacion = client.get("/suscripcion/confirmada")
    assert confirmacion.status_code == 200
    assert 'data-compra-valor="135000"' in confirmacion.text
    assert 'data-compra-moneda="COP"' in confirmacion.text


def test_token_invalido_en_retorno_no_mide(client):
    r = client.get("/suscripcion/estado/corto/pago")
    assert r.status_code == 404
    assert "medicion.js" not in r.text
    assert "googletagmanager" not in r.headers["content-security-policy"]


def test_migracion_conversion_google_es_idempotente():
    _agregar_conversion_google_suscripcion()
    _agregar_conversion_google_suscripcion()


def test_confirmada_rechaza_suscripcion_fuera_de_ventana(client, crear_entorno):
    datos = crear_entorno(
        periodo_inicio=utcnow() - timedelta(days=31),
        periodo_fin=utcnow() + timedelta(days=10),
    )
    cookie = _cookie_firmada(datos["suscripcion_id"])
    r = client.get(
        "/suscripcion/confirmada",
        headers={"Cookie": cookie},
        follow_redirects=False,
    )
    assert r.status_code == 303
    assert r.headers["location"] == "/suscribirse"
    assert "medicion.js" not in r.text
    with SessionLocal() as db:
        assert db.get(Suscripcion, datos["suscripcion_id"]).conversion_google_en is None


def test_conversion_usa_monto_del_primer_pago(client, crear_entorno):
    datos = crear_entorno(precio=50000, monto_pago=47000)
    client.cookies.clear()
    retorno = client.get(
        f"/suscripcion/estado/{datos['token']}/pago", follow_redirects=False
    )
    assert retorno.status_code == 303
    confirmacion = client.get("/suscripcion/confirmada")
    assert confirmacion.status_code == 200
    assert 'data-compra-valor="47000"' in confirmacion.text


def test_confirmacion_sin_precio_valido_no_falla_ni_expone_conversion(
    client, crear_entorno
):
    datos = crear_entorno(precio=0)
    client.cookies.clear()
    retorno = client.get(
        f"/suscripcion/estado/{datos['token']}/pago", follow_redirects=False
    )
    assert retorno.status_code == 303
    confirmacion = client.get("/suscripcion/confirmada")
    assert confirmacion.status_code == 200
    assert "Pago aprobado" in confirmacion.text
    assert "data-compra-valor" not in confirmacion.text
    with SessionLocal() as db:
        assert (
            db.get(Suscripcion, datos["suscripcion_id"]).conversion_google_en
            is None
        )


@pytest.mark.skipif(shutil.which("node") is None, reason="node no está instalado")
def test_medicion_js_emite_conversion_google_solo_con_consentimiento():
    script = r"""
const fs = require('fs');
const vm = require('vm');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const codigo = fs.readFileSync(input.modulo, 'utf8');

function crearEntorno(escenario) {
  let cookies = escenario.cookie || '';
  function etiqueta(id) {
    return {
      id,
      hidden: true,
      dataset: {},
      textContent: '',
      listeners: {},
      addEventListener(tipo, mano) { this.listeners[tipo] = mano; },
      focus() {},
      contains() { return false; }
    };
  }
  const aviso = etiqueta('aviso');
  aviso.dataset = { msgAceptada: 'aceptada', msgRechazada: 'rechazada' };
  const aceptar = etiqueta('aceptar');
  const rechazar = etiqueta('rechazar');
  const preferencias = etiqueta('preferencias');
  const estado = etiqueta('estado');
  const nodos = {
    '[data-medicion-aviso]': aviso,
    '[data-medicion-aceptar]': aceptar,
    '[data-medicion-rechazar]': rechazar,
    '[data-medicion-preferencias]': preferencias
  };
  const scripts = [];
  const document = {
    currentScript: {
      dataset: Object.assign(
        {
          gtmContenedor: 'GTM-M8SMKDRH',
          medicionCookie: 'vie_medicion',
          medicionDuracion: '15552000',
          medicionAnuncio: 'Medición de visitas'
        },
        escenario.dataset || {}
      ),
      nonce: 'nonce-1',
      getAttribute(nombre) { return nombre === 'nonce' ? 'nonce-1' : null; }
    },
    get cookie() { return cookies; },
    set cookie(valor) {
      const limpio = String(valor).split(';')[0];
      const corte = limpio.indexOf('=');
      if (corte <= 0) return;
      const nombre = limpio.slice(0, corte);
      const contenido = limpio.slice(corte + 1);
      const borrar = /max-age=0/i.test(String(valor)) || contenido === '';
      const actuales = cookies ? cookies.split('; ').filter(Boolean) : [];
      const otras = actuales.filter((c) => c.split('=')[0] !== nombre);
      if (!borrar) otras.push(nombre + '=' + contenido);
      cookies = otras.join('; ');
    },
    querySelector(selector) {
      return Object.prototype.hasOwnProperty.call(nodos, selector) ? nodos[selector] : null;
    },
    getElementById(id) { return id === 'medicion-estado' ? estado : null; },
    createElement(tag) {
      return { tagName: String(tag).toUpperCase(), src: '', setAttribute(nombre, valor) { this[nombre] = valor; } };
    },
    head: {
      appendChild(elemento) {
        scripts.push(elemento);
        if (typeof elemento.onload === "function") elemento.onload();
      }
    },
    addEventListener() {}
  };
  const window = { location: { protocol: 'https:', hostname: 'www.vie-app.co' }, dataLayer: [] };
  const avisos = [];
  const consoleStub = { warn: (...partes) => avisos.push(partes.map(String).join(' ')), log() {} };
  const contexto = vm.createContext({ window, document, console: consoleStub });
  vm.runInContext(codigo, contexto);
  return { window, document, scripts, avisos, aceptar, rechazar, preferencias, aviso };
}

function resumen(env) {
  return Array.from(env.window.dataLayer).map((x, i) => {
    if (x && typeof x === 'object' && typeof x.length === 'number' && x[0] === 'event') {
      const parametros = x[2] || {};
      return {
        i,
        command: x[0],
        event: x[1],
        send_to: parametros.send_to,
        value: parametros.value,
        currency: parametros.currency,
        transaction_id: parametros.transaction_id
      };
    }
    if (x && typeof x === 'object' && typeof x.length === 'number' && x[0] === 'consent') {
      return { i, consent: x[1], storage: x[2] };
    }
    return { i, tipo: typeof x };
  });
}

const datos = {
  compraValor: '50000',
  compraMoneda: 'COP',
  compraTransaccion: 'vie-suscripcion-7',
  compraDestino: 'AW-18659109268/O6gYCLay1NUdEJTTrcFF'
};
const escenarios = {};

{
  const env = crearEntorno({ cookie: '', dataset: datos });
  escenarios.sin_decision_ante = resumen(env);
  escenarios.sin_decision_aviso = env.aviso.hidden === false;
  env.aceptar.listeners.click();
  escenarios.sin_decision_despues = resumen(env);
  escenarios.sin_decision_cookie = env.document.cookie;
  env.aceptar.listeners.click();
  escenarios.sin_decision_doble = resumen(env);
}

{
  const env = crearEntorno({ cookie: '__Host-vie_medicion=1', dataset: datos });
  escenarios.aceptada = resumen(env);
  escenarios.aceptada_scripts = env.scripts.map((s) => s.src || '');
}

{
  const env = crearEntorno({ cookie: '__Host-vie_medicion=0', dataset: datos });
  escenarios.rechazada = resumen(env);
  escenarios.rechazada_aviso = env.aviso.hidden === true;
}

{
  const env = crearEntorno({ cookie: '__Host-vie_medicion=1', dataset: {} });
  escenarios.sin_datos = resumen(env);
}

{
  const env = crearEntorno({
    cookie: '__Host-vie_medicion=1',
    dataset: {
      compraValor: '0',
      compraMoneda: 'COP',
      compraTransaccion: 'vie-suscripcion-7',
      compraDestino: 'AW-18659109268/O6gYCLay1NUdEJTTrcFF'
    }
  });
  escenarios.datos_invalidos = resumen(env);
  escenarios.datos_invalidos_avisos = env.avisos;
}

{
  const env = crearEntorno({
    cookie: '__Host-vie_medicion=1',
    dataset: {
      compraValor: '50000',
      compraMoneda: 'COP',
      compraTransaccion: 'vie-suscripcion-7'
    }
  });
  escenarios.sin_destino = resumen(env);
  escenarios.sin_destino_avisos = env.avisos;
}

{
  const env = crearEntorno({
    cookie: '__Host-vie_medicion=1',
    dataset: {
      compraValor: '50000',
      compraMoneda: 'COP',
      compraTransaccion: 'vie-suscripcion-7',
      compraDestino: 'https://invalido.example'
    }
  });
  escenarios.destino_invalido = resumen(env);
}

console.log(JSON.stringify(escenarios));
"""
    resultado = subprocess.run(
        ["node", "-e", script],
        input=json.dumps({"modulo": str(ROOT / "app" / "static" / "js" / "medicion.js")}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    datos = json.loads(resultado.stdout)

    def compras(entradas):
        return [
            entrada
            for entrada in entradas
            if entrada.get("command") == "event" and entrada.get("event") == "conversion"
        ]

    assert len(compras(datos["sin_decision_ante"])) == 0
    assert datos["sin_decision_aviso"] is True
    despues = compras(datos["sin_decision_despues"])
    assert despues == [
        {
            "i": despues[0]["i"],
            "command": "event",
            "event": "conversion",
            "send_to": "AW-18659109268/O6gYCLay1NUdEJTTrcFF",
            "value": 50000,
            "currency": "COP",
            "transaction_id": "vie-suscripcion-7",
        }
    ]
    assert "__Host-vie_medicion=1" in datos["sin_decision_cookie"]
    assert len(compras(datos["sin_decision_doble"])) == 1

    aceptada = compras(datos["aceptada"])
    assert len(aceptada) == 1
    assert aceptada[0]["send_to"] == "AW-18659109268/O6gYCLay1NUdEJTTrcFF"
    assert aceptada[0]["value"] == 50000
    assert aceptada[0]["currency"] == "COP"
    assert aceptada[0]["transaction_id"] == "vie-suscripcion-7"
    concesiones = [
        entrada
        for entrada in datos["aceptada"]
        if entrada.get("consent") == "update"
    ]
    assert concesiones and concesiones[-1]["storage"]["ad_storage"] == "granted"
    assert concesiones[-1]["i"] < aceptada[0]["i"]
    assert any("gtm.js?id=GTM-M8SMKDRH" in src for src in datos["aceptada_scripts"])

    assert len(compras(datos["rechazada"])) == 0
    assert datos["rechazada_aviso"] is True
    assert len(compras(datos["sin_datos"])) == 0
    assert len(compras(datos["datos_invalidos"])) == 0
    assert datos["datos_invalidos_avisos"]
    assert len(compras(datos["sin_destino"])) == 0
    assert any("incompletos" in aviso for aviso in datos["sin_destino_avisos"])
    assert len(compras(datos["destino_invalido"])) == 0
