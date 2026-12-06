# Web UI design

The browser interface for Djanki: what it is for, what it looks like, and why each
part of it exists. The stylesheet is `apps/webui/static/webui/djanki.css`, the
behaviour is `apps/webui/static/webui/djanki.js`, and the shell is
`apps/webui/templates/webui/base.html`.

## What the interface is for

Djanki is a wiki. Its readers arrive with one of three jobs:

1. **Read a page.** Usually a page someone linked them to, or one they searched for.
2. **Find a page.** Search, recent changes, a category, a watchlist.
3. **Change a page.** Edit the text, review a paragraph, argue with the history.

Everything else in the interface exists to keep those three jobs unblocked. A design
that adds a fourth job — browsing a dashboard, admiring a hero, exploring a menu —
has taken attention away from the three.

## The thesis: a document with a living margin

A wiki's material is *text and its lineage*. Djanki goes further than MediaWiki: the
paragraph, not the page, is addressable (`ParagraphLock`, `MergeProposal`). The
interface says so in two places and nowhere else:

- the **running head** above the title, which states who last saved the page, when,
  and how many times it has been saved;
- the **margin**, which carries the page's outline and, in future, site-defined
  navigation.

The prose column stays plain. There are no cards around paragraphs, no badges over
text, no icon gutter. The one place where the page's own structure is visible is the
margin — which is where a printed page has always kept it.

## What we took from the Human Interface Guidelines, and what we left

The HIG mirror at `hig/` was read as a set of arguments about interfaces, not as a
platform to imitate. Apple-specific material is excluded.

| Taken | Why it transferred |
| --- | --- |
| Clarity, deference, depth | The hierarchy argument: content is foreground, chrome is background. Chrome here is a hairline, not a shadow. |
| Semantic colour | Colour means something (link, attention, danger, success), never "brand accent applied to a card". Both palettes are defined by role, so dark mode redefines roles instead of repainting hexes. |
| Dynamic Type → fluid scale | `clamp()` on the display size and a fixed rem scale below it. Text grows with the reader's default size, and nothing is set below 12px. |
| Minimum hit targets | Interactive controls are ≥36px tall; primary buttons and inputs ≥40px. |
| Feedback and empty states | Every list has an empty state that names the situation and offers the next action. Errors say what happened and what to do. |
| Writing guidance | Active voice, sentence case, one action name through the whole flow, no apologising error copy. |
| Accessibility | Visible focus ring, skip link, live-region announcements, no colour-only encoding, reduced-motion support. |
| Dark Mode as a system preference | Followed, not toggled. See "Rejected" below. |
| Layout: margins, measure, safe rhythm | The measure is held at 68 characters; the page frame is capped; the margin is a working column, not padding. |

| Left | Why |
| --- | --- |
| SF / SF Symbols / Dynamic Type implementation | Fonts: **Literata** (reading) and **Schibsted Grotesk** (chrome), both OFL and self-hosted. Icons: none — Djanki's links are words, and a word is unambiguous. |
| Liquid Glass and Materials | No translucency, no blur, no vibrancy. A reference work is read for a long time; frosted layers cost legibility and buy nothing. |
| App-icon, sheet, tab-bar, haptic, watchOS/visionOS patterns | Platform idioms for apps, not for a hypertext site. |
| The system colour palette | Djanki is not an Apple app; using Apple's blues would read as imitation rather than decision. |

## Tokens

### Colour

| Role | Light | Dark | Used for |
| --- | --- | --- | --- |
| `--paper` | `#f4f4ee` | `#141613` | Page background. A pale sage-grey stock, deliberately not cream. |
| `--surface` | `#fbfbf6` | `#1b1e1a` | Inputs, panels, menu. One step up from paper. |
| `--surface-sunken` | `#ecece4` | `#101210` | Code, diff hunks, table hover. |
| `--ink` | `#1a1d19` | `#e7e9e1` | Body text and headings. Green-black, not neutral black. |
| `--ink-2` | `#565b54` | `#a9afa6` | Secondary text: subtitles, labels. |
| `--ink-3` | `#6e746d` | `#858c83` | Tertiary: column headers, timestamps. Still ≥4.5:1 on paper. |
| `--rule` | `#dddfd5` | `#2c302b` | Hairlines between rows and sections. |
| `--rule-2` | `#c7cabe` | `#3b4039` | Stronger rules: input borders, table headers. |
| `--link` | `#22407a` | `#a6bbf0` | Links and focus ring. Indigo, because a wiki link is a reference, not a brand. |
| `--link-visited` | `#5a3e72` | `#c2a9da` | Visited links. |
| `--attention` | `#8a5310` | `#dea95e` | Locks, pending proposals, old revisions. |
| `--danger` | `#8b2f2a` | `#e4918b` | Conflicts, deletions, missing pages. |
| `--success` | `#2c6a4a` | `#86c3a2` | Clean merges, diff additions. |

