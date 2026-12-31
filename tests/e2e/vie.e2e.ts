import { test, type WebFixtures } from "@e2e-dev/web";
import { credentials, expect, type Locator, type TestFixtures } from "e2e";

type ContextoWeb = Pick<
  TestFixtures & WebFixtures,
  "app" | "screen" | "browser"
>;

type Pantalla = ContextoWeb["screen"];

const ANUNCIO_DOMICILIARIO =
  "Domiciliario o mensajero: el celular y el correo son opcionales.";
const ANUNCIO_REQUERIDO = "Se necesita al menos un contacto: celular o correo.";

async function expectContacto(
  formulario: Locator,
  opcional: boolean,
  tipo: "alta" | "correccion",
) {
  const marcas = formulario.getByText("Opcional", {
    exact: true,
    visible: true,
  });
  await expect(marcas).toHaveCount(opcional ? 2 : 0);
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

async function expectAnuncioRol(screen: Pantalla, texto: string) {
  await expect(
    screen.getByRole("status").filter({ hasText: texto }),
  ).toHaveText(texto);
}

async function expectSinAnuncioRol(screen: Pantalla, texto: string) {
  await expect(
    screen.getByRole("status").filter({ hasText: texto }),
  ).toHaveCount(0);
}

async function iniciarSesion(
  { app, screen, browser }: ContextoWeb,
  rol: "admin" | "guarda" | "residente",
) {
  await browser.clearCookies();
  await app.open("/login");
  await expect(
    screen.getByRole("heading", "Ingresar", { level: 1 }),
  ).toBeVisible();
  const cuenta = credentials.user(rol);
  await screen.getByLabel("Código del conjunto").fill("e2e");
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
  await expectAnuncioRol(screen, ANUNCIO_DOMICILIARIO);
  await expect(screen.getByLabel(/^Vigencia/)).toHaveValue("2");

  await screen.getByRole("button", "Generar código").tap();

  await expect(
    screen.getByRole("heading", "Pase listo para enviar", { level: 3 }),
  ).toBeVisible();
  await expect(screen.getByLabel("Rol del visitante")).toHaveValue("visitante");
  await expectContacto(alta, false, "alta");
  await expectSinAnuncioRol(screen, ANUNCIO_DOMICILIARIO);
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
  await expectAnuncioRol(screen, ANUNCIO_DOMICILIARIO);

  await rol.selectOption({ value: "visitante" });
  await expectContacto(alta, false, "alta");
  await expect(
    alta.getByText(
      /^Para domiciliarios el celular y el correo son opcionales/,
      {
        visible: true,
      },
    ),
  ).toHaveCount(0);
  await expectSinAnuncioRol(screen, ANUNCIO_DOMICILIARIO);
  await expectAnuncioRol(screen, ANUNCIO_REQUERIDO);
});
