"""El celular del destinatario es obligatorio, pero el bloque oculto del tercero
no puede bloquear el envío de un paquete de residente: sus inputs nacen
`disabled` y salen de la validación nativa hasta que se marca la casilla."""
import re

from conftest import login


def test_celular_tercero_obligatorio_sin_bloquear_residente(client):
    login(client, "guarda1")
    page = client.get("/guarda/paquetes")
    bloque = page.text.split('id="pkg-bloque-tercero"')[1].split('<label>Descripci')[0]
    entradas = re.findall(r"<input[^>]*>", bloque)
    assert len(entradas) == 6
    assert all("disabled" in entrada for entrada in entradas)

    celular = next(e for e in entradas if 'id="pkg-tercero-celular"' in e)
    assert "required" in celular
    assert 'autocomplete="tel"' in celular
    assert "Obligatorio para enviar el código" in bloque
    assert "móvil con WhatsApp" in bloque

    correo = next(e for e in entradas if 'id="pkg-tercero-email"' in e)
    assert 'type="email"' in correo
    assert 'inputmode="email"' in correo
    assert 'autocomplete="off"' in correo
    assert 'maxlength="120"' in correo
    assert "required" not in correo
    assert "disabled" in correo
    assert 'id="pkg-tercero-email-ayuda"' in bloque
    assert "Correo del destinatario (opcional)" in bloque
    assert "canal de correo está activo" in bloque

    residente = page.text.split('id="pkg-bloque-residente"')[1].split('id="pkg-bloque-tercero"')[0]
    assert 'type="email"' not in residente  # el guarda no indica correo del residente
    assert 'id="pkg-residente-correo-ayuda"' in residente
    assert 'id="pkg-residente-correo-estado"' in residente
    assert "cuenta del residente" in residente

    # el navegador exige el campo; el JS avisa antes del POST y el backend
    # valida el formato (no se duplica aquí).
    js = open("app/static/js/guarda_paquetes.js", encoding="utf-8").read()
    catalogo = open("app/i18n/es.json", encoding="utf-8").read()
    assert "input.disabled = !tercero" in js
    assert 'window.t("js.paquetes.celular_obligatorio")' in js
    assert 'window.t("js.paquetes.campos_obligatorios_etiqueta"' in js
    assert 'window.t("js.paquetes.digita_nombres_destinatario")' in js
    assert "const email = validarEmailOpcional(pkgTerceroEmail);" in js
    assert "email," in js
    app_js = open("app/static/app.js", encoding="utf-8").read()
    assert '"paquetes.aviso_canal_correo"' in app_js
    assert '"paquetes.aviso_sin_correo"' in app_js
    assert "lineasAvisos(" in app_js
    assert "configurarReenvioPaseCorreo(" in app_js
    assert "configurarReenvioPaseCorreo(" in js
    assert "El celular del destinatario es obligatorio" in catalogo
    assert "{campos} son obligatorios: vienen en la etiqueta del paquete" in catalogo
    assert "Digita nombres y apellidos" in catalogo
    assert "Sin correo indicado: no se enviará aviso por correo." in catalogo


def test_edicion_de_paquete_tambien_exige_celular(client):
    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    campo = re.search(r'<input[^>]*id="edit-p-cel"[^>]*>', page)
    assert campo and "required" in campo.group(0)
    assert 'autocomplete="tel"' in campo.group(0)
    assert "Obligatorio para enviar el código" in page
    campo_email = re.search(r'<input[^>]*id="edit-p-email"[^>]*>', page)
    assert campo_email and 'type="email"' in campo_email.group(0)
    assert "required" not in campo_email.group(0)
    assert 'autocomplete="off"' in campo_email.group(0)
    assert 'maxlength="120"' in campo_email.group(0)
    assert 'id="edit-p-email-ayuda"' in page

    login(client, "admin1")
    page = client.get("/admin/historial").text
    campo = re.search(r'<input[^>]*id="edit-p-cel"[^>]*>', page)
    assert campo and "required" in campo.group(0)
    assert 'autocomplete="tel"' in campo.group(0)
    assert "Obligatorio para enviar el código" in page
    campo_email = re.search(r'<input[^>]*id="edit-p-email"[^>]*>', page)
    assert campo_email and 'type="email"' in campo_email.group(0)
    assert "required" not in campo_email.group(0)
    assert 'autocomplete="off"' in campo_email.group(0)
    assert 'maxlength="120"' in campo_email.group(0)
    assert 'id="edit-p-email-ayuda"' in page

    assert 'window.t("js.paquetes.celular_obligatorio")' in open(
        "app/static/js/guarda_paquetes.js", encoding="utf-8"
    ).read()
    assert 'window.t("js.historial.celular_obligatorio")' in open(
        "app/static/js/admin_historial.js", encoding="utf-8"
    ).read()


