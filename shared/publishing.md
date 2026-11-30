# Publishing and GitHub Pages

## Architecture

- **Site:** a Next.js 15 App Router static export in `apps/web/`, styled with Astryx (neutral theme) like the main StackShade site. It reads `courses/catalog.json`, each `course.json` and the Markdown/JSON content at build time, following the [content format](standards/content-format.md).
- **Diagrams:** `apps/web/scripts/prebuild.ts` renders every ```` ```mermaid ```` block with headless Chromium into light and dark SVGs plus a PNG, cached by content hash in `apps/web/.cache/mermaid`. A diagram that fails to render falls back to its source as a code block.
- **Decks:** each `slides.md` becomes a 16:9 web presenter (notes, presenter window, overview, optional webcam bubble, print to PDF) and a `.pptx` download generated with pptxgenjs, speaker notes included.
- **Search:** a build-time index (`search-index.json`) queried in the browser.
- **Deploy:** `.github/workflows/pages.yml` validates content (`python3 scripts/validate-content.py`), builds `apps/web`, uploads `apps/web/out` and deploys to Pages on every push to `main`. Pull requests run the build only.

## Public URL

`https://stack-shade.github.io/courses/` (base path `/courses`). Course pages live at `/courses/<course>/`, lessons at `/courses/<course>/lessons/<slug>/` and decks at `.../slides/`. Old `/courses/courses/<course>/…` links redirect.

## Build locally

```bash
cd apps/web
bun install
bun run build                 # diagrams, .pptx, next build, output check
bun scripts/serve.ts 4600     # http://localhost:4600/courses/
```

If the bundled Chromium does not start on your machine, set `CHROMIUM_PATH` to a working Chrome binary.

## Present a deck

Open any lesson, choose **Slides**, then press `?` for keys: arrows to move, `F` full screen, `N` notes, `P` presenter window, `O` overview, `W` webcam bubble (only requested when you press it), `R` reveal a quiz answer. Print the deck page for a one-slide-per-page PDF.

## Generated files

`.pptx`, PDF, rendered diagrams and built HTML are build artifacts. They are git-ignored and must not be committed. Markdown is the source of truth.

## Manual repository setting

If GitHub Actions cannot enable Pages, open [Settings → Pages](https://github.com/stack-shade/courses/settings/pages), choose **GitHub Actions** as the source, then rerun the deploy workflow.
