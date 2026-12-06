# Components

The interface's vocabulary: what each class is for, the markup it expects, and the
states it must support. Tokens are in [tokens.md](tokens.md); accessibility rules are
in [accessibility.md](accessibility.md); the rationale for each component is in
[index.md](index.md).

Naming is `block__element--modifier`. A state that is not a variant of the component
is an `is-*` class (`.is-positive`, `.is-watched`) or an ARIA attribute
(`aria-current`, `aria-invalid`, `disabled`). Do not invent a new component when a
modifier explains the difference.

## Layout shell

### `.skip-link`

The first focusable element; moves into view on focus. Targets `#content`.

```html
<a class="skip-link" href="#content">Skip to content</a>
```

### `.shell`, `.shell--split`, `.main`

`.shell` caps the frame at `--frame` and applies fluid inline padding. `.shell--split`
adds the navigation column at ≥80rem. `.main` owns the vertical page rhythm.

```html
<div class="shell shell--split">
  <aside class="site-sidebar">…</aside>
  <main class="main" id="content">…</main>
</div>
```

### `.page-column`, `.page-column--narrow`

Constrains a page to the 68ch measure; `--narrow` is for sign-in, registration and
other single-column forms (26rem).

### `.doc`, `.doc--outlined`, `.doc-margin`

The reading grid. `--outlined` adds the right margin column at ≥72rem; `.doc-margin`
holds the outline. Without an outline the grid is one centered column.

```html
<div class="doc doc--outlined doc--has-outline">
  <header class="doc-head">…</header>
  <div class="doc-body">…</div>
  <footer class="doc-foot">…</footer>
  <aside class="doc-margin"><nav class="outline">…</nav></aside>
</div>
```

## Navigation and chrome

### `.site-header`, `.site-header__inner`

Sticky header at `--header-h` with a hairline bottom rule. It contains the brand, the
search form, the account slot and the menu disclosure. At ≤40rem the inner row wraps
and the search takes the full width.

### `.brand`

The wordmark and the way home. Literata 600, ink, no visited colour. Hover underlines.

```html
<a class="brand" href="/">Djanki</a>
```

### `.search`, `.search__input`

The header search. A `role="search"` form with a visually hidden label and a
visually hidden submit button; the input carries the placeholder and the current query.
The input is 36px tall and shares the control tokens.

```html
<form class="search" method="get" action="/search/" role="search">
  <label class="visually-hidden" for="site-search">Search pages</label>
  <input class="search__input" id="site-search" type="search" name="q">
  <button class="visually-hidden" type="submit">Search</button>
</form>
```

### `.account`, `.account__name`, `.account__link`, `.account__form`, `.account__button`

The signed-in name, Preferences and Sign out; or Sign in. Text links, lowest
prominence. `.account__button` is a `.button--link` inside a POST form.

### `.menu`, `.menu__summary`, `.menu__panel`

The navigation disclosure below the sidebar breakpoint. A native `<details>` with a
`≡` summary and a panel; the panel is the only shadowed surface besides the info
panel. Hidden at ≥80rem.

### `.nav-tree`, `.nav-tree__heading`, `.nav-tree__list`, `.nav-tree__link`

The site's persistent destinations. One partial is rendered twice: into `.site-sidebar`
at ≥80rem and into `.menu__panel` below it. Links are text, not icons. The current
destination is `aria-current="page"` (ink, 600), never colour alone.

```html
<nav class="nav-tree" aria-label="Site">
  <p class="nav-tree__heading">Navigate</p>
  <ul class="nav-tree__list">
    <li><a class="nav-tree__link" href="/recent-changes/">Recent changes</a></li>
    <li><a class="nav-tree__link" aria-current="page" href="/watchlist/">Watchlist</a></li>
  </ul>
</nav>
```

### `.site-sidebar`

The sticky desktop navigation column (12.5rem) at ≥80rem. Hidden below that; the menu
takes over.

## Reading surface

### `.running-head`, `.running-head__pair`

The page's colophon above the title: labelled pairs (last edited, editor, revisions)
divided by hairlines, tabular numerals. A `<dl>` with one `div` per pair.

```html
<dl class="running-head">
  <div class="running-head__pair"><dt>Last edited</dt><dd>6 Dec 2026</dd></div>
  <div class="running-head__pair"><dt>Revisions</dt><dd>128</dd></div>
</dl>
```

### `.doc-head`, `.doc-title`, `.doc-subtitle`, `.doc-actions`, `.doc-actions__form`

The title block. `.doc-title` is the largest type on the page, once. `.doc-subtitle`
exists only for a state or scope the title cannot carry (a page state, revision range,
privacy consequence); it is not a place to restate the title. `.doc-actions` is the
action row immediately under the title; `.doc-actions__form` is a `display: contents`
wrapper so a POST form's button aligns with the links.

### `.outline`, `.outline__heading`, `.outline__list`, `.outline__link`, `.outline__item--h3`

The section index in the right margin at ≥72rem, generated from real `h2`/`h3`
headings. The current section is `aria-current="true"` (ink, weight, left rule). `h3`
items are indented and smaller. Sticky, with a top offset below the header.

