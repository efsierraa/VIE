import { test, type WebFixtures } from "@e2e-dev/web";
import { credentials, expect, type Locator, type TestFixtures } from "e2e";

type ContextoWeb = Pick<
  TestFixtures & WebFixtures,
  "app" | "screen" | "browser"
>;

// Textos visibles que reflejan las claves de app/i18n/es.json
// (residente.contacto_opcional, residente.celular_ayuda*,
// residente.correo_ayuda*, residente.domiciliario_contacto_correccion_ayuda
// y js.residente.rol_*_anuncio). Si cambia el copy en español, actualiza
// estas constantes y las aserciones.
const ANUNCIO_DOMICILIARIO =
  "Domiciliario o mensajero: el celular y el correo son opcionales.";
const ANUNCIO_REQUERIDO = "Se necesita al menos un contacto: celular o correo.";

async function expectContacto(
  formulario: Locator,
  opcional: boolean,
  tipo: "alta" | "correccion",
) {
  // Ids asumidos del template: en alta cada campo tiene su ayuda por rol
  // (residente-celular-ayuda-{rol} / residente-email-ayuda-{rol}); en
  // corrección ambos comparten visit-contacto-ayuda-{rol}.
  const marcas = formulario.getByText("Opcional", {
    exact: true,
    visible: true,
  });
  await expect(marcas).toHaveCount(opcional ? 2 : 0);
  const sufijo = opcional ? "domiciliario" : "otro";
  const ayudaCelular =
    tipo === "alta"
      ? `residente-celular-ayuda-${sufijo}`
      : `visit-contacto-ayuda-${sufijo}`;
  const ayudaEmail =
    tipo === "alta"
      ? `residente-email-ayuda-${sufijo}`
      : `visit-contacto-ayuda-${sufijo}`;
  await expect(formulario.getByLabel("Celular (WhatsApp)")).toHaveAttribute(
    "aria-describedby",
    new RegExp(`(?:^|\\s)${ayudaCelular}(?:\\s|$)`),
  );
  await expect(formulario.getByLabel("Correo del visitante")).toHaveAttribute(
    "aria-describedby",
    new RegExp(`(?:^|\\s)${ayudaEmail}(?:\\s|$)`),
  );
  if (tipo === "alta") {
    const ayudaOpcional = formulario.getByText(/Puedes dejarlo vacío/, {
      visible: true,
    });
    const ayudaRequerida = formulario.getByText(/Indica al menos un contacto/, {
      visible: true,
    });
    await expect(ayudaOpcional).toHaveCount(opcional ? 2 : 0);
    await expect(ayudaRequerida).toHaveCount(opcional ? 0 : 2);
    return;
  }
  const ayudaOpcional = formulario.getByText(
    "Para domiciliarios el celular y el correo son opcionales.",
    { visible: true },
  );
  const ayudaRequerida = formulario.getByText(
    "Indica al menos un celular móvil con WhatsApp o un correo.",
    { visible: true },
  );
  await expect(ayudaOpcional).toHaveCount(opcional ? 1 : 0);
  await expect(ayudaRequerida).toHaveCount(opcional ? 0 : 1);
}

async function expectEstadoRol(browser: ContextoWeb["browser"], texto: string) {
  await expect(browser.locator("#residente-rol-estado")).toHaveText(texto);
}

async function expectSinEstadoRol(
  browser: ContextoWeb["browser"],
  texto: string,
) {
  await expect(browser.locator("#residente-rol-estado")).not.toContainText(
    texto,
  );
}

async function iniciarSesion(
  { app, screen, browser }: ContextoWeb,
  rol: "admin" | "guarda" | "residente" | "superadmin" | "org_admin",
  codigoConjunto = "e2e",
) {
  await browser.clearCookies();
  await app.open("/login");
  await expect(
    screen.getByRole("heading", "Ingresar", { level: 1 }),
  ).toBeVisible();
  const cuenta = credentials.user(rol);
  await screen.getByLabel("Código del conjunto").fill(codigoConjunto);
  await screen.getByLabel("Usuario").fill(cuenta.username);
  await screen.getByLabel(/^Clave/).fill(cuenta.password);
  await screen.getByRole("button", "Entrar").tap();
}

