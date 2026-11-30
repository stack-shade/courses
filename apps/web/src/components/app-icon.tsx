"use client";

import { Icon, type IconProps } from "@astryxdesign/core/Icon";
import {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Circle,
  Clock,
  Code2,
  Download,
  ExternalLink,
  FileText,
  FlaskConical,
  Github,
  GraduationCap,
  Hammer,
  Layers,
  ListChecks,
  Lock,
  Presentation,
  Search,
  Target,
  Terminal,
  Youtube,
} from "lucide-react";

/**
 * Lucide icons by name, for server components. Server components cannot pass
 * an icon component into Astryx's client <Icon>, so they pass a name instead.
 */
const ICONS = {
  ArrowLeft,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  Circle,
  Clock,
  Code2,
  Download,
  ExternalLink,
  FileText,
  FlaskConical,
  Github,
  GraduationCap,
  Hammer,
  Layers,
  ListChecks,
  Lock,
  Presentation,
  Search,
  Target,
  Terminal,
  Youtube,
} as const;

export type AppIconName = keyof typeof ICONS;

export function AppIcon({ name, ...props }: { name: AppIconName } & Omit<IconProps, "icon">) {
  return <Icon icon={ICONS[name]} {...props} />;
}