Dark mode is selected by `prefers-color-scheme` only; there is no in-page toggle and no
stored preference.

### Type

| Role | Family | Size / leading |
| --- | --- | --- |
| Page title | Literata 600 | `clamp(1.875rem, 1.45rem + 1.7vw, 2.375rem)` / 1.12 |
| Prose | Literata 400 | 1.125rem / 1.72, measure 68ch |
| Section headings in prose | Literata 600 | 1.5rem → 1rem |
| UI text | Schibsted Grotesk 400/500/600 | 0.9375rem / 1.5 |
| Metadata, table cells | Schibsted Grotesk | 0.8125rem |
| Labels, timestamps | Schibsted Grotesk | 0.75rem |
| Source text (editor, diff, checksums) | System monospace | 0.8125rem / 1.6 |

Chinese text falls through to a CJK stack that matches the role: `Songti SC` /
`Noto Serif SC` for prose (a serif Latin next to a sans CJK reads as an accident),
`PingFang SC` / `Noto Sans SC` for chrome. CJK faces are not self-hosted — they are
system fonts on every target platform and a full subset would dwarf the page.

Numerals in tables, counts and timestamps are `tabular-nums`, so a column of revision
numbers lines up.

### Space, radius, rule

A 4px-based scale (`--s1`…`--s8`). Radii are 4px on controls and 8px on panels;
nothing else is rounded. There are no shadows except the menu panel, and no gradient
anywhere.

## Layout

### Desktop, wide (≥ 80rem)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│ Djanki      ⌕ Search pages                              Ruping  Sign out  ≡  │ 56px, sticky
├──────────────────┬───────────────────────────────────────────────────────────┤
│                  │  Last edited │ By Ruping │ Revisions 128                  │ running head
│  Navigate        │  ───────────────────────────────────────────────────────  │
│    Recent changes│  Kassel                                                     │ title
│    Watchlist     │                                                             │
│    Search        │  [ Edit ]  History  Paragraphs  Watch                       │ actions
│                  │                                                             │
│  Tools           │  Kassel is a city in Hesse, Germany. It is the …            │ prose
│    Special pages │                                                             │
│    Upload        │  ## History                                                 │  outl in margin
│                  │  The city was first mentioned in 913 …                   │ │
│  English  切换   │                                                          │ │
└──────────────────┴───────────────────────────────────────────────────────────┘
   12.5rem sidebar         68ch measure                    13.5rem margin