test("un administrador inicia sesión y llega al inicio de administración", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "admin");

  await expect(browser).toHaveURL("/admin");
  await expect(
    screen.getByRole("heading", "Administración", { level: 1 }),
  ).toBeVisible();
});

test("admin pagina el historial, vuelve a la sección y usa el salto de página", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "admin");
  await browser.goto("/admin/historial?tipo=ingresos");

  // 106 ingresos en páginas de 50: Página 1 de 3, total visible y salto directo.
  const navIngresos = screen.getByRole("navigation", "Paginación de ingresos");
  await expect(navIngresos.getByText("Página 1 de 3")).toBeVisible();
  await expect(navIngresos.getByText("106 resultados")).toBeVisible();
  await navIngresos.getByRole("link", /Siguiente/).tap();
  await expect(browser).toHaveURL(/pagina_v=2/);
  await expect(browser).toHaveURL(/#historial-ingresos-titulo$/);
  await expect(
    screen.getByRole("heading", "Ingresos", { level: 2 }),
  ).toBeInViewport();

  // Control de ediciones: Siguiente vuelve a su sección, no al inicio de la página.
  const navEdiciones = screen.getByRole(
    "navigation",
    "Paginación del control de ediciones",
  );
  await expect(navEdiciones.getByText("Página 1 de 3")).toBeVisible();
  await expect(navEdiciones.getByText("60 resultados")).toBeVisible();
  await navEdiciones.getByRole("link", /Siguiente/).tap();
  await expect(browser).toHaveURL(/pagina_ed=2/);
  await expect(browser).toHaveURL(/#historial-ediciones-titulo$/);
  await expect(
    screen.getByRole("heading", "Control de ediciones", { level: 2 }),
  ).toBeInViewport();

  // El salto directo conserva el ancla de la sección.
  await browser.goto("/admin/historial?tipo=ingresos");
  const navSalto = screen.getByRole("navigation", "Paginación de ingresos");
  await navSalto.getByLabel("Ir a página").fill("2");
  await navSalto.getByRole("button", "Ir").tap();
  await expect(browser).toHaveURL(/pagina_v=2/);
  await expect(browser).toHaveURL(/#historial-ingresos-titulo$/);
  await expect(
    screen.getByRole("heading", "Ingresos", { level: 2 }),
  ).toBeInViewport();
});

test("admin usa el indice de secciones del historial", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "admin");
  await browser.goto("/admin/historial?tipo=ambos");
  const indice = screen.getByRole("navigation", "Secciones de esta página");
  await expect(indice).toBeVisible();
  await expect(indice.getByRole("link", "Control de ediciones")).toBeVisible();
  await indice.getByRole("link", "Control de ediciones").tap();
  await expect(browser).toHaveURL(/#historial-ediciones-titulo$/);
  await expect(
    screen.getByRole("heading", "Control de ediciones", { level: 2 }),
  ).toBeInViewport();
});

