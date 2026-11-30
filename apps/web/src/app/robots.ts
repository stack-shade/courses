import type { MetadataRoute } from "next";
import { absoluteUrl } from "@/lib/site";

export const dynamic = "force-static";

/**
 * /courses/robots.txt. Crawlers read robots.txt only at the host root
 * (stack-shade.github.io/robots.txt, served by the main site repository), so
 * that file must also list this sitemap. Legacy /courses/courses/… pages stay
 * crawlable so search engines can follow their redirects (they are noindex).
 */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: "*", allow: "/" }],
    sitemap: absoluteUrl("/sitemap.xml"),
    host: "stack-shade.github.io",
  };
}