```

### Tablet (72rem–80rem)

The sidebar collapses into the header menu (`≡`); the outline keeps its margin.

### Phone (< 40rem)

```
┌──────────────────────────┐
│ Djanki      Ruping   ≡   │
│ ⌕ Search pages           │
├──────────────────────────┤
│ Last edited │ By Ruping  │
│ Revisions 128            │
│ Kassel                   │
│ [ Edit ] History …       │
│ ▸ On this page           │  outline as a disclosure
│ prose …                  │
└──────────────────────────┘
```

Breakpoints and what changes at each:

| Width | Change | Why |
| --- | --- | --- |
| 40rem | header wraps to two rows; search becomes full width | a 26rem search field and a brand do not fit on one line |
| 72rem | the outline moves into a right margin column | below this, a 13.5rem column would eat the measure |
| 80rem | the navigation sidebar appears; the header menu disappears | the same navigation tree, presented where there is room |

Alignment: everything is left-aligned. The text block is optically centred by the
outline's symmetric absence on the left, never justified.

## Components, and why each one exists

Every component below answers a question a reader actually has. If it does not, it is
not in the interface.

| Component | Why it exists | Why here | Without it |
| --- | --- | --- | --- |
| **Site header** | Answers "where am I, and what else is here" in one line, on every page. | Sticky, because a long article scrolls far past the top and the two things needed mid-article are search and the page's own actions. | Every navigation costs a page load. |
| **Brand** | Returns to a stable home. A wiki has no other root. | Top-left, the conventional origin. | Readers cannot get home from the middle of an article. |
| **Search field in the chrome** | A wiki is navigated by retrieval, not by a tree. | Header: finding a page never costs a page load; the `/search/` page reuses the same field instead of drawing a second one. | Search becomes a destination rather than a reflex. |
| **Account slot** | Signing in is what puts a name on a save. | Right of the search field, lowest prominence — most readers are anonymous. | Readers cannot tell whether their edits will be attributed. |
| **Language switch** | The interface is bilingual; a reader must not lose their page by changing language. | Beside the navigation, as a plain form that POSTs and returns to the same URL. | Switching language silently dumps the reader on the home page, or is impossible. |
| **Menu disclosure (`≡`)** | Carries the navigation below the sidebar breakpoint. | Header, only when the sidebar is not shown. | Narrow viewports lose every destination except search. |
| **Sidebar / nav tree** | The site's persistent destinations, in one place. | A left column at ≥80rem; the same partial rendered into the menu below that. | Navigation would live only in a dropdown, invisible until opened. |
| **Masthead** (home only) | Says what this wiki is, then gets out of the way. | The home page's first screen: name, size in one line, and a search field as the primary action. | The home page has to improvise an identity every visit. |
| **Running head** | A reader needs provenance before trusting text: last save, who, how many revisions. | Directly above the title, as a labelled strip divided by hairlines. It is the page's colophon. | Freshness and authorship are hidden on a separate history page. |
| **Page title** | The page's identity; aliases 301 to it. | The largest type on the page, once. | — |
| **Action row** | The four things one can do to a document. | Under the title, where the reader decides what to do next. | Actions would be scattered between a menu and a footer. |
| **Primary button (“Edit”)** | Editing is the wiki's core gesture. | The only filled control on the screen. Every other action is a quiet button, so there is exactly one obvious next step. | Every action competes for attention; none reads as primary. |
| **Outline** | Long reference pages are unreadable without an index of their sections. | The right margin at ≥72rem (generated from real `h2`/`h3` headings, with a current-section marker); a `<details>` disclosure above the article below that. | Long pages have no entry points other than scrolling. |
| **Prose column** | The content is the product. | 68ch, Literata, 18px/1.72. | — |
| **Document footer** | The colophon: which revision this is, a permanent link, page information. | After the text, where a reader looks once finished. | No stable way to cite exactly what was read. |
| **List rows** | Pages, categories and search hits are homogeneous — a table of equals. | Hairline-separated rows, not cards: a card implies a self-contained object with its own hierarchy, and a list row is one line of a longer list. | Either a wall of cards or an unreadable paragraph of links. |
| **Tables** (history, recent changes, special listings) | Revision facts are genuinely tabular: date, editor, summary, revision. | Tables, with tabular numerals and a sticky-free header. | Scanning a sequence over time becomes guesswork. |
| **Chips** | Mark a row's exceptional state (minor, bot, suppressed, locked, conflict). | Inline, after the text they qualify, never as a colour-only signal — each chip carries a word. | Exceptions are invisible, or encoded only in colour. |
| **Notices** | Explain a consequence before it happens: old revision, edit conflict, closed registration. | Above the content they qualify, with a 3px leading rule in the semantic colour. | Readers act without knowing the state of what they are editing. |
| **Forms** | The write path. | One column, labels above fields, hints below, actions in a rule-separated bar. | — |
| **Source textarea** | The source is markup; the face should show its structure. | Monospace, full measure, resizable. | Prose styling lies about the content being edited. |
| **Diff** | Shows what changed between two revisions. | Full-width lines coloured by kind, signs kept in the text so a copied diff is still a diff. | The reader compares two pages by eye. |
| **Facts list** (`<dl>`) | Metadata is term/definition pairs, not prose. | Two-column definition grid, collapsing to one column on phones. | Metadata becomes a paragraph nobody scans. |
| **Pager** | Lists are long. | Below the list, with position and two labelled directions; labels say "newer/older" for revisions and "previous/next" for results. | Readers cannot tell which direction is backwards. |
| **Empty states** | Emptiness is information, not an error. | Inside the region that would have held the list; each names the situation and offers the next action. | A blank page reads as a broken page. |
| **Paragraph disclosure** | A page can have dozens of paragraphs; only one is being edited. | `<details>` per paragraph on `/paragraphs/{title}`, with the first line as its summary. | The page becomes a wall of open textareas. |
| **Lock control** | Paragraph locks are exclusive and time-limited; the reader must see and act on that. | Beside the paragraph's own metadata, inside its disclosure. | Locks are invisible until a save fails. |
| **Proposal table** | A merge proposal is a set of per-paragraph decisions. | A table of paragraph, change, conflict, base, proposed, decision — with the decide form in its row. | Reviewing a merge means reading a wall of paragraphs. |

### Rules that keep the page quiet

- **One filled control per screen.** Everything else is a quiet button, a text link, or
  a link button.
- **Hairlines, not shadows or cards.** Structure is drawn with 1px rules.
- **No decoration that carries no information.** The outline exists because headings
  exist; the running head exists because the revision does.
- **No icon-only controls.** Every action is a word, so it needs no legend.
- **Sentence case everywhere.** No all-caps labels, no eyebrow labels above headings.

## Motion

There is no page-load animation and no scroll-triggered reveal. The only transitions
are 120ms colour/border changes on interactive elements, and the skip link sliding into
view on focus. `prefers-reduced-motion: reduce` removes them.

## Progressive enhancement and History API navigation

The server renders every URL completely. `djanki.js` upgrades same-origin link clicks
into client-side transitions:

1. The click is intercepted only for same-origin, same-window, unmodified GET
   navigations. Downloads, external links, `target`s and in-page anchors are left alone.
2. The client fetches the target URL with `X-Djanki-Fragment: 1`.
3. `apps.webui.context_processors.fragment_base` sees that header and switches the page
   template to `webui/_fragment.html`, which renders the same `{% block content %}` plus
   the document title and path — no shell, no second view layer, no parallel route set.
4. The client replaces `#content`, sets `document.title`, pushes the final URL
   (following redirects, so aliases land on their canonical address), updates
   `aria-current`, moves focus to the new heading and announces the title to a live
   region. `popstate` replays the same fetch without pushing.