### `.outline-disclosure`

The same outline as a native `<details>` above the article below 72rem. Hidden at
≥72rem. No script is required to open it.

### `.prose`

Article text: Literata, `--text-body`, `--lh-prose`, 68ch, `text-wrap: pretty`.
Descendant rules cover headings, lists, blockquotes, figures, tables, code and links.
Images are square-cornered content, not controls. Tables use tabular numerals and
hairline row rules. Do not put cards or badges around paragraphs.

### `.doc-foot`, `.doc-foot__label`, `.doc-foot__links`

The colophon after the text: which revision this is, a permanent link, page
information. A top hairline separates it from the article.

## Lists, tables and trees

### `.list`, `.list__item`, `.list__item--stacked`, `.list__title`, `.list__meta`, `.list__note`

Hairline-separated rows of equal things (pages, categories, search hits). A row is not
a card. `--stacked` drops the trailing meta column to one column. `.list__note` spans
the row for a qualification.

```html
<ul class="list">
  <li class="list__item">
    <a class="list__title" href="/wiki/Kassel">Kassel</a>
    <span class="list__meta">128 revisions</span>
  </li>
</ul>
```

### `.table-wrap`, `.table`

Tabular facts (history, recent changes, special listings). `.table-wrap` owns
horizontal overflow; `.table` uses tabular numerals. Use `th scope="col"`/`row`.
`.is-numeric` aligns a cell end; `.is-nowrap` prevents a date or count from wrapping.
Row hover uses `--row-hover`.

### `.tree`

A nested `<ul>` for category trees, with a left rule per level. Recursive; keep the
markup a real list so screen readers get the hierarchy.

### `.listing`, `.listing__item`, `.listing__description`, `.special-header`

The special-page index and report lists: a term, a link and a one-line scope
description. `.special-header` aligns a title and its action on one baseline.

### `.special-breadcrumb`

The link back to the special index on every special page except the index itself. It is
navigation, not an eyebrow, and is omitted where it would duplicate the title.

### `.rc-filters`, `.rc-filters__primary`, `.rc-filters__footer`, `.rc-filters__more`, `.filter-group`, `.rc-filters__actions`

The recent-changes filter bar. Days, rows, namespace and user sit in an auto-fit grid;
the advanced hide filters live in a native disclosure; Apply and Clear sit at the end.
The summary is a quiet bordered control with a rotating triangle, and an active-filter
count appears as a chip. The form keeps one filled action rule: Apply is quiet because
reading, not filtering, is the page's job.

### `.rc-table`, `.rc-time`, `.rc-links`, `.rc-page`, `.rc-badges`, `.rc-summary`

The recent-changes table: time (revision link plus diff/history), page title and state
chips, signed bytes, editor and summary. Timestamps use `Y-m-d H:i` so columns scan
without month-name translation, and chips use words (`new`, `minor`, `bot`,
`unpatrolled`), never `m`/`b`/`!`.

### `.columns`

A two-column grid for short, scannable groups (special-page indexes and similar).
Collapses to one column at ≤40rem.

## Feedback

### `.chip`, `.chip--attention`, `.chip--danger`, `.chip--success`

An inline, word-carrying state marker (minor, bot, suppressed, locked, conflict). Never
colour alone: the word is the signal. 4px radius, 12px type, no icon.

### `.notice`, `.notice--attention`, `.notice--danger`, `.notice--success`, `.notice__title`

A consequence stated before it happens: old revision, edit conflict, closed
registration, email disabled. A 3px semantic leading rule, a surface background, a
title when the notice needs one. `role="status"` for information; `role="alert"` for
an error the reader must act on. Notices keep their solid rule; the tinted border
tokens are for chips and buttons only.

### `.empty`, `.empty__title`, `.empty__actions`

Emptiness as information: a title naming the situation and the next action. Not an
apology, not a paragraph describing emptiness. Actions sit in `.empty__actions`.

### `.pager`, `.pager__position`, `.pager__links`

Below a list: the position and two labelled directions. Revisions say "newer/older";
search and listings say "previous/next". No infinite scroll.

## Forms and actions

### `.form`, `.field`, `.field__label-row`, `.field__label`, `.field__hint`, `.field__error`, `.errorlist`

One column, labels above fields, hints below, actions in a rule-separated bar.
`.field__label-row` puts a label and an info disclosure on one baseline. `.errorlist`
is Django's error list; it renders in `--danger` and the surrounding field gets the
danger border through `.field:has(.errorlist)`. Do not hide an error behind a tooltip
or replace a label with a placeholder.

### `.input`, `.select`, `.textarea`, `.textarea--source`, `.input--error`

The write path. Inputs are 40px tall, use `--surface`, and take the link-coloured
border on focus and the danger border on error. `.textarea--source` is the markup
editor: monospace, `--editor-min-h`, resizable, tab-size 2. `.input--error` is the
explicit error variant; `[aria-invalid="true"]` does the same.

### `.form-actions`, `.form-actions__spacer`

The action bar at the end of a form: a top hairline, buttons, optional spacer to push
a secondary action right.

