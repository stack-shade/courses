"use client";

import { usePathname } from "next/navigation";
import { AppShell } from "@astryxdesign/core/AppShell";
import { TopNav, TopNavHeading, TopNavItem } from "@astryxdesign/core/TopNav";
import { IconButton } from "@astryxdesign/core/IconButton";
import { Button } from "@astryxdesign/core/Button";
import { Icon } from "@astryxdesign/core/Icon";
import { NavIcon } from "@astryxdesign/core/NavIcon";
import { Section } from "@astryxdesign/core/Section";
import { Grid } from "@astryxdesign/core/Grid";
import { VStack } from "@astryxdesign/core/Stack";
import { Heading } from "@astryxdesign/core/Heading";
import { Text } from "@astryxdesign/core/Text";
import { Link } from "@astryxdesign/core/Link";
import { Divider } from "@astryxdesign/core/Divider";
import { GraduationCap, Moon, Search, Sun, Youtube } from "lucide-react";
import { useColorMode } from "@/app/providers";
import { SITE } from "@/lib/site";

export interface NavEntry {
  label: string;
  href: string;
  hasGlossary?: boolean;
}

function isActive(pathname: string, href: string) {
  if (href.startsWith("http")) return false;
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(href);
}

function SiteFooter({ courses }: { courses: NavEntry[] }) {
  const groups = [
    { title: "Courses", links: courses },
    {
      title: "Practice",
      description: "Sketch rough ideas, map systems, teach concepts visually, and work through problems.",
      links: [{ label: "Open Sketchflow", href: "https://sketchflow.space/" }],
    },
    {
      title: "Learn",
      links: [
        { label: "All courses", href: "/" },
        { label: "Search", href: "/search/" },
        ...courses.filter((c) => c.hasGlossary).map((c) => ({ label: c.label + " glossary", href: c.href + "glossary/" })),
      ],
    },
    {
      title: "StackShade",
      links: [
        { label: "Main site", href: SITE.mainSite },
        { label: "YouTube", href: SITE.youtube },
        { label: "Course source on GitHub", href: SITE.repo },
      ],
    },
  ];
  return (
    <Section variant="muted" dividers={["top"]} padding={8}>
      <VStack gap={8} maxWidth={1120} className="mx-auto w-full">
        <Grid columns={{ minWidth: 180, max: 5 }} gap={8}>
          <VStack gap={2}>
            <Heading level={2}>StackShade Courses</Heading>
            <Text color="secondary">Learn faster, understand deeper, remember longer, and build like real engineers.</Text>
          </VStack>
          {groups.map((group) => (
            <VStack key={group.title} gap={2} as="nav" aria-label={group.title}>
              <Text type="label" weight="semibold">
                {group.title}
              </Text>
              {group.links.map((link) => (
                <Link key={link.href} href={link.href} color="secondary" isExternalLink={link.href.startsWith("http")}>
                  {link.label}
                </Link>
              ))}
              {"description" in group && (
                <Text type="supporting" color="secondary">
                  {group.description}
                </Text>
              )}
            </VStack>
          ))}
        </Grid>
        <Divider />
        <Text type="supporting" color="secondary">
          © {new Date().getFullYear()} StackShade. Free to read; lessons are drafts until marked published.
        </Text>
      </VStack>
    </Section>
  );
}

export function SiteShell({ children, courses }: { children: React.ReactNode; courses: NavEntry[] }) {
  const pathname = usePathname() ?? "/";
  const { mode, toggle } = useColorMode();
  // Five courses do not fit the bar: one "Courses" entry, plus the course you are in.
  const current = courses.find((c) => isActive(pathname, c.href));

  return (
    <AppShell
      height="auto"
      variant="surface"
      topNav={
        <TopNav
          label="StackShade Courses navigation"
          heading={
            <TopNavHeading
              heading="StackShade Courses"
              headingHref="/"
              logo={<NavIcon icon={<Icon icon={GraduationCap} size="sm" />} />}
            />
          }
          centerContent={
            <>
              <TopNavItem label="Courses" href="/#courses" isSelected={pathname === "/"} />
              {current && <TopNavItem label={current.label} href={current.href} isSelected />}
              <TopNavItem label="StackShade" href={SITE.mainSite} />
            </>
          }
          endContent={
            <>
              <IconButton
                label="Search courses"
                tooltip="Search"
                variant="ghost"
                icon={<Icon icon={Search} size="sm" />}
                href="/search/"
              />
              <IconButton
                label={mode === "dark" ? "Switch to light mode" : "Switch to dark mode"}
                tooltip={mode === "dark" ? "Light mode" : "Dark mode"}
                variant="ghost"
                icon={<Icon icon={mode === "dark" ? Sun : Moon} size="sm" />}
                onClick={toggle}
              />
              <Button
                label="YouTube"
                variant="primary"
                icon={<Icon icon={Youtube} size="sm" />}
                href={SITE.youtube}
                target="_blank"
                rel="noopener noreferrer"
              />
            </>
          }
        />
      }>
      <VStack gap={0}>
        {children}
        <SiteFooter courses={courses} />
      </VStack>
    </AppShell>
  );
}

/** Centered page column used by every page body. */
export function PageColumn({ children, width = 1120 }: { children: React.ReactNode; width?: number }) {
  return (
    <VStack gap={10} maxWidth={width} paddingInline={6} paddingBlock={10} className="mx-auto w-full">
      {children}
    </VStack>
  );
}