Failure is always the same: on any error, a non-HTML response, a cross-origin response,
or a missing fragment, the client performs a normal navigation to the URL. With
JavaScript disabled the site is an ordinary server-rendered wiki.

Forms are not intercepted. A POST ends in a redirect, and a redirect deserves a full
page load.

## Search engine metadata

Every page carries:

- a `<title>` and a `<meta name="description">` derived from the rendered article
  (`apps/webui/seo.py` strips markup and cuts at 160 characters);
- `<link rel="canonical">` built from the request path with the query string dropped —
  `?page=2` and `?diff=…` are views, not documents;
- Open Graph tags (`og:type=article` on pages, with `article:modified_time`);
- a schema.org `Article` block in `application/ld+json`, with `<` escaped;
- `<meta name="robots" content="noindex">` on search results, edit, history, revision,
  diff, watchlist, login and registration, because those are views of a document or
  private state rather than documents.

Because the content is server-rendered, a crawler needs no JavaScript to read a page:
the fragment layer is an optimisation for the browser, never the only rendering.

## Internationalization

Templates render interface text through `{% ui %}`, which layers the
MediaWiki-namespace overrides of `apps.interface` over the same gettext catalogues
described in [ADR 0019](../../arch/decisions/0019-mediawiki-namespace-interface-messages.md).
The English source string remains the gettext msgid, and `ui_lazy` gives form labels
the same runtime resolution. `LANGUAGES` ships English and Simplified Chinese;
`locale/zh_Hans/LC_MESSAGES/django.po` holds 241 messages with `nplurals=1` (Chinese
has one plural form). The switcher is a POST to `set_language` that carries `next`, so
the reader stays where they were. Dates are rendered through Django's localized
`date` filter, and language-sensitive numerals use `tabular-nums`.

## Extension seams

Two things a MediaWiki site customises on its own are designed into the shell rather
than bolted on later:

- **Interface text and site assets** (`MediaWiki:*`): `apps.interface` resolves
  message overrides from namespace 8, and `base.html` injects
  `MediaWiki:Common.css` and `MediaWiki:Common.js` into the `site_styles` and
  `site_scripts` blocks. `{% block head_extra %}` stays available for a future
  gadget registry. Editing the pages requires `core.edit_interface`.
- **Sidebar** (`MediaWiki:Sidebar`): navigation lives in `webui/_site_nav.html`, one
  partial rendered into both the desktop sidebar and the header menu. A site-editable
  sidebar can replace that partial's contents; the containers, breakpoints and the
  `aria-current` logic stay as they are. This parser is not implemented yet.

The sidebar slot is reserved in the responsive grid (12.5rem at ≥80rem, header menu
below), so adding entries or replacing the tree with site-defined sections does not
change the layout.

## Rejected on purpose

| Rejected | Why |
| --- | --- |
| Cards for lists and metadata | A card says "this is an object with its own hierarchy". A list row says "this is one of many". |
| Gradient washes, glow, frosted layers | Decoration that competes with text. |
| A dark-first palette | A reference work is read for hours; the paper-like light theme is the default, and dark follows the system. |
| In-page theme toggle | The OS already knows the reader's preference. A toggle adds state, a control, and a thing to explain. |
| A hero with a big statistic | The home page's job is search and orientation, not a metric. |
| ALL-CAPS eyebrows and tracked labels | They appear on generated pages regardless of subject; sentence case carries labels here. |
| Middle-dot metadata strings (`A · B · C`) | The running head uses labelled pairs and hairline dividers instead; a dot between two facts says nothing about where one ends. |
| Icon-only buttons and an icon font | Every control here can be named in a word. |
| Client-side-only rendering | It would break crawlers, no-JS readers, and the existing Django test suite, for a benefit the fragment layer already provides. |
| Infinite scroll | It breaks the back button, the pager's position signal, and citation of "page 2". |
| A floating action bar on phones | It covers the text being read. The Edit button sits under the title. |
