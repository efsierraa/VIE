import { test } from "@e2e-dev/web";
import { credentials, expect } from "e2e";

test("un administrador inicia sesión y llega al inicio de administración", async ({
  app,
  screen,
  browser,
}) => {
  await browser.clearCookies();
  await app.open("/login");
  await expect(
    screen.getByRole("heading", "Ingresar", { level: 1 }),
  ).toBeVisible();

  const admin = credentials.user("admin");
  await screen.getByLabel("Código del conjunto").fill("e2e");
  await screen.getByLabel("Usuario").fill(admin.username);
  await screen.getByLabel(/^Clave/).fill(admin.password);
  await screen.getByRole("button", "Entrar").tap();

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
  await browser.clearCookies();
  await app.open("/login");
  const guarda = credentials.user("guarda");
  await screen.getByLabel("Código del conjunto").fill("e2e");
  await screen.getByLabel("Usuario").fill(guarda.username);
  await screen.getByLabel(/^Clave/).fill(guarda.password);
  await screen.getByRole("button", "Entrar").tap();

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
