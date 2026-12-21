// ReceptionMonitor test endpoint (plan section 7). The download files are static
// assets and never reach this code. The Worker answers only GET /ping and
// POST /up; every other request gets an empty 404. Nothing is logged.
import { handlePing } from "./ping";
import { empty } from "./responses";
import { handleUpload } from "./upload";

export async function route(request: Request): Promise<Response> {
  const { pathname } = new URL(request.url);
  switch (pathname) {
    case "/ping":
      return handlePing(request);
    case "/up":
      return handleUpload(request);
    default:
      return empty(404);
  }
}

export default {
  async fetch(request: Request): Promise<Response> {
    try {
      return await route(request);
    } catch {
      // Fail closed: no detail, no log.
      return empty(500);
    }
  },
} satisfies ExportedHandler;
