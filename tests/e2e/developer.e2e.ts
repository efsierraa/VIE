import { test } from "@e2e-dev/web";
import { credentials, expect } from "e2e";

test("el modo developer explica el bloqueo de Descargas y Documentos", async ({
  app,
  screen,
  browser,
}) => {
  await browser.addInitScript(() => {
    window.showDirectoryPicker = () =>
      Promise.reject(
        Object.assign(new Error("The user aborted a request."), {
          name: "AbortError",
        }),
      );
  });

  await app.open("/login");
  const admin = credentials.user("admin");
  await screen.getByLabel("Código del conjunto").fill("e2e");
  await screen.getByLabel("Usuario").fill(admin.username);
  await screen.getByLabel(/^Clave/).fill(admin.password);
  await screen.getByRole("button", "Entrar").tap();

  await app.open("/developer");
  await expect(
    screen.getByRole("heading", "Modo developer", { level: 1 }),
  ).toBeVisible();
  await expect(
    screen.getByText(/crea una subcarpeta como Descargas\/VIE/),
  ).toBeVisible();

  await screen.getByRole("button", "Elegir carpeta local").tap();
  await expect(screen.getByRole("alert")).toContainText(
    "crea una subcarpeta dentro de Descargas, Documentos o Escritorio",
  );
});
