import { test } from "@e2e-dev/web";
import { credentials, expect } from "e2e";

test("un administrador inicia sesión y llega al inicio de administración", async ({
  app,
  screen,
  browser,
}) => {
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
