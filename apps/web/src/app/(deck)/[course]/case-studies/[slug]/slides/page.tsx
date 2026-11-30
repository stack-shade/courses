import type { Metadata } from "next";
import { DeckPage, deckMetadata, deckStaticParams } from "@/components/presenter/deck-page";

type Params = { course: string; slug: string };

export function generateStaticParams(): Params[] {
  return deckStaticParams("case-studies");
}

export const dynamicParams = false;

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { course, slug } = await params;
  return deckMetadata("case-studies", course, slug);
}

export default async function SlidesPage({ params }: { params: Promise<Params> }) {
  const { course, slug } = await params;
  return <DeckPage kind="case-studies" course={course} slug={slug} />;
}