def test_acciones_del_escaner_separadas_y_jerarquizadas(client):
    """La fila de la cámara se separa del formulario y Escanear es secundaria.
    El submit sigue en el formulario: es la acción manual y el fallback de Enter."""
    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    assert '<div class="row acciones-bajo-formulario">' in page
    assert '<button id="btn-cam-guia" type="button" class="secundario"' in page
    inicio = page.index('id="guia-form"')
    formulario = page[inicio:page.index("</form>", inicio)]
    assert '<button type="submit">Continuar</button>' in formulario

    css = open("app/static/style.css", encoding="utf-8").read()
    assert ".row.acciones-bajo-formulario { margin-top: 0.6rem; }" in css
    assert "button.secundario" in css
    js = open("app/static/js/guarda_paquetes.js", encoding="utf-8").read()
    assert "mostrarSubmitGuia(false)" in js  # al mostrar las acciones de la guía
    assert "mostrarSubmitGuia(true)" in js  # al limpiar el panel o editar la guía


def test_resumen_de_guia_en_registrar_paquete(client):
    """El resumen refleja #pkg-guia sin ser un input y no anuncia la carga inicial."""
    login(client, "guarda1")
    page = client.get("/guarda/paquetes").text
    inicio = page.index('id="pkg-guia-resumen"')
    resumen = page[inicio:page.index("</p>", inicio)]
    assert "Sin guía capturada" in resumen
    assert "Capturar guía" in resumen
    assert 'href="#guia-form"' in resumen
    assert "data-guia-cambiar" in resumen
    assert "<input" not in resumen
    assert "aria-live" not in resumen  # la carga inicial no se anuncia
    assert page.count('id="pkg-guia-resumen"') == 1

    vivo = page[page.index('id="pkg-guia-resumen-live"'):]
    vivo = vivo[:vivo.index(">") + 1]
    assert 'role="status"' in vivo
    assert 'aria-live="polite"' in vivo
    assert page.split('id="pkg-guia-resumen-live"')[1].split(">", 1)[1].split("</span>")[0] == ""  # vacía al cargar

    assert 'data-texto-sin-guia="Sin guía capturada' in page
    assert 'data-texto-sin-guia-live="Sin guía capturada."' in page
    assert 'data-texto-con-guia-live="Guía capturada: {guia}."' in page
    assert 'data-enlace-cambiar="Cambiar"' in page

    js = open("app/static/js/guarda_paquetes.js", encoding="utf-8").read()
    assert "function refrescarResumenGuia" in js
    assert "refrescarResumenGuia({ anunciar: false });" in js
    assert "Sin guía capturada" not in js  # el copy se edita solo en la plantilla
    assert "Guía capturada:" not in js
    assert "refrescarResumenGuia({ anunciar: false })" in js  # el tecleo no satura la región viva
    assert '"#guia-form"' not in js  # el destino sale de formGuia.id


def test_registro_paquete_residente_sin_bloqueo_html(client):
    """Flujo completo de la captura del bug: residente seleccionado + foto +
    descripcion, sin marcar tercero. El formulario se envía sin que los
    required ocultos lo bloqueen (el API responde ok)."""
    FOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    login(client, "guarda1")
    r = client.get("/api/residentes?q=Mariana")
    if r.status_code == 200 and r.json()["residentes"]:
        rid = r.json()["residentes"][0]["id"]
    else:
        from app.database import SessionLocal
        from app.models import User
        db = SessionLocal()
        rid = db.query(User).filter(User.username == "residente1").first().id
        db.close()

    r = client.post(
        "/api/packages",
        json={"resident_id": rid, "description": "Amazon", "photo_b64": FOTO},
    )
    assert r.status_code == 200
    assert r.json()["ok"]

    # limpiar: cancelar el paquete para no contaminar la BD compartida de la sesión
    uuid = r.json()["package"]["uuid"]
    client.post(f"/api/packages/{uuid}/cancelar")