test("admin alterna secciones del historial y conserva la seleccion", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "admin");
  await browser.goto("/admin/historial");

  const secciones = screen.getByRole("group", "Secciones");
  await expect(secciones).toBeVisible();
  await expect(
    screen.getByText(
      "Activa una o varias secciones. Al menos una debe quedar activa.",
    ),
  ).toBeVisible();

  // Ingresos y Paquetes activos por defecto; Piscina inactiva.
  await expect(secciones.getByRole("link", "Ingresos")).toHaveAttribute(
    "aria-current",
    "true",
  );
  await expect(secciones.getByRole("link", "Paquetes")).toHaveAttribute(
    "aria-current",
    "true",
  );
  await expect(secciones.getByRole("link", "Piscina")).not.toHaveAttribute(
    "aria-current",
    "true",
  );

  // Activar Piscina conserva la selección y muestra su sección.
  await secciones.getByRole("link", "Piscina").tap();
  await expect(browser).toHaveURL(/tipo=ingresos%2Cpaquetes%2Cpiscina/);
  await expect(
    screen.getByRole("heading", "Piscina", { level: 2 }),
  ).toBeVisible();

  // La selección viaja en el formulario de filtros.
  await screen.getByLabel("Buscar").fill("sin-coincidencias-e2e");
  await screen.getByRole("button", "Filtrar").tap();
  await expect(browser).toHaveURL(/tipo=ingresos%2Cpaquetes%2Cpiscina/);
  await expect(browser).toHaveURL(/q=sin-coincidencias-e2e/);
  await expect(secciones.getByRole("link", "Ingresos")).toHaveAttribute(
    "aria-current",
    "true",
  );

  // Con una sola sección activa su pastilla es inerte y no se puede apagar.
  await secciones.getByRole("link", "Ingresos").tap();
  await expect(browser).toHaveURL(/tipo=paquetes%2Cpiscina/);
  await secciones.getByRole("link", "Paquetes").tap();
  await expect(browser).toHaveURL(/tipo=piscina/);
  await expect(secciones.getByRole("link", "Piscina")).toHaveCount(0);
  await expect(secciones.getByText("Piscina", { exact: false })).toBeVisible();
});

test("guarda usa el indice de secciones de paquetes sin tapar el escaner", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "guarda");
  await browser.goto("/guarda/paquetes");
  await expect(
    screen.getByRole("heading", "Escanear código", { level: 2 }),
  ).toBeInViewport();
  const indice = screen.getByRole("navigation", "Secciones de esta página");
  await expect(indice).toBeVisible();
  await indice.getByRole("link", "Pendientes por entregar").tap();
  await expect(browser).toHaveURL(/#pendientes$/);
  await expect(
    screen.getByRole("heading", "Pendientes por entregar", { level: 2 }),
  ).toBeInViewport();
  await indice.getByRole("link", "Entregados hoy").tap();
  await expect(browser).toHaveURL(/#entregados-hoy$/);
  await expect(
    screen.getByRole("heading", "Entregados hoy", { level: 2 }),
  ).toBeInViewport();
});

test("un guarda busca un residente por la etiqueta configurada de bloque", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "guarda");

  await browser.goto("/guarda/paquetes");
  await expect(browser).toHaveURL("/guarda/paquetes");
  const campo = screen.getByLabel("Residente");
  await expect(campo).toBeVisible();
  await expect(
    screen.getByText(
      "Por nombre, apellido, usuario, bloque, departamento o palabras del destino: bloque 4, bloque 4 1005, 4-1005 o 4.1005; escribe al menos 2 caracteres.",
    ),
  ).toBeVisible();

  await campo.fill("Bloque 4");
  const resultado = screen
    .getByRole("button")
    .filter({ hasText: "e2e_residente" });
  await expect(resultado).toBeVisible();
  await expect(resultado).toContainText("Bloque 4 · Departamento 1005");
  await resultado.tap();
  await expect(campo).toHaveValue(
    "Residente E2E · Bloque 4 · Departamento 1005",
  );
});

test("un residente ve vencida una visita con el pase expirado y sin acciones", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "residente");
  await expect(browser).toHaveURL("/residente");
  await browser.goto("/residente");
  const fila = screen
    .getByRole("row")
    .filter({ hasText: "Visita Vencida E2E" });
  await expect(fila).toBeVisible();
  await expect(fila.getByText(/^(vencida|expired|expirée)$/i)).toBeVisible();
  await expect(
    fila.getByRole("button", { name: /Ver código|View code|Voir le code/ }),
  ).toHaveCount(0);
  await expect(
    fila.getByRole("button", { name: /Cancelar|Cancel|Annuler/ }),
  ).toHaveCount(0);
  await expect(
    fila.getByRole("link", {
      name: /Descargar imagen|Download image|Download pass image|Baixar imagem|Télécharger l’image/i,
    }),
  ).toHaveCount(0);
});

