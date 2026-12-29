# Publishing

| Workflow | When | What |
|---|---|---|
| `helsinki3d-ci.yml` | pull requests, pushes to branches | checks the areas, runs the tests, builds the site, starts it in a browser |
| `helsinki3d-deploy.yml` | push to `main` | the same checks, then publishes to GitHub Pages |
| `helsinki3d-data-refresh.yml` | Mondays, or by hand | new data → pull request; news that needs a person → issue |

## Two settings, once

1. **Settings → Pages → Source: GitHub Actions.** Until now Pages served the `docs/` folder of `main` directly. The
   deploy workflow publishes `docs/` at the same address as before and adds the viewer under `/helsinki3d/`. Do this after the
   workflows are on `main`, then run **Helsinki 3D · deploy** by hand once.
2. **Settings → Actions → General → Allow GitHub Actions to create and approve pull requests.** The weekly refresh needs
   it to open its pull request.

There are no keys or secrets: every source is open.

## Anywhere else

`npm run build` makes `dist/`, plain files that work in any folder of any web server. About 50 MB, of which a visitor
loads only what they look at. Serve it over https, or browsers block the live feeds.

To give the project a repository of its own, move `helsinki3d/` and the three workflows, and remove the
`helsinki3d/` prefixes and the `docs/` step from the workflows. Only `pipeline/import_jatkasaari_plan.py` reads the
Minecraft project's files; the data it made is already in `areas/jatkasaari_planned/`.

## Going back

Revert the commit on `main`; the deploy workflow publishes the previous state. An area can also be hidden at once by
setting its `status` to `draft`.
