# Publishing and GitHub Pages

The website is not built yet. This file describes the target. The implementation brief is the root [CLAUDE_BUILD_PROMPT.md](../CLAUDE_BUILD_PROMPT.md).

## Target architecture

- A Next.js App Router application in `apps/web/`. It reads content from `courses/` and validates every `course.json` and front matter block with Zod, following the [content format](standards/content-format.md).
- Slidev renders each `courses/<slug>/slides/*.md` deck as HTML. PDF and PPTX exports are generated in CI.
- A static export for GitHub Pages. No runtime server or database.
- GitHub Actions in `.github/workflows/` validate, build, export decks, upload the artifact and deploy.

## Public URL

`https://stack-shade.github.io/courses/`. The site must use the `/courses` base path. Check deep links and asset URLs in the built output.

## Generated files

PPTX, PDF and built HTML are build artifacts. They are git-ignored and must not be committed. Markdown is the source of truth for lessons and decks.

## Preview a deck locally

```bash
npx @slidev/cli courses/system-design/slides/08-caching.md
```

## Manual repository setting

If GitHub Actions cannot enable Pages, open [Settings → Pages](https://github.com/stack-shade/courses/settings/pages), choose **GitHub Actions** as the source, then rerun the deploy workflow.
