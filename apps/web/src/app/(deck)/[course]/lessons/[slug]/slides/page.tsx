import type { Metadata } from "next";
import { DeckPage, deckMetadata, deckStaticParams } from "@/components/presenter/deck-page";

type Params = { course: string; slug: string };

export function generateStaticParams(): Params[] {
  return deckStaticParams("lessons");
}

export const dynamicParams = false;

export async function generateMetadata({ params }: { params: Promise<Params> }): Promise<Metadata> {
  const { course, slug } = await params;
  return deckMetadata("lessons", course, slug);
}

export default async function SlidesPage({ params }: { params: Promise<Params> }) {
  const { course, slug } = await params;
  return <DeckPage kind="lessons" course={course} slug={slug} />;
}
