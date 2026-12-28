"""Pruebas de límites globales, IP detrás de proxy, memoria acotada y 413."""
import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from ipaddress import ip_network

import httpx
import pytest
from fastapi import HTTPException, Request
from fastapi.testclient import TestClient

import app.limitador as limitador
from app.main import app
from app.routers import api as api_mod
from conftest import login


@pytest.fixture(autouse=True)
def _limitador_limpio():
    limitador.reiniciar()
    yield
    limitador.reiniciar()


def _request(cabeceras=None, peer="10.0.0.5"):
    headers = [
        (nombre.lower().encode("latin1"), valor.encode("latin1"))
        for nombre, valor in (cabeceras or [])
    ]
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": headers,
            "client": (peer, 12345),
        }
    )


def _scope(cabeceras=None, content_length=None):
    headers = [
        (nombre.lower().encode("latin1"), valor.encode("latin1"))
        for nombre, valor in (cabeceras or [])
    ]
    if content_length is not None:
        headers.append((b"content-length", str(content_length).encode("ascii")))
    return {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": headers,
        "client": ("198.51.100.10", 12345),
        "server": ("testserver", 80),
    }


def _activar_global(monkeypatch, maximo=2, ventana=60):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_MAX", maximo)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_VENTANA", ventana)


def _confiar_proxy(monkeypatch):
    monkeypatch.setattr(limitador, "CONFIAR_PROXY", True)


def test_limite_global_mensaje_en_ingles(client, monkeypatch):
    _activar_global(monkeypatch, maximo=1)
    client.cookies.set("vie_idioma", "en")
    try:
        assert client.get("/acerca").status_code == 200
        respuesta = client.get("/acerca")
        assert respuesta.status_code == 429
        assert respuesta.json()["detail"] == "Too many requests; try again in a few seconds"
        assert int(respuesta.headers["retry-after"]) >= 1
    finally:
        client.cookies.clear()


