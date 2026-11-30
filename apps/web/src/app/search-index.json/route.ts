import { buildSearchDocs } from "@/lib/content/search";

export const dynamic = "force-static";

export function GET() {
  return Response.json({ version: 1, docs: buildSearchDocs() });
}