### `.checkbox`

A checkbox and its label on one baseline, 13px UI text, muted ink. The native control
keeps its keyboard behaviour and the global focus ring.

### `.choice-grid`, `.choice`, `.choice__title`, `.choice__description`

A checkable set of options, used by `Special:UserRights` for groups. An auto-fit grid
of bordered labels; each label holds a checkbox, a title and a one-line description.
The selected option gets the link border; the checkbox itself carries the state, so
colour is never the only channel.

### `.filter`, `.filter__input`

A GET filter bar: one growing control and the action that applies it. `.filter .field`
is the flex item that grows; `.filter__input` carries the full input token set, so a
bare filter input is still a control. New filters use this; the existing
recent-changes/watchlist/special forms keep their legacy layout.

```html
<form class="filter" method="get">
  <div class="field">
    <label for="namespace-filter">Namespace</label>
    <select class="input filter__input" id="namespace-filter" name="namespace">…</select>
  </div>
  <button class="button" type="submit">Filter</button>
</form>
```

### `.inline-form`

A small inline form for a row-level action (lock, release, watch). Uses
`inline-flex` so it sits inside a paragraph's metadata without becoming a block.

### `.button`, `.button--primary`, `.button--quiet`, `.button--danger`, `.button--link`, `[aria-current="page"]`

| Class | Use |
| --- | --- |
| `.button` | Quiet default: transparent until hover, ink text, 36px. |
| `.button--primary` | The form's one filled action. Ink background, paper text, 40px. |
| `.button--quiet` | A bordered but unfilled action; secondary submits. |
| `.button--danger` | Dangerous actions: danger ink, tinted border, danger wash on hover. |
| `.button--link` | A text action inside a sentence or the account slot; underlined, 36px. |
| `.button[aria-current="page"]` | The selected tab/view: surface background, rule border, ink, 600. Not filled. |

One filled action per form. A page with several independent forms may show one per
form, but only the page's primary action reads as the next step; repeated row-level
saves of the same action may stay filled.

Disabled buttons use `:disabled` or `aria-disabled="true"` (0.55 opacity,
`not-allowed`); the pressed state uses `--surface-sunken`.

## Review and preferences

### `.paragraph`, `.paragraph__summary`, `.paragraph__index`, `.paragraph__preview`, `.paragraph__body`, `.paragraph__text`, `.paragraph__meta`, `.paragraph__forms`

A `<details>` per paragraph on `/paragraphs/{title}`. The summary carries the index
and a one-line preview; open it to get the text, metadata, lock control and edit
forms. The first line is the summary, not a generated heading. `.paragraph__meta`
holds lock state and timestamps in 12px UI text.

### `.tabs`, `.preference-panel`

A horizontal row of links for preference sections or views. The current tab uses
`aria-current="page"` and the quiet selected style, not `button--primary`; the form
below owns the filled Save button. `.preference-panel` is one section of settings.

## Special content

### `.facts`

A two-column `<dl>` of term/definition metadata, collapsing to one column at ≤32rem.
Tabular numerals, `overflow-wrap: anywhere` for long values, muted terms.

### `.diff`, `.diff__line`, `.diff__text`, `.diff__line--add`, `.diff__line--del`, `.diff__line--hunk`, `.diff__line--meta`

A unified diff in monospace. Additions use the success wash, deletions the danger wash,
hunks the sunken surface. Signs stay in the text, so a copied diff is still a diff.
Lines wrap with `overflow-wrap: anywhere`.

### `.section`, `.section__title`, `.section__lede`

A titled block on app pages and special pages. `.section__title` is Literata 600 with
a hairline underneath. `.section__lede` remains only when it defines scope or a
consequence; it is not a default subtitle.

### `.info`, `.info__trigger`, `.info__glyph`, `.info__panel`, `.info--standalone`

A native `<details>` disclosure for optional detail. The trigger is a 24px circle with
an `i` glyph (36px with `--standalone`); the panel is a small shadowed surface below
it. The visually hidden "More information" is the accessible name. Use it for optional
format detail, never for a label, error or danger warning. Partial:
`apps/webui/templates/webui/_info.html`, context variable `info_text`.

## Utilities

These are in `@layer utilities` and carry no component meaning.

| Class | Effect |
| --- | --- |
| `.visually-hidden` | Removes from layout while keeping it available to assistive technology. |
| `.muted` | `--ink-2`. |
| `.faint` | `--ink-3`. |
| `.measure` | Caps width at `--measure`. |
| `.stack` | A grid with `--s4` gaps. |
| `.nowrap` | `white-space: nowrap`. |
| `.is-positive` / `.is-negative` | Success/danger ink for a byte delta. |
| `.is-watched` | 600 weight for a watched page. |

## Microcopy

- A label when the label suffices. Do not add a hint that repeats it.
- Optional detail goes behind `.info`; always-visible helper paragraphs accumulate.
- Never hide a form label, an accessible name, an error message, or a warning about a
  dangerous or irreversible action.
- After removing a sentence, apply the first-time-user test: the next click and its
  consequence must still be clear.