test("un residente crea un pase de domiciliario sin contacto y descarga la imagen", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "residente");

  await expect(browser).toHaveURL("/residente");
  const alta = screen.getByRole("form", { name: "Nueva visita" });
  await screen.getByLabel("Nombres").fill("Mateo");
  await screen.getByLabel("Apellidos").fill("Domicilios");
  await screen.getByLabel("Asunto").fill("Pedido supermercado");
  await screen
    .getByLabel("Rol del visitante")
    .selectOption({ value: "domiciliario" });

  await expect(
    alta.getByText(
      /^Para domiciliarios el celular y el correo son opcionales: al guardar/,
      {
        visible: true,
      },
    ),
  ).toBeVisible();
  await expectContacto(alta, true, "alta");
  await expectEstadoRol(browser, ANUNCIO_DOMICILIARIO);
  await expect(screen.getByLabel(/^Vigencia/)).toHaveValue("2");

  await screen.getByRole("button", "Generar código").tap();

  await expect(
    screen.getByRole("heading", "Pase listo para enviar", { level: 3 }),
  ).toBeVisible();
  await expect(screen.getByLabel("Rol del visitante")).toHaveValue("visitante");
  await expectContacto(alta, false, "alta");
  await expectSinEstadoRol(browser, ANUNCIO_DOMICILIARIO);
  const enlaceDescargar = screen.getByRole("link", "Descargar imagen");
  await expect(enlaceDescargar).toBeVisible();
  await expect(enlaceDescargar).toHaveAttribute(
    "href",
    /\/api\/visits\/[0-9a-f-]{36}\/pass\/imagen$/i,
  );
  await enlaceDescargar.tap();
  await expect(browser).toHaveURL("/residente");
  await expect(screen.getByText(/Imagen descargada\./)).toBeVisible();

  await screen.getByRole("button", "Copiar código").tap();
  await expect(
    screen.getByText(/Código copiado\.|No se pudo copiar el código\./),
  ).toBeVisible();

  await screen.getByRole("button", "Compartir pase").tap();
  await expect(
    screen.getByText(/Descargamos la imagen del pase|Imagen descargada\./),
  ).toBeVisible();

  await browser.goto("/residente");
  await expect(
    screen.getByRole("link", { name: /Descargar imagen del pase de Mateo/ }),
  ).toBeVisible();

  await screen.getByRole("button", "Ver código").tap();
  await expect(
    screen.getByRole("heading", "Pase listo para enviar", { level: 3 }),
  ).toBeVisible();
  await screen.getByText("Corregir contacto").tap();
  const contacto = screen.getByRole("form", { name: "Corregir contacto" });
  await expectContacto(contacto, true, "correccion");
});

test("Corregir contacto sigue el rol guardado al reabrir pases distintos", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "residente");
  const alta = screen.getByRole("form", { name: "Nueva visita" });

  await alta.getByLabel("Nombres").fill("Domicilio");
  await alta.getByLabel("Apellidos").fill("Sincronizado");
  await alta.getByLabel("Asunto").fill("Pedido a domicilio");
  await alta.getByLabel("Rol del visitante").selectOption({
    value: "domiciliario",
  });
  await screen.getByRole("button", "Generar código").tap();
  await expect(
    screen.getByRole("heading", "Pase listo para enviar", { level: 3 }),
  ).toBeVisible();

  await alta.getByLabel("Nombres").fill("Visitante");
  await alta.getByLabel("Apellidos").fill("Sincronizado");
  await alta.getByLabel("Asunto").fill("Visita familiar");
  await alta.getByLabel("Correo del visitante").fill("visita@example.com");
  await screen.getByRole("button", "Generar código").tap();
  await expect(
    screen.getByRole("heading", "Pase listo para enviar", { level: 3 }),
  ).toBeVisible();

  await browser.goto("/residente");
  const filaDomicilio = screen
    .getByRole("row")
    .filter({ hasText: "Domicilio Sincronizado" });
  await filaDomicilio.getByRole("button", "Ver código").tap();
  await screen.getByText("Corregir contacto").tap();
  const contacto = screen.getByRole("form", { name: "Corregir contacto" });
  await expectContacto(contacto, true, "correccion");

  await browser.goto("/residente");
  const filaVisitante = screen
    .getByRole("row")
    .filter({ hasText: "Visitante Sincronizado" });
  await filaVisitante.getByRole("button", "Ver código").tap();
  await screen.getByText("Corregir contacto").tap();
  const contactoVisitante = screen.getByRole("form", {
    name: "Corregir contacto",
  });
  await expectContacto(contactoVisitante, false, "correccion");
});

