# Contributing to the design system

The system is one stylesheet with cascade layers, a token block, and templates that
use them. A change is finished when the code, the reference pages and the tests agree.
This page is the checklist; the detailed references are [tokens.md](tokens.md) and
[components.md](components.md).

## Decide what kind of change it is

| The change is… | Put it in… |
| --- | --- |
| A colour, size, radius, duration, z-index or shadow that more than one component needs | A token in `@layer tokens`, documented in `tokens.md`. |
| A reusable piece of interface with its own markup and states | A component in `@layer components`, documented in `components.md`. |
| A one-off adjustment that carries no reusable meaning | A component rule or a utility; do not add a token. |
| A layout-only wrapper (frame, column, grid) | `@layer layout`. |
| A small helper used across components (hidden text, muted ink, numeric alignment) | `@layer utilities`. |
| Copy only | The template, following the copy checklist below. |

Do not add a token for a value used once, and do not hard-code a value a token already
covers. If a component needs a new semantic role (a fifth state, a new surface), add
the role to both schemes and document its contrast.

## Naming

- `block__element--modifier`, all lowercase, hyphenated: `.paragraph__summary`,
  `.button--primary`, `.list__item--stacked`.
- A state that is not a variant is `is-*`: `.is-positive`, `.is-watched`.
- Use ARIA for meaning, not only for styling: `aria-current="page"`,
  `aria-invalid="true"`, `disabled`. Style the attribute where the platform supplies
  it.
- No IDs for styling. IDs are for `aria-labelledby`, `for`/`id` pairing and
  `scroll-margin` targets.

## Layers

`@layer reset, tokens, base, layout, components, utilities;` is the order. A new rule
goes in the layer that owns its job; later layers win, so a component never needs
`!important` to beat a base element rule. Print overrides go in the existing print
block and change tokens, not components.

## Required states

Before a component is done, check every state it can be in:

- default, hover, `:focus-visible`, `:active`;
- `:disabled` / `[aria-disabled="true"]` where the component can be disabled;
- error (`[aria-invalid="true"]`, `.input--error`, or `.field:has(.errorlist)`);
- selected/current (`aria-current`) where it represents a view or destination;
- dark mode (the role tokens should make this automatic);
- `prefers-reduced-motion: reduce` for anything that animates;
- print for anything that appears in an article;
- narrow widths (48rem), the sidebar breakpoint (64rem) and the outline breakpoint (75rem) for anything in the page
  grid.

If a state is a contract rather than something the app currently emits (for example,
`disabled`), say so in the documentation instead of implying it is in use.

## Copy checklist

Default to removing text. A sentence stays only if it:

1. states a consequence or requirement the reader must know before acting;
2. is feedback about what just happened;
3. is a label, table header, action name, pagination direction, count or timestamp;
4. defines the scope of a table or listing in a way the title cannot.

Never remove a form label, an accessible name, an error message, or a warning about a
dangerous or irreversible action (delete, suppress, block, protect, move/swap,
permanent revision changes, email-address changes). Optional detail goes behind the
info disclosure (`webui/_info.html`), not into an always-visible helper paragraph.

After removing copy, apply the first-time-user test: on that screen, a new reader can
tell where to click next and what will happen. If not, keep the consequence statement.

## One filled action

One filled action per form. A page with several independent forms may show one per
form, but only the page's own primary action reads as the next step; secondary form
submits are `.button--quiet`. Repeated row-level saves of the same action may stay
filled because they are one action repeated, not competing actions. Selected tabs use
`aria-current="page"`, never `button--primary`.

## Documentation obligations

`docs/index.md` makes documentation mandatory. A change to the system updates:

- `tokens.md` for a new or changed token (value, both schemes, contrast, usage);
- `components.md` for a new component, class, state or skeleton;
- `accessibility.md` for a change to focus, contrast, hit targets, motion or an
  accessible pattern;
- this page for a change to the rules themselves;
- `index.md` if the rationale, layout or copy principle changes.

Also update the matching `docs/zh-Hans/apps/webui/design/` page. Keep token names,
class names, hex values and contrast numbers verbatim in translation.

## Tests and checks

The stylesheet has no unit-test harness; the existing suite is the regression gate.
Before committing a system change, run:

```bash
uv run pytest apps/webui -q
uv run python manage.py check
uv run python manage.py extract_interface_messages --check   # if {% ui %} keys changed
```

For a token change, re-run the contrast script and update the numbers in
`tokens.md` and `accessibility.md`. For a template copy change, run the message
extraction (without `--check`) so `apps/interface/contracts/messages.json` is
regenerated. For a link or file move, sweep `docs/apps`, `docs/routes` and
`docs/zh-Hans`.

## Review checklist

- The change uses tokens; no new raw colour, radius, height, duration or z-index.
- Every state above is covered or explicitly documented as a contract.
- Contrast is still ≥4.5:1 for every role/surface pair in both schemes.
- Hit targets: 36px controls, 40px primary/inputs, 24px inline links.
- No new helper copy; labels, names, errors and danger warnings remain.
- The component is documented with purpose, class API, skeleton and states.
- The zh-Hans mirror is updated for the same pages.
- The full suite and `manage.py check` pass.
- Nothing was added to `djanki.js`; the page still works without it.
- No cards, gradients, icon fonts or shadows outside `--shadow-panel`.

## Deprecating a class

Remove the rule, remove every template use, remove it from `components.md`, and note
the replacement in the commit message. Do not leave an alias behind unless a
MediaWiki-namespace site stylesheet may still reference it; if it might, document the
alias and the release that will remove it.
