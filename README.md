# Translational Sensory & Circadian Neuroscience Unit (MPS/TUM/TUMCREATE)

The Quarto website for **join.tscnlab.org** provides general guidance about
student projects, research internships, jobs, doctoral programmes, research
visits and external funding.

Individual project listings and adverts are **not published**. The 27 original
records in `projects/` remain in the repository as an unpublished source archive.
Their historical `status` values do not control publication. The build never
renders them, generates a catalogue from them or exports their individual PDFs.

## Reproducible HTML and PDF

`student-projects.qmd` is the source of the general student guidance. Quarto
renders `_site/student-projects.html`; the post-render hook extracts that page's
visible headings, paragraphs, lists and links to create
`_site/student-projects.pdf`. There is no separate editable PDF copy.

The PDF uses the original unit logo and embedded Bitstream Vera fonts supplied
with ReportLab. It flows naturally over A4 pages at fixed readable font sizes,
with the unit identity and content update date on every page. Navigation,
decorative images, hidden text and the `.guidance-download` control are excluded.
Internal links become absolute website URLs so they work from a downloaded PDF.

## Local build and preview

Install [Quarto 1.6.43](https://quarto.org/docs/download/) and Python 3.13, then run:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/build.py build
python -m http.server 4173 --bind 127.0.0.1 --directory _site
```

Open **http://127.0.0.1:4173/**, or open `_site/index.html` directly. Internal
navigation uses explicit relative HTML files, including `index.html`, so it
also works through `file://` URLs. The complete publication is `_site/`.

The full build removes old `_site/` output and Quarto's generated index cache
before rendering. This matters when withdrawing pages: old adverts must not
remain accessible or survive in a search index or sitemap. Use a full build
before publishing. No LaTeX installation is required.

After the first build, `quarto preview --no-browser` can be used for editing.
For a first-ever direct render or preview, run `python scripts/build.py prepare`
first because Quarto discovers include files before its pre-render hook. Keep
the virtual environment activated; hooks use `python3`.

## Public pages and shared content

- `index.qmd`: overview of the five routes into the unit and programme links.
- `student-projects.qmd`: general eligibility, location, funding and enquiry
  guidance, plus external internship programmes. The PDF download control must
  stay inside a `.guidance-download` div.
- `programmes.qmd`: a legacy landing page linking to the general student guidance;
  it contains no former project lists, titles, background counts or query links.
- `jobs.qmd`: vacancies. `en.jobs_status` in `shared/content.yml` supplies the
  shared vacancy status on the home and jobs pages.
  Approved job advert PDFs are stored in `assets/jobs/`, linked from the vacancy
  and explicitly included in both `_quarto.yml` resources and the public-file
  allowlist in `scripts/build.py`. They are separate from the unpublished student
  project archive. Keep the current vacancy link in `phd.qmd` up to date.
- `phd.qmd`: structured programmes, application dates and funding conditions.
- `research-visits.qmd`: short research visits and relevant funding routes.
- `shared/content.yml`: unit name, content date, expectations, funding,
  application guidance and contact addresses. Generated include files in
  `_generated/` must not be edited directly.
- `filters/layout.lua` and `assets/site.css`: shared layout and presentation.
  The nine navigation links remain visible without a menu toggle or JavaScript.
- `scripts/pdfs.py`: the general guidance PDF renderer.

All opportunities require attendance in person at the agreed host location.
Remote options are not offered. Keep eligibility and funding conditions
consistent between the student page and How to apply. The policy on AI-generated
emails and the hidden agent instruction belong only on How to apply; they must
not appear in the student PDF.

When updating a programme, check its official source, revise its status and
dates wherever displayed, and update the content date. The site does not
change application status automatically after a deadline. Admission, selection,
supervision and funding are separate decisions; programme listings do not
promise a position in the unit.

`last_updated` in `shared/content.yml` records the content update, not the build
time. Update this ISO date when changing public guidance. Identical sources
produce the same dated PDF.

## Unpublished source archive

`projects/<stable-semantic-slug>/index.qmd` preserves each historical record's
YAML metadata and complete Markdown body. `templates/project.qmd` is a historical
record template, not a way to publish a new vacancy. Metadata validation remains
in place for archive integrity: unique semantic slugs, canonical directories,
English/German language keys, required fields and the documented Markdown
subset. Allowed locations are Tübingen and Munich only.

Do not add project paths back to the Quarto render list or public resources.
The layout filter rejects documents with project `slug` metadata, and the
public-output validator rejects all `projects/**` files and archived titles or
slugs in HTML, JSON, XML and the guidance PDF. Any future decision to republish
individual projects requires an explicit change to this publication policy.

The archive is retained in this Git repository and its history; “unpublished”
means excluded from the website, not confidential. Private protocols, working
material and credentials belong outside this repository. Filename checks and
`.gitignore` rules are additional guards, not a substitute for editorial review.

## Branding

`assets/tscn-logo.png` is the unmodified canonical unit logo, shared by HTML and
PDF. `assets/PROVENANCE.md` records its source and SHA-256, along with programme
marks. The build verifies the logo digest; an unexpected upstream change fails
validation. No network is needed when the verified assets and dependencies are
already installed.

`_quarto.yml` sets `assets/favicon.png` as the browser icon and
`assets/social-preview.png` as the default sharing image. Open Graph and large
Twitter/X cards use each page's title with that image. To update the sharing
card, edit `templates/social-preview.html`, run
`python scripts/render_social_preview.py` with browser dependencies installed,
and commit the PNG. The script supports `PLAYWRIGHT_CHROMIUM_EXECUTABLE`.

## Validation and review

```sh
python scripts/build.py validate       # archived metadata, logo, tracked private paths
python scripts/build.py build          # clean HTML render, general PDF, public-output checks
python scripts/build.py pdfs           # regenerate general PDF from existing rendered HTML
python scripts/build.py check-output   # validate an existing publication
python -m unittest discover -s tests -v
```

Output checks require the 11 public HTML pages and the general A4 PDF, complete
PDF prose and links, full unit identity, current content dates, internal links
and anchors, the domain file and an explicit file allowlist. Archived project
files, titles, slugs and discovery controls are rejected. The tests inject stale
files and index entries to verify that they fail, restoring the output afterwards.

For browser QA:

```sh
python -m pip install -r requirements-dev.txt
python -m playwright install chromium
python scripts/check_browser.py
```

The browser script checks all 11 routes at 1440, 390 and 320 pixels, always-visible
navigation, keyboard access, opportunity/application links, funding anchors and
the student guidance download. It verifies all old project HTML/PDF URLs return
404, obsolete search URLs expose no catalogue, and general navigation works
without JavaScript and from local HTML files. Screenshots and a report are saved
to `test-results/`. An existing Chrome executable can be selected with
`PLAYWRIGHT_CHROMIUM_EXECUTABLE`. On Linux, install Chromium with `--with-deps`.

Render and inspect **every page** of the guidance PDF after content or layout
changes. For example, with Poppler installed:

```sh
pdftoppm -png -scale-to 1400 _site/student-projects.pdf /tmp/student-guidance
```

Check typography, spacing, page breaks, logo proportions and footer legibility.
Text extraction checks do not replace visual inspection.

## GitHub Pages and join.tscnlab.org

`.github/workflows/pages.yml` installs pinned dependencies and Quarto, validates
the sources, renders the site and guidance PDF, then runs output, regression and
browser checks. It retains a `website-and-qa` review artifact. Only successful
non-PR runs on `main` deploy `_site/` to GitHub Pages; pull requests do not deploy.
The deployment job alone receives write/OIDC permissions.

Repository/domain setup:

1. In **Settings → Pages → Build and deployment**, select **GitHub Actions**.
2. Verify the custom domain for the GitHub organisation and set the repository's
   Pages custom domain to `join.tscnlab.org`.
3. Set the DNS **CNAME for `join` to `tscnlab.github.io`**, without the repository
   name. Remove conflicting records for the same host if present.
4. After DNS/certificate provisioning, enable **Enforce HTTPS**.
5. Push reviewed source to `main` and verify the Pages deployment and live site.

The `CNAME` file in the publication declares the custom domain, but does not
configure GitHub's repository settings. `_quarto.yml` supplies the site URL and
`robots.txt` references the generated sitemap. Retired project paths are absent
from the deployed artifact and receive the site's 404 page.

See GitHub's [custom workflow guide](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)
and [custom-domain guide](https://docs.github.com/en/pages/configuring-a-custom-domain-for-your-github-pages-site/managing-a-custom-domain-for-your-github-pages-site)
for administration details.

The GitHub build runner is pinned to Ubuntu 24.04, supported by Playwright 1.55. Review runner compatibility when updating Playwright.