test("la ayuda de contacto alterna al cambiar el rol en Nueva visita", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "residente");

  const alta = screen.getByRole("form", { name: "Nueva visita" });
  const rol = screen.getByLabel("Rol del visitante");
  await rol.selectOption({ value: "domiciliario" });
  await expectContacto(alta, true, "alta");
  await expect(
    alta.getByText(
      /^Para domiciliarios el celular y el correo son opcionales: al guardar/,
      {
        visible: true,
      },
    ),
  ).toHaveCount(1);
  await expectEstadoRol(browser, ANUNCIO_DOMICILIARIO);

  await rol.selectOption({ value: "visitante" });
  await expectContacto(alta, false, "alta");
  await expect(
    alta.getByText(
      /^Para domiciliarios el celular y el correo son opcionales: al guardar/,
      {
        visible: true,
      },
    ),
  ).toHaveCount(0);
  await expectSinEstadoRol(browser, ANUNCIO_DOMICILIARIO);
  await expectEstadoRol(browser, ANUNCIO_REQUERIDO);
});

test("superadmin pagina, busca una organización y crea un conjunto desde su detalle", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "superadmin", "plataforma");

  await expect(browser).toHaveURL("/plataforma");
  await expect(
    screen.getByRole("heading", "Organizaciones", { level: 2 }),
  ).toBeVisible();

  // Paginación SSR de 25 por página -> muestra "Página 1 de 2" y navega a página 2.
  const navOrgs = screen.getByRole(
    "navigation",
    "Paginación de organizaciones",
  );
  await expect(navOrgs.getByText(/Página 1 de 2/)).toBeVisible();
  const siguiente = navOrgs.getByRole("link", /Siguiente/);
  await expect(siguiente).toBeVisible();
  await siguiente.tap();
  await expect(browser).toHaveURL(/pagina=2/);

  // Búsqueda en servidor sin acentos encuentra Organización Escala 28.
  const formOrgs = screen.getByRole("form", "Filtros de plataforma");
  await formOrgs
    .getByLabel(/Buscar por organización/)
    .fill("organizacion escala 28");
  await formOrgs.getByRole("button", "Buscar").tap();
  const enlaceOrg = screen.getByRole("link", "Organización Escala 28");
  await expect(enlaceOrg).toBeVisible();

  // Entra al detalle SSR, crea un conjunto y verifica formularios plegables <details>.
  await enlaceOrg.tap();
  await expect(browser).toHaveURL(/\/plataforma\/organizaciones\/\d+/);
  await expect(
    screen.getByRole("heading", "Organización Escala 28", { level: 1 }),
  ).toBeVisible();
  await screen.getByLabel("Conjunto").fill("Torre Escala 28");
  await screen.getByLabel("Código").fill("escala28");
  await screen.getByRole("button", "Crear conjunto").tap();

  await expect(screen.getByRole("heading", /Torre Escala 28/)).toBeVisible();
  await expect(
    screen.getByText("Editar conjunto", { visible: true }),
  ).toBeVisible();
  await expect(
    screen.getByText("Crear administrador", { visible: true }),
  ).toBeVisible();

  // Modal «Enlaces de cobro» expone filtro de búsqueda y estado.
  await screen.getByRole("button", /enlaces de cobro/i).tap();
  const dialogo = screen.getByRole("dialog", "Enlaces de cobro");
  await expect(dialogo).toBeVisible();
  await expect(
    dialogo.getByPlaceholder("Buscar conjunto o código"),
  ).toBeVisible();
  await expect(dialogo.getByLabel("Estado")).toBeVisible();
  await expect(dialogo.getByText("Torre Escala 28")).toBeVisible();
  await dialogo.getByRole("button", "Cerrar").last().tap();
  await expect(dialogo).toBeHidden();
});

