import { SiteShell } from "@/components/site-shell";
import { courseNav } from "@/lib/nav";

export default function SiteLayout({ children }: { children: React.ReactNode }) {
  return <SiteShell courses={courseNav()}>{children}</SiteShell>;
}
