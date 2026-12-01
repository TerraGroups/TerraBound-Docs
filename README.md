# TerraBound Documentation (`TerraBound-Docs`)

Unified, bilingual (English / 简体中文) documentation site for **[TerraBound](https://github.com/TerraGroups/TerraBound)** and **[TerraBound-Data](https://github.com/TerraGroups/TerraBound-Data)**, built with [Hugo](https://gohugo.io/) and the [pgsty/oink](https://github.com/pgsty/oink) engineering documentation theme.

This repository is the **Single Source of Truth (SSOT)** for all public user guides, architecture baselines, SDK documentation, ETL/i18n pipeline manuals, and Schema 1 interface specifications.

## Prerequisites

- **Go** (1.22+) — required to resolve the `github.com/pgsty/oink` Hugo Module
- **Hugo Extended** (latest recommended)

## Local Preview

```bash
hugo server -D
```

## Production Build

```bash
hugo --cleanDestinationDir --gc --minify --environment production --printPathWarnings
```

## Deployment (GitHub Pages)

Push to `main` to trigger [`.github/workflows/github-pages.yaml`](.github/workflows/github-pages.yaml), which automatically builds the site with the repository's GitHub Pages `baseURL` and deploys it.

> Before deploying, enable **Settings → Pages → Build and deployment → Source: GitHub Actions** in your GitHub repository, and update `baseURL` and `github_repo` URLs in [`hugo.yaml`](hugo.yaml) if you host under a different organization or custom domain.