test("suscribirse usa campo numérico de cantidad para Plan Organización", async ({
  app,
  screen,
}) => {
  await app.open("/suscribirse");
  await screen.getByRole("radio", /VIE Organización/).tap();
  const campoCantidad = screen.getByRole("spinbutton", "Cantidad de conjuntos");
  await expect(campoCantidad).toBeVisible();
  await campoCantidad.fill("3");
  await expect(screen.getByLabel("Nombre del conjunto")).toHaveCount(3);
});

test("un org_admin entra con código de organización y cambia de conjunto desde la cabecera", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion(
    { app, screen, browser },
    "org_admin",
    "org-organizacion-e2e-1",
  );

  await expect(browser).toHaveURL("/admin");
  const botonCambiar = screen.getByRole("button", /Cambiar conjunto activo/i);
  await expect(botonCambiar).toBeVisible();
  await expect(botonCambiar).toContainText("Conjunto E2E");

  await botonCambiar.tap();
  const dialogo = screen.getByRole("dialog", "Cambiar de conjunto");
  await expect(dialogo).toBeVisible();
  const campoBuscar = dialogo.getByLabel("Buscar conjunto por nombre o código");
  await campoBuscar.fill("e2e-dos");

  const opcionDos = dialogo
    .getByRole("option")
    .filter({ hasText: "Conjunto E2E Dos" });
  await expect(opcionDos).toBeVisible();
  await opcionDos.tap();

  await expect(browser).toHaveURL("/admin");
  await expect(
    screen.getByRole("button", /Cambiar conjunto activo/i),
  ).toContainText("Conjunto E2E Dos");

  // Confirmar persistencia real de la cookie firmada `cid` tras recargar /admin.
  await browser.goto("/admin");
  await expect(
    screen.getByRole("button", /Cambiar conjunto activo/i),
  ).toContainText("Conjunto E2E Dos");
});

test("suscribirse Plan Organización sugiere codigo_organizacion y respeta edición manual", async ({
  app,
  screen,
}) => {
  await app.open("/suscribirse");
  const campoOrg = screen.getByLabel("Organización o administración");
  await campoOrg.fill("Seguridad Andina");
  await screen.getByRole("radio", /VIE Organización/).tap();

  const campoCodigoOrg = screen.getByLabel(
    /Código de acceso de tu organización/i,
  );
  await expect(campoCodigoOrg).toBeVisible();
  await expect(campoCodigoOrg).toHaveValue("org-seguridad-andina");

  await campoCodigoOrg.fill("org-andina-pro");
  await campoOrg.fill("Seguridad Andina S.A.S.");
  await expect(campoCodigoOrg).toHaveValue("org-andina-pro");

  await screen.getByRole("radio", /VIE Conjunto/).tap();
  await expect(campoCodigoOrg).toBeHidden();
});

test("org_admin ve su código copiable en /cuenta y opera otro conjunto desde /suscripcion", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion(
    { app, screen, browser },
    "org_admin",
    "org-organizacion-e2e-1",
  );

  await browser.goto("/cuenta");
  await expect(screen.getByText("org-organizacion-e2e-1")).toBeVisible();
  await expect(
    screen.getByRole("button", /Copiar código de acceso de la organización/i),
  ).toBeVisible();
  await expect(screen.getByText(/Sin conjunto asignado/i)).toBeHidden();

  await browser.goto("/suscripcion");
  await expect(screen.getByText("org-organizacion-e2e-1")).toBeVisible();
  const botonOperar = screen.getByRole(
    "button",
    /Cambiar al conjunto Conjunto E2E Dos/i,
  );
  await expect(botonOperar).toBeVisible();
  await botonOperar.tap();

  await expect(browser).toHaveURL("/suscripcion");
  await expect(
    screen.getByRole("button", /Cambiar conjunto activo/i),
  ).toContainText("Conjunto E2E Dos");
});
