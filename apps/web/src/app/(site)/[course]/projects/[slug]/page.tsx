import type { Metadata } from "next";
import { DocPageView, docMetadata, docStaticParams } from "@/components/doc-page";

type Params = { course: string; slug: string };

export function generateStaticParams(): Params[] {
  return docStaticParams("projects");
}

export const dynamicParams = false;

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { course, slug } = await params;
  return docMetadata("projects", course, slug);
}

export default async function ProjectsPage({ params }: { params: Promise<Params> }) {
  const { course, slug } = await params;
  return <DocPageView kind="projects" course={course} slug={slug} />;
}
