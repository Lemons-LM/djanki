# Components

The interface's vocabulary: what each class is for, the markup it expects, and the
states it must support. Tokens are in [tokens.md](tokens.md); accessibility rules are
in [accessibility.md](accessibility.md); the rationale for each component is in
[index.md](index.md).

Naming is `block__element--modifier`. A state that is not a variant of the component
is an `is-*` class (`.is-positive`, `.is-watched`, `.is-removed`) or an ARIA attribute
(`aria-current`, `aria-pressed`, `aria-expanded`, `aria-invalid`, `disabled`). Do not
invent a new component when a modifier explains the difference.

## Layout shell

### `.skip-link`

The first focusable element; moves into view on focus. Targets `#content`.

```html
<a class="skip-link" href="#content">Skip to content</a>
```

### `.app-header`, `.app-header__inner`, `.app-header__actions`

A sticky, opaque bar at `--header-h`. It holds the brand, the global search, and the
actions (create, theme, account, drawer). At ≤48rem the inner row wraps and the search
takes a full second row.

### `.app-body`, `.main`, `.site-sidebar`

`.app-body` is the two-column grid: a 14rem sidebar and the content. The sidebar is
sticky and scrolls independently. Below 64rem it is hidden and the drawer takes over.
`.main` owns the page rhythm and the `#content` fragment target.

### `.site-footer`, `.site-footer__inner`, `.lang-switch`

The footer uses three groups: the licence, the site links, and the language form. The
form posts to `{% url 'set_language' %}` with a hidden `next`; the select is labelled
and has an explicit Apply button for no-JavaScript readers.

## Navigation and chrome

### `.brand`, `.brand__mark`, `.brand__name`

The wordmark plus a filled square mark. Returns to `/`, which redirects to the main
page. The name is hidden below 48rem; the mark keeps an accessible name.

### `.search`, `.search__icon`, `.search__input`, `.search__submit`

A pill-shaped GET form to `/search/`. The icon sits inside the field; the submit is a
filled pill with the word "Search" on wide screens and an icon below 48rem. `/` focuses
the field when pressed outside another control.

### `.icon-button`, `.theme-toggle`

A square, borderless control for a single action with an accessible name. The theme
button swaps sun/moon icons from the sprite; `djanki.js` writes `data-theme` on `<html>`
and remembers the choice in `localStorage("djanki-theme")`.

### `.user-menu`, `.user-menu__summary`, `.user-menu__panel`, `.avatar`

A native `<details>` account menu. The summary shows an initial, the username on wide
screens and a chevron. The panel holds contributions, watchlist, preferences and the
POST-only sign-out form. `djanki.js` closes it on outside click and Escape.

### `.nav-drawer`, `.nav-drawer__panel`

The mobile navigation. It is a `<details>` so it opens without JavaScript; the panel is
a fixed sheet under the header, with a scrim drawn by the `[open]::before` pseudo
element. Links close the drawer when script is available.

### `.site-nav`, `.site-nav__group`, `.site-nav__heading`, `.site-nav__list`, `.site-nav__link`

The single navigation tree, rendered twice (sidebar and drawer). Groups are Explore,
Contribute, Mine and Tools. Links carry a sprite icon and a word; the active link uses
`aria-current="page"` and the brand wash.

## Reading surface

### `.doc`, `.doc--outlined`, `.doc--has-outline`, `.doc-margin`

The reading grid. `--outlined` reserves a 14rem margin column at ≥75rem;
`doc--has-outline` is added by script once three headings exist. Below the breakpoint
the margin is hidden and the outline moves into `.outline-disclosure`.

### `.doc-head`, `.doc-title`, `.doc-subtitle`, `.running-head`, `.running-head__pair`

The title and its provenance. The running head is a set of labelled pairs (last edit,
author, revision count) above or below the title, never a middle-dot string.

### `.page-tabs`, `.page-tabs__link`, `.page-tabs__label`

The wiki action row: Read is current on a page, Edit and History beside it, then a
trailing group for Watch and More. On phones the row scrolls horizontally and secondary
labels collapse to icons (`.page-tabs__label` is hidden); every link keeps an
accessible name through its visible word or `aria-label`.

### `.action-menu`, `.action-menu__summary`, `.action-menu__panel`, `.action-menu__item`

A `<details>` "More" menu for Properties, Move, Paragraph review and Page information.
The panel is right-aligned, closes on outside click/Escape, and each item carries an
icon plus a word.

### `.outline`, `.outline__heading`, `.outline__list`, `.outline__link`

The section index. `djanki.js` gives headings stable ids, fills every
`[data-outline-list]`, and marks the section at the reading position with
`aria-current="true"`. `h3` entries indent.

### `.prose`

The reading measure: 72ch, Literata, 17px/1.72. Covers headings, lists, quotes,
figures, tables, code and images. Never wrap prose in a card.

### `.doc-foot`, `.doc-foot__label`, `.doc-foot__links`

The colophon: revision number, permanent link, history, page information.

## Cards, lists and tables

### `.card`, `.card__header`, `.card__title`, `.card__body`, `.card__footer`

One card per task: a form, a table, a facts list, a section of an editor. Headers use
the UI face; bodies own the padding; footers hold actions with a tinted background.

### `.list`, `.list__item`, `.list__title`, `.list__note`, `.list--padded`

Homogeneous rows inside one card. Stacked variants put a snippet under a title.

### `.table-card`, `.table-wrap`, `.table`, `.table--responsive`

Tables live in a rounded card with a sticky header and row hover. `--responsive` turns
each row into a card below 48rem; every cell needs `data-label` so the label is
visible without the header.

