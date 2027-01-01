import type { E2EConfig } from "e2e";
import { web } from "@e2e-dev/web";

// Credencial sintética solo para el fixture aislado; nunca es un secreto real.
const e2ePassword = process.env.VIE_E2E_ADMIN_PASSWORD ?? "clave-e2e-123";
const e2eGuardaPassword = process.env.VIE_E2E_GUARDA_PASSWORD ?? e2ePassword;
const e2eResidentePassword =
  process.env.VIE_E2E_RESIDENTE_PASSWORD ?? e2ePassword;
const e2eSuperadminPassword =
  process.env.VIE_E2E_SUPERADMIN_PASSWORD ?? e2ePassword;
const e2eOrgAdminPassword =
  process.env.VIE_E2E_ORG_ADMIN_PASSWORD ?? e2ePassword;

export default {
  projectId: "vie",
  targets: [
    {
      name: "web",
      // Viewport de escritorio para que las tablas (p. ej. Mis visitas) rendericen
      // como tabla y no como cartas apiladas en móvil.
      engine: web({
        browser: "chromium",
        viewport: { width: 1440, height: 900 },
      }),
      app: {
        url: "http://127.0.0.1:0",
        command: {
          executable: process.env.PYTHON ?? "python",
          args: ["tests/e2e/fixture_server.py", "--port", "{port}"],
          env: {
            VIE_E2E_ADMIN_PASSWORD: e2ePassword,
            VIE_E2E_GUARDA_PASSWORD: e2eGuardaPassword,
            VIE_E2E_RESIDENTE_PASSWORD: e2eResidentePassword,
            VIE_E2E_SUPERADMIN_PASSWORD: e2eSuperadminPassword,
            VIE_E2E_ORG_ADMIN_PASSWORD: e2eOrgAdminPassword,
          },
          startupTimeout: 30_000,
          log: ".e2e/logs/app.log",
        },
      },
    },
  ],
  credentials: {
    admin: {
      username: "e2e_admin",
      password: e2ePassword,
    },
    guarda: {
      username: "e2e_guarda",
      password: e2eGuardaPassword,
    },
    residente: {
      username: "e2e_residente",
      password: e2eResidentePassword,
    },
    superadmin: {
      username: "e2e_superadmin",
      password: e2eSuperadminPassword,
    },
    org_admin: {
      username: "e2e_org_admin",
      password: e2eOrgAdminPassword,
    },
  },
  workers: 1,
} satisfies E2EConfig;
