import { test, type WebFixtures } from "@e2e-dev/web";
import { credentials, expect, type TestFixtures } from "e2e";

type ContextoWeb = Pick<
  TestFixtures & WebFixtures,
  "app" | "screen" | "browser"
>;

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
  await screen.getByLabel("Nombres").fill("Mateo");
  await screen.getByLabel("Apellidos").fill("Domicilios");
  await screen.getByLabel("Asunto").fill("Pedido supermercado");
  await screen
    .getByLabel("Rol del visitante")
    .selectOption({ value: "domiciliario" });

  await expect(
    screen.getByText(
      /Para domiciliarios el celular y el correo son opcionales/,
      { visible: true },
    ),
  ).toBeVisible();
  await expect(
    screen.getByText("Opcional", { exact: true, visible: true }),
  ).toHaveCount(2);
  await expect(
    screen.getByText(/Puedes dejarlo vacío/, { visible: true }),
  ).toHaveCount(2);
  await expect(
    screen.getByText(
      "Domiciliario o mensajero: el celular y el correo son opcionales.",
    ),
  ).toBeAttached();
  await expect(screen.getByLabel(/^Vigencia/)).toHaveValue("2");

  await screen.getByRole("button", "Generar código").tap();

  await expect(
    screen.getByRole("heading", "Pase listo para enviar", { level: 3 }),
  ).toBeVisible();
  await expect(screen.getByLabel("Rol del visitante")).toHaveValue("visitante");
  await expect(
    screen.getByText("Opcional", { exact: true, visible: true }),
  ).toHaveCount(0);
  await expect(
    screen.getByText(
      "Domiciliario o mensajero: el celular y el correo son opcionales.",
    ),
  ).toHaveCount(0);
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
  await expect(
    screen.getByText(
      /Para domiciliarios el celular y el correo son opcionales/,
      { visible: true },
    ),
  ).toBeVisible();
  await expect(
    screen.getByText("Opcional", { exact: true, visible: true }),
  ).toHaveCount(2);
});

test("la ayuda de contacto alterna al cambiar el rol en Nueva visita", async ({
  app,
  screen,
  browser,
}) => {
  await iniciarSesion({ app, screen, browser }, "residente");

  const rol = screen.getByLabel("Rol del visitante");
  await rol.selectOption({ value: "domiciliario" });
  await expect(
    screen.getByText("Opcional", { exact: true, visible: true }),
  ).toHaveCount(2);
  await expect(
    screen.getByText(/Puedes dejarlo vacío/, { visible: true }),
  ).toHaveCount(2);
  await expect(
    screen.getByText(
      /Para domiciliarios el celular y el correo son opcionales/,
      {
        visible: true,
      },
    ),
  ).toHaveCount(1);
  await expect(
    screen.getByText(
      "Domiciliario o mensajero: el celular y el correo son opcionales.",
    ),
  ).toBeAttached();

  await rol.selectOption({ value: "visitante" });
  await expect(
    screen.getByText("Opcional", { exact: true, visible: true }),
  ).toHaveCount(0);
  await expect(
    screen.getByText(
      "Domiciliario o mensajero: el celular y el correo son opcionales.",
    ),
  ).toHaveCount(0);
  await expect(
    screen.getByText(/Indica al menos un contacto/, { visible: true }),
  ).toHaveCount(2);
  await expect(
    screen.getByText(
      /Para domiciliarios el celular y el correo son opcionales/,
      {
        visible: true,
      },
    ),
  ).toHaveCount(0);
  await expect(
    screen.getByText("Se necesita al menos un contacto: celular o correo."),
  ).toBeAttached();
});