def test_413_mensaje_en_ingles(client, monkeypatch):
    _activar_global(monkeypatch, maximo=10)
    monkeypatch.setattr(limitador, "MAX_SOLICITUD_BYTES", 1024)
    client.cookies.set("vie_idioma", "en")
    try:
        respuesta = client.post(
            "/login",
            content=b"x" * 2048,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert respuesta.status_code == 413
        assert respuesta.json()["detail"] == "The request exceeds the maximum allowed size"
        assert respuesta.headers["x-request-id"]
        assert "default-src 'self'" in respuesta.headers["content-security-policy"]
    finally:
        client.cookies.clear()


def test_limite_global_responde_429_con_retry_after_y_cabeceras(client, monkeypatch):
    _activar_global(monkeypatch, maximo=3)
    for _ in range(3):
        assert client.get("/acerca").status_code == 200
    respuesta = client.get("/acerca")
    assert respuesta.status_code == 429
    assert int(respuesta.headers["retry-after"]) >= 1
    assert "Demasiadas solicitudes" in respuesta.text
    assert respuesta.headers["x-request-id"]
    assert "default-src 'self'" in respuesta.headers["content-security-policy"]


def test_limite_global_se_recupera_al_terminar_la_ventana(monkeypatch):
    reloj = [1000.0]
    monkeypatch.setattr(limitador, "_ahora", lambda: reloj[0])
    _activar_global(monkeypatch, maximo=1, ventana=60)
    cliente = TestClient(app, client=("198.51.100.10", 1234))
    assert cliente.get("/acerca").status_code == 200
    bloqueada = cliente.get("/acerca")
    assert bloqueada.status_code == 429
    assert 55 <= int(bloqueada.headers["retry-after"]) <= 60

    reloj[0] += 30
    bloqueada = cliente.get("/acerca")
    assert bloqueada.status_code == 429
    assert 25 <= int(bloqueada.headers["retry-after"]) <= 31

    reloj[0] += 31
    assert cliente.get("/acerca").status_code == 200


def test_rechazos_repetidos_no_congelan_la_recarga(monkeypatch):
    reloj = [1000.0]
    monkeypatch.setattr(limitador, "_ahora", lambda: reloj[0])
    _activar_global(monkeypatch, maximo=1, ventana=60)
    monkeypatch.setattr(limitador, "MODO_IP", "cf-connecting-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    _confiar_proxy(monkeypatch)
    peticion = _request(cabeceras=[("cf-connecting-ip", "198.51.100.7")])
    assert limitador.consumir_global(peticion) is None
    for paso in range(1, 6):
        reloj[0] = 1000.0 + paso * 10
        espera = limitador.consumir_global(peticion)
        assert espera is not None and espera >= 1
    reloj[0] = 1061.0
    assert limitador.consumir_global(peticion) is None


def test_corte_cierra_respuesta_si_la_app_ya_inicio(monkeypatch):
    monkeypatch.setattr(limitador, "MAX_SOLICITUD_BYTES", 10)
    salida = []

    async def receive():
        return {"type": "http.request", "body": b"x" * 20, "more_body": False}

    async def send(mensaje):
        salida.append(mensaje)

    async def app_inicia_y_lee(scope, recibir, enviar):
        await enviar({"type": "http.response.start", "status": 200, "headers": []})
        await enviar(
            {"type": "http.response.body", "body": b"parcial", "more_body": True}
        )
        await recibir()

    asyncio.run(
        limitador.LimiteSolicitudMiddleware(app_inicia_y_lee)(_scope(), receive, send)
    )
    assert salida[0]["type"] == "http.response.start"
    assert salida[0]["status"] == 200
    assert salida[-1]["type"] == "http.response.body"
    assert salida[-1]["more_body"] is False


def test_verificar_limite_acota_max_intentos_al_tope(monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    monkeypatch.setattr(limitador, "_ahora", lambda: 1000.0)
    peticion = _request()
    for _ in range(limitador.MAX_EVENTOS_POR_CLAVE):
        limitador.registrar_intento(peticion, "x")
    with pytest.raises(HTTPException) as error:
        limitador.verificar_limite(
            peticion, "x", limitador.MAX_EVENTOS_POR_CLAVE + 100, 3600
        )
    assert error.value.status_code == 429


def test_limite_global_aisla_por_ip(monkeypatch):
    _activar_global(monkeypatch, maximo=2)
    cliente_a = TestClient(app, client=("198.51.100.10", 1234))
    cliente_b = TestClient(app, client=("203.0.113.20", 1234))
    assert cliente_a.get("/acerca").status_code == 200
    assert cliente_a.get("/acerca").status_code == 200
    assert cliente_a.get("/acerca").status_code == 429
    assert cliente_b.get("/acerca").status_code == 200


def test_sin_proxy_configurado_se_ignoran_cabeceras_falsificadas(monkeypatch):
    _activar_global(monkeypatch, maximo=2)
    monkeypatch.setattr(limitador, "MODO_IP", "")
    cliente = TestClient(app, client=("203.0.113.9", 1234))
    for indice in range(2):
        r = cliente.get(
            "/acerca",
            headers={
                "X-Forwarded-For": f"192.0.2.{indice + 1}",
                "CF-Connecting-IP": f"192.0.2.{indice + 10}",
            },
        )
        assert r.status_code == 200
    r = cliente.get(
        "/acerca",
        headers={
            "X-Forwarded-For": "192.0.2.99",
            "CF-Connecting-IP": "192.0.2.100",
        },
    )
    assert r.status_code == 429


def test_xff_repetida_se_rechaza_y_usa_socket(monkeypatch):
    monkeypatch.setattr(limitador, "MODO_IP", "x-forwarded-for")
    monkeypatch.setattr(limitador, "PROXY_HOPS", 1)
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    _confiar_proxy(monkeypatch)
    peticion = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [
                (b"x-forwarded-for", b"198.51.100.7"),
                (b"x-forwarded-for", b"203.0.113.99"),
            ],
            "client": ("10.0.0.5", 12345),
        }
    )
    assert limitador.ip_cliente(peticion) == "10.0.0.5"


def test_429_prevalece_sobre_413_y_no_lee_el_cuerpo(client, monkeypatch):
    _activar_global(monkeypatch, maximo=1)
    monkeypatch.setattr(limitador, "MAX_SOLICITUD_BYTES", 1024)
    assert client.get("/acerca").status_code == 200
    respuesta = client.post(
        "/login",
        content=b"x" * 2048,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert respuesta.status_code == 429
    assert respuesta.headers["retry-after"]
    assert "supera el tamaño" not in respuesta.text


def test_redes_confiables_aceptan_ipv4_mapeada_en_ipv6(monkeypatch):
    monkeypatch.setattr(
        limitador, "PROXIES_CONFIABLES", (ip_network("::ffff:10.0.0.0/104"),)
    )
    assert limitador._ip_en_redes("::ffff:10.0.0.5") is True
    monkeypatch.setattr(
        limitador, "PROXIES_CONFIABLES", (ip_network("10.0.0.0/8"),)
    )
    assert limitador._ip_en_redes("::ffff:10.0.0.5") is True
    monkeypatch.setattr(
        limitador, "PROXIES_CONFIABLES", (ip_network("2001:db8::/32"),)
    )
    assert limitador._ip_en_redes("2001:db8::1") is True
    assert limitador._ip_en_redes("::ffff:10.0.0.5") is False


def test_ip_cliente_xff_toma_saltos_desde_la_derecha(monkeypatch):
    monkeypatch.setattr(limitador, "MODO_IP", "x-forwarded-for")
    monkeypatch.setattr(limitador, "PROXY_HOPS", 2)
    monkeypatch.setattr(
        limitador, "PROXIES_CONFIABLES", (ip_network("10.0.0.0/8"),)
    )
    peticion = _request(
        cabeceras=[("x-forwarded-for", "6.6.6.6, 198.51.100.7, 10.0.0.6")],
        peer="10.0.0.5",
    )
    assert limitador.ip_cliente(peticion) == "198.51.100.7"

    falsificada = _request(
        cabeceras=[("x-forwarded-for", "7.7.7.7, 198.51.100.7, 10.0.0.6")],
        peer="10.0.0.5",
    )
    assert limitador.ip_cliente(falsificada) == "198.51.100.7"

    salto_no_confiable = _request(
        cabeceras=[("x-forwarded-for", "6.6.6.6, 198.51.100.7, 203.0.113.99")],
        peer="10.0.0.5",
    )
    assert limitador.ip_cliente(salto_no_confiable) == "10.0.0.5"

    corta = _request(
        cabeceras=[("x-forwarded-for", "198.51.100.7")],
        peer="10.0.0.5",
    )
    assert limitador.ip_cliente(corta) == "10.0.0.5"

    invalida = _request(
        cabeceras=[("x-forwarded-for", "no-es-ip, tampoco")],
        peer="10.0.0.5",
    )
    assert limitador.ip_cliente(invalida) == "10.0.0.5"

    peer_no_confiable = _request(
        cabeceras=[("x-forwarded-for", "6.6.6.6, 198.51.100.7, 10.0.0.6")],
        peer="203.0.113.50",
    )
    assert limitador.ip_cliente(peer_no_confiable) == "203.0.113.50"


def test_xff_varios_saltos_sin_redes_se_ignora(monkeypatch):
    monkeypatch.setattr(limitador, "MODO_IP", "x-forwarded-for")
    monkeypatch.setattr(limitador, "PROXY_HOPS", 2)
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    monkeypatch.setattr(limitador, "CONFIAR_PROXY", True)
    peticion = _request(
        cabeceras=[("x-forwarded-for", "6.6.6.6, 198.51.100.7, 10.0.0.6")],
        peer="10.0.0.5",
    )
    assert limitador.ip_cliente(peticion) == "10.0.0.5"


def test_cabecera_se_ignora_sin_redes_ni_opt_in_explicito(monkeypatch):
    monkeypatch.setattr(limitador, "MODO_IP", "cf-connecting-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    monkeypatch.setattr(limitador, "CONFIAR_PROXY", False)
    peticion = _request(
        cabeceras=[("cf-connecting-ip", "198.51.100.7")], peer="10.0.0.5"
    )
    assert limitador.ip_cliente(peticion) == "10.0.0.5"


def test_xff_falsificado_no_evade_el_limite_global(monkeypatch):
    _activar_global(monkeypatch, maximo=2)
    monkeypatch.setattr(limitador, "MODO_IP", "x-forwarded-for")
    monkeypatch.setattr(limitador, "PROXY_HOPS", 2)
    monkeypatch.setattr(
        limitador, "PROXIES_CONFIABLES", (ip_network("10.0.0.0/8"),)
    )
    cliente = TestClient(app, client=("10.0.0.5", 1234))
    for _ in range(2):
        r = cliente.get(
            "/acerca",
            headers={"X-Forwarded-For": "6.6.6.6, 198.51.100.7, 10.0.0.6"},
        )
        assert r.status_code == 200
    r = cliente.get(
        "/acerca",
        headers={"X-Forwarded-For": "9.9.9.9, 198.51.100.7, 10.0.0.6"},
    )
    assert r.status_code == 429
    r = cliente.get(
        "/acerca",
        headers={"X-Forwarded-For": "6.6.6.6, 198.51.100.8, 10.0.0.6"},
    )
    assert r.status_code == 200


def test_modo_ip_entorno_acepta_x_real_ip(monkeypatch):
    monkeypatch.setenv("VIE_CLIENT_IP_HEADER", "X-Real-IP")
    assert limitador._modo_ip_entorno() == "x-real-ip"


def test_ip_cliente_x_real_ip_y_cabecera_duplicada(monkeypatch):
    monkeypatch.setattr(limitador, "MODO_IP", "x-real-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    _confiar_proxy(monkeypatch)

    peticion = _request(cabeceras=[("x-real-ip", "198.51.100.7")])
    assert limitador.ip_cliente(peticion) == "198.51.100.7"

    duplicada = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [
                (b"x-real-ip", b"198.51.100.7"),
                (b"x-real-ip", b"198.51.100.8"),
            ],
            "client": ("10.0.0.5", 1234),
        }
    )
    assert limitador.ip_cliente(duplicada) == "10.0.0.5"

    invalida = _request(cabeceras=[("x-real-ip", "no-es-ip")])
    assert limitador.ip_cliente(invalida) == "10.0.0.5"

    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    monkeypatch.setattr(limitador, "CONFIAR_PROXY", False)
    sin_opt_in = _request(cabeceras=[("x-real-ip", "198.51.100.7")])
    assert limitador.ip_cliente(sin_opt_in) == "10.0.0.5"


def test_x_real_ip_aisla_el_limite_global(monkeypatch):
    _activar_global(monkeypatch, maximo=2)
    monkeypatch.setattr(limitador, "MODO_IP", "x-real-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    _confiar_proxy(monkeypatch)
    cliente = TestClient(app, client=("10.0.0.5", 1234))
    for indice in range(2):
        r = cliente.get(
            "/acerca",
            headers={
                "X-Real-IP": "198.51.100.7",
                "X-Forwarded-For": f"192.0.2.{indice + 1}",
            },
        )
        assert r.status_code == 200
    r = cliente.get(
        "/acerca",
        headers={"X-Real-IP": "198.51.100.7", "X-Forwarded-For": "192.0.2.99"},
    )
    assert r.status_code == 429
    r = cliente.get("/acerca", headers={"X-Real-IP": "198.51.100.8"})
    assert r.status_code == 200


def test_ip_cliente_cf_connecting_ip_y_peer_no_confiable(monkeypatch):
    monkeypatch.setattr(limitador, "MODO_IP", "cf-connecting-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    _confiar_proxy(monkeypatch)

    peticion = _request(
        cabeceras=[
            ("cf-connecting-ip", "198.51.100.7"),
            ("x-forwarded-for", "6.6.6.6"),
        ]
    )
    assert limitador.ip_cliente(peticion) == "198.51.100.7"

    duplicada = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "headers": [
                (b"cf-connecting-ip", b"198.51.100.7"),
                (b"cf-connecting-ip", b"198.51.100.8"),
            ],
            "client": ("10.0.0.5", 1234),
        }
    )
    assert limitador.ip_cliente(duplicada) == "10.0.0.5"

    monkeypatch.setattr(
        limitador, "PROXIES_CONFIABLES", (ip_network("10.0.0.0/8"),)
    )
    peer_no_confiable = _request(
        cabeceras=[("cf-connecting-ip", "198.51.100.7")], peer="203.0.113.50"
    )
    assert limitador.ip_cliente(peer_no_confiable) == "203.0.113.50"


def test_cf_connecting_ip_aisla_y_no_deja_falsificar_xff(monkeypatch):
    _activar_global(monkeypatch, maximo=2)
    monkeypatch.setattr(limitador, "MODO_IP", "cf-connecting-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    _confiar_proxy(monkeypatch)
    cliente = TestClient(app, client=("10.0.0.5", 1234))
    for indice in range(2):
        r = cliente.get(
            "/acerca",
            headers={
                "CF-Connecting-IP": "198.51.100.7",
                "X-Forwarded-For": f"192.0.2.{indice + 1}",
            },
        )
        assert r.status_code == 200
    r = cliente.get(
        "/acerca",
        headers={
            "CF-Connecting-IP": "198.51.100.7",
            "X-Forwarded-For": "192.0.2.99",
        },
    )
    assert r.status_code == 429
    r = cliente.get(
        "/acerca",
        headers={"CF-Connecting-IP": "198.51.100.8"},
    )
    assert r.status_code == 200


def test_limite_login_usa_ip_resuelta_y_devuelve_retry_after(monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_MAX", 0)
    monkeypatch.setattr(limitador, "MODO_IP", "cf-connecting-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    _confiar_proxy(monkeypatch)
    cliente = TestClient(app, client=("10.0.0.5", 1234))
    cliente.cookies.set("vie_idioma", "en")
    datos = {"conjunto": "test", "username": "admin1", "password": "incorrecta"}
    for indice in range(10):
        r = cliente.post(
            "/login",
            data=datos,
            headers={
                "Origin": "http://testserver",
                "CF-Connecting-IP": "198.51.100.7",
                "X-Forwarded-For": f"192.0.2.{indice + 1}",
            },
        )
        assert r.status_code == 200
    bloqueada = cliente.post(
        "/login",
        data=datos,
        headers={
            "Origin": "http://testserver",
            "CF-Connecting-IP": "198.51.100.7",
            "X-Forwarded-For": "192.0.2.200",
        },
    )
    assert bloqueada.status_code == 429
    assert int(bloqueada.headers["retry-after"]) >= 1
    assert bloqueada.json()["detail"] == "Too many attempts; wait a few minutes"
    otra_ip = cliente.post(
        "/login",
        data=datos,
        headers={"Origin": "http://testserver", "CF-Connecting-IP": "203.0.113.8"},
    )
    assert otra_ip.status_code == 200


def test_cap_de_claves_en_ambos_limitadores(monkeypatch):
    _activar_global(monkeypatch, maximo=100)
    monkeypatch.setattr(limitador, "MAX_CLAVES", 3)
    monkeypatch.setattr(limitador, "MODO_IP", "cf-connecting-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    _confiar_proxy(monkeypatch)
    monkeypatch.setattr(limitador, "HABILITADO", True)
    for indice in range(10):
        peticion = _request(
            cabeceras=[("cf-connecting-ip", f"198.51.100.{indice + 1}")]
        )
        limitador.consumir_global(peticion)
        limitador.registrar_intento(peticion, "login")
    assert len(limitador._cubos) <= 3
    assert len(limitador._intentos) <= 3


def test_limpieza_de_claves_vencidas(monkeypatch):
    monkeypatch.setattr(limitador, "_ahora", lambda: 5000.0)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_MAX", 10)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_VENTANA", 60)
    limitador._intentos["login:198.51.100.1"] = deque([100.0])
    limitador._intentos["login:198.51.100.2"] = deque([4999.0])
    limitador._cubos["198.51.100.1"] = [0.0, 0.0]
    limitador._cubos["198.51.100.2"] = [0.0, 4995.0]
    limitador.limpiar_expirados()
    assert "login:198.51.100.1" not in limitador._intentos
    assert "login:198.51.100.2" in limitador._intentos
    assert "198.51.100.1" not in limitador._cubos
    assert "198.51.100.2" in limitador._cubos


def test_limpieza_no_se_detiene_en_la_primera_viva(monkeypatch):
    monkeypatch.setattr(limitador, "_ahora", lambda: 5000.0)
    limitador._intentos["login:viva"] = deque([4999.0])
    limitador._intentos["login:vencida"] = deque([100.0])
    limitador.limpiar_expirados()
    assert "login:viva" in limitador._intentos
    assert "login:vencida" not in limitador._intentos


def test_limpieza_automatica_periodica(monkeypatch):
    monkeypatch.setattr(limitador, "_ahora", lambda: 5000.0)
    monkeypatch.setattr(limitador, "HABILITADO", True)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_MAX", 10)
    monkeypatch.setattr(limitador, "LIMITE_GLOBAL_VENTANA", 60)
    limitador._intentos["login:198.51.100.1"] = deque([100.0])
    limitador._cubos["198.51.100.1"] = [0.0, 0.0]
    limitador._operaciones = limitador._INTERVALO_PODA - 1
    limitador.consumir_global(_request(cabeceras=[("cf-connecting-ip", "198.51.100.9")]))
    assert "login:198.51.100.1" not in limitador._intentos
    assert "198.51.100.1" not in limitador._cubos


def test_token_bucket_tolera_reloj_retrocedido(monkeypatch):
    reloj = [1000.0]
    monkeypatch.setattr(limitador, "_ahora", lambda: reloj[0])
    _activar_global(monkeypatch, maximo=2, ventana=60)
    monkeypatch.setattr(limitador, "MODO_IP", "")
    peticion = _request()
    assert limitador.consumir_global(peticion) is None
    reloj[0] = 900.0
    assert limitador.consumir_global(peticion) is None


def test_token_bucket_es_thread_safe_y_exacto(monkeypatch):
    _activar_global(monkeypatch, maximo=25)
    monkeypatch.setattr(limitador, "MODO_IP", "cf-connecting-ip")
    monkeypatch.setattr(limitador, "PROXIES_CONFIABLES", ())
    _confiar_proxy(monkeypatch)
    monkeypatch.setattr(limitador, "_ahora", lambda: 1000.0)
    peticion = _request(cabeceras=[("cf-connecting-ip", "198.51.100.50")])
    with ThreadPoolExecutor(max_workers=20) as pool:
        resultados = list(
            pool.map(lambda _: limitador.consumir_global(peticion), range(200))
        )
    permitidas = [r for r in resultados if r is None]
    rechazadas = [r for r in resultados if r is not None]
    assert len(permitidas) == 25
    assert len(rechazadas) == 175
    assert all(isinstance(r, int) and r >= 1 for r in rechazadas)


def test_largo_declarado_ignora_content_length_con_transfer_encoding():
    alcance = _scope(
        cabeceras=[("Transfer-Encoding", "chunked"), ("Content-Length", "1")]
    )
    assert limitador._largo_declarado(alcance) is None


def test_413_por_content_length_no_lee_el_cuerpo(monkeypatch):
    monkeypatch.setattr(limitador, "MAX_SOLICITUD_BYTES", 1024)
    salida = []

    async def send(mensaje):
        salida.append(mensaje)

    async def receive_prohibido():
        raise AssertionError("el middleware no debe leer un cuerpo ya excedido")

    middleware = limitador.LimiteSolicitudMiddleware(lambda scope, receive, send: None)
    asyncio.run(
        middleware(
            _scope(content_length=2048),
            receive_prohibido,
            send,
        )
    )
    assert salida[0]["type"] == "http.response.start"
    assert salida[0]["status"] == 413


def test_413_reemplaza_la_respuesta_de_una_app_que_atrapa_el_corte(monkeypatch):
    monkeypatch.setattr(limitador, "MAX_SOLICITUD_BYTES", 10)
    salida = []

    async def receive():
        return {"type": "http.request", "body": b"x" * 20, "more_body": False}

    async def send(mensaje):
        salida.append(mensaje)

    async def app_atrapa(scope, recibir, enviar):
        try:
            await recibir()
        except Exception:
            pass
        await enviar({"type": "http.response.start", "status": 400, "headers": []})
        await enviar({"type": "http.response.body", "body": b"error"})

    asyncio.run(
        limitador.LimiteSolicitudMiddleware(app_atrapa)(_scope(), receive, send)
    )
    inicios = [m for m in salida if m.get("type") == "http.response.start"]
    assert len(inicios) == 1
    assert inicios[0]["status"] == 413


def test_413_corta_cuerpo_troceado_con_content_length_cero(monkeypatch):
    monkeypatch.setattr(limitador, "MAX_SOLICITUD_BYTES", 1000)
    salida = []
    leidos = []
    mensajes = iter(
        [
            {"type": "http.request", "body": b"x" * 600, "more_body": True},
            {"type": "http.request", "body": b"y" * 600, "more_body": False},
        ]
    )

    async def receive():
        return next(mensajes)

    async def send(mensaje):
        salida.append(mensaje)

    async def app_que_lee(scope, recibir, enviar):
        while True:
            mensaje = await recibir()
            leidos.append(len(mensaje.get("body", b"")))
            if not mensaje.get("more_body"):
                break
        await enviar({"type": "http.response.start", "status": 200, "headers": []})
        await enviar({"type": "http.response.body", "body": b"ok"})

    asyncio.run(
        limitador.LimiteSolicitudMiddleware(app_que_lee)(
            _scope(content_length=0), receive, send
        )
    )
    assert leidos == [600]
    assert salida[0]["status"] == 413


def test_413_corta_el_cuerpo_troceado_sin_content_length(monkeypatch):
    monkeypatch.setattr(limitador, "MAX_SOLICITUD_BYTES", 1000)
    salida = []
    leidos = []
    mensajes = iter(
        [
            {"type": "http.request", "body": b"x" * 600, "more_body": True},
            {"type": "http.request", "body": b"y" * 600, "more_body": False},
        ]
    )

    async def receive():
        return next(mensajes)

    async def send(mensaje):
        salida.append(mensaje)

    async def app_que_lee(scope, recibir, enviar):
        while True:
            mensaje = await recibir()
            leidos.append(len(mensaje.get("body", b"")))
            if not mensaje.get("more_body"):
                break
        await enviar({"type": "http.response.start", "status": 200, "headers": []})
        await enviar({"type": "http.response.body", "body": b"ok"})

    asyncio.run(
        limitador.LimiteSolicitudMiddleware(app_que_lee)(_scope(), receive, send)
    )
    assert leidos == [600]
    assert salida[0]["type"] == "http.response.start"
    assert salida[0]["status"] == 413


def test_413_en_la_app_con_cuerpo_troceado(monkeypatch):
    monkeypatch.setattr(limitador, "MAX_SOLICITUD_BYTES", 1000)

    async def cuerpo():
        for _ in range(4):
            yield b"x" * 600

    async def correr():
        transporte = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transporte, base_url="http://testserver"
        ) as cliente:
            return await cliente.post(
                "/login",
                content=cuerpo(),
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )

    respuesta = asyncio.run(correr())
    assert respuesta.status_code == 413
    assert "supera el tamaño" in respuesta.text


def test_413_en_la_app_por_tamano_de_solicitud(client, monkeypatch):
    monkeypatch.setattr(limitador, "MAX_SOLICITUD_BYTES", 1024)
    respuesta = client.post(
        "/login",
        content=b"x" * 2048,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert respuesta.status_code == 413
    assert "supera el tamaño" in respuesta.text
    assert respuesta.headers["x-request-id"]
    assert "default-src 'self'" in respuesta.headers["content-security-policy"]

    normal = client.post(
        "/login",
        data={"conjunto": "test", "username": "admin1", "password": "incorrecta"},
        headers={"Origin": "http://testserver"},
    )
    assert normal.status_code == 200


def test_limite_por_defecto_cubre_adjuntos_y_datos_legitimos(monkeypatch):
    assert limitador.MAX_SOLICITUD_BYTES > api_mod.FEEDBACK_TOTAL
    assert limitador.MAX_SOLICITUD_BYTES >= 3_000_000
    assert limitador.MAX_SOLICITUD_BYTES >= 2_000_000

    salida = []
    llamado = []

    async def app_exitosa(scope, receive, send):
        llamado.append(True)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(mensaje):
        salida.append(mensaje)

    total_soporte = api_mod.FEEDBACK_TOTAL + 1024 * 1024
    asyncio.run(
        limitador.LimiteSolicitudMiddleware(app_exitosa)(
            _scope(content_length=total_soporte),
            receive,
            send,
        )
    )
    assert llamado == [True]
    assert salida[0]["status"] == 200


def test_health_y_estaticos_no_consumen_el_limite_global(client, monkeypatch):
    _activar_global(monkeypatch, maximo=1)
    for _ in range(3):
        assert client.get("/health").status_code == 200
        assert client.get("/i18n/es.js").status_code == 200
        assert client.get("/static/js/piscina.js").status_code == 200
    assert client.get("/acerca").status_code == 200
    assert client.get("/acerca").status_code == 429


def test_rutas_sin_limite_normalizadas():
    assert limitador.ruta_sin_limite("/health")
    assert limitador.ruta_sin_limite("/health/")
    assert limitador.ruta_sin_limite("/i18n")
    assert limitador.ruta_sin_limite("/i18n/es.js")
    assert limitador.ruta_sin_limite("/static/app.js")
    assert limitador.ruta_sin_limite("/%73tatic/app.js")
    assert limitador.ruta_sin_limite("/static/../login") is False
    assert limitador.ruta_sin_limite("/static%2f..%2flogin") is False
    assert limitador.ruta_sin_limite("/i18n/../login") is False
    assert limitador.ruta_sin_limite("/login") is False


def test_app_existente_funciona_con_limitadores_activos(client, monkeypatch):
    monkeypatch.setattr(limitador, "HABILITADO", True)
    login(client, "admin1")
    assert client.get("/admin/cuentas").status_code == 200