### `.toolbar`, `.toolbar__row`, `.toolbar__grow`, `.toolbar__actions`, `.toolbar__footer`

A filter bar for list pages: fields in a wrapping row, a growing group for checkboxes,
and actions at the trailing edge. `.rc-filters` is the recent-changes variant with a
`More filters` disclosure and active-filter count.

### `.filter`, `.filter__input`

A one-field GET search bar (search, contributions, page info, user rights, messages).
It is a two-column grid: growing field plus primary button.

### `.special-grid`, `.special-item`, `.special-item__link`, `.special-item__description`

The special-page index: cards per listing, grouped by section. The card is the unit
because each listing is a distinct destination, not a row in a sequence.

### `.listing`, `.listing__item`, `.listing__description`

The older inline list used inside a special page (site assets, tools). Prefer
`.special-grid` for indexes and `.list` for homogeneous rows.

### `.tree`

Nested category membership, with a hairline guide per level.

## Feedback

### `.chip`, `.chip--attention`, `.chip--danger`, `.chip--success`, `.chip--brand`

A word-shaped state marker (minor, bot, new, unpatrolled, locked). Always carries text;
colour is reinforcement.

### `.notice`, `.notice--attention`, `.notice--danger`, `.notice--success`, `.notice__icon`, `.notice__text`, `.notice__title`

A consequence or result. The leading 4px rule and the icon both use the semantic
colour. Flash messages use the same component inside `.notices`.

### `.empty`, `.empty__title`, `.empty__actions`

A dashed card that names the empty situation and offers the next action. Never a bare
blank region.

### `.pager`, `.pager__position`, `.pager__links`

Position plus labelled directions. Revision lists say Newer/Older; result pages say
Previous/Next.

### `.stat-grid`, `.stat`, `.stat__value`, `.stat__label`

Scannable counts on statistics, preferences and contributions. Values use the prose
face and tabular numerals.

## Forms and actions

### `.form`, `.form-card`, `.form-grid`

`.form` is a vertical rhythm of fields. `.form-card` is a card with standard padding.
`.form-grid` is two columns for genuinely paired fields; `.field--wide` spans both.
Below 48rem it collapses to one column.

### `.field`, `.field__label`, `.field__label-row`, `.field__hint`, `.field__error`, `.errorlist`

Labels above controls, hints below, errors in the danger colour. `field__label-row`
keeps a label and an info disclosure aligned.

### `.input`, `.select`, `.textarea`, `.textarea--source`

Shared control surface: 40px minimum height, 6px radius, brand focus ring. Source
text uses the mono face and stays resizable.

### `.checkbox`, `.field--checkbox`, `.choice-grid`, `.choice`

A checkbox with a word. `.choice` is a larger checkable card with a title and a
one-line scope; the checked state uses the brand wash.

### `.button`, `.button--primary`, `.button--quiet`, `.button--danger`, `.button--link`, `.button--small`

One filled primary action per task. Quiet buttons carry secondary actions; danger is
reserved for irreversible state; link buttons are inline actions inside prose or table
rows. Every button can hold an icon before its word.

### `.inline-form`

A row-level form (patrol, lock, apply) that must sit beside text without breaking the
line.

## Editor

### `.editor-layout`, `.editor-main`, `.editor-aside`

A two-column editor: the writing surface plus a publishing card. The aside is sticky
on desktop and follows the editor on phones.

### `.editor-tabs`, `.editor-tabs__link`

Content / Properties, and Read/History on paragraph review. Current link uses
`aria-current="page"` and the brand rule.

### `.editor-card`, `.editor-toolbar`, `.editor-toolbar__button`, `.editor-toolbar__modes`, `.editor-toolbar__mode`

A bordered writing card. The toolbar inserts Markdown syntax (bold, italic, link,
code, heading, list, quote) through `data-md` commands; the mode switch toggles
Write/Preview with `aria-pressed`.

### `.editor-surface`, `.editor-preview`, `.editor-status`

`data-mode="write|preview"` on `.editor-surface` shows either the textarea or the
server-rendered preview. The status row shows the shortcut hint and a live character
count.

### `.publish-card`, `.editor-help`

Publishing is a card with the summary, minor flag, publish/cancel and revision number.
Formatting help is a `<details>` list of the syntax the toolbar inserts.

### `.property-rows`, `.property-row`, `.property-row__remove`

Rows for categories, aliases and infobox entries. The hidden checkbox preserves the
server contract; the visible button toggles it and adds `.is-removed` plus an
`aria-pressed` state.

### `.dropzone`

A labelled file picker and drag target. `djanki.js` fills `[data-file-name]` and adds
`.is-dragging` while a file is over it; without script the native input still works.

## Review and special content

### `.paragraph*`

Per-paragraph `<details>` on `/paragraphs/{title}`: index, preview, lock state,
source text, metadata, lock forms and edit forms.

### `.facts`, `.diff*`, `.section*`, `.info*`

`facts` is a term/definition grid. `diff` is a monospace card with semantic line
washes. `section` is the utility-page heading/lede pair. `info` is the only
information-only disclosure (an `i` trigger with a popover).

## Utilities

`.visually-hidden`, `.muted`, `.faint`, `.measure`, `.stack`, `.nowrap`, `.wrap`,
`.spread`, `.flow`, `.is-positive`, `.is-negative`, `.is-watched`,
`.is-removed`. Prefer a component state when one exists.

## Microcopy

Label when the label suffices. Use a hint for a consequence the reader cannot infer,
and the info disclosure for optional detail. Never hide labels, accessible names,
errors or the consequence of a destructive action. Empty states say what is missing
and offer the action that fixes it.
