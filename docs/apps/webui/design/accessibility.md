# Accessibility

The target is WCAG 2.2 AA for the reading and writing paths, checked against the
tokens in [tokens.md](tokens.md). Accessibility is a product requirement, not a
finishing pass; clean copy never justifies removing a label, an accessible name, an
error message, or a warning about a dangerous action.

## Contrast

Every text role is measured against every surface it can appear on: `--paper`,
`--surface`, `--surface-2`, `--surface-3`, and the attention, danger and success washes. All
values below are WCAG contrast ratios; the floor for normal text is 4.5:1 and for large
text 3:1.

### Light

| Role | Paper | Surface | Sunken | Attention wash | Danger wash | Success wash |
| --- | --- | --- | --- | --- | --- | --- |
| `--ink` | 15.42 | 16.40 | 14.33 | 14.53 | 14.22 | 14.57 |
| `--ink-2` | 6.30 | 6.70 | 5.86 | 5.94 | 5.81 | 5.95 |
| `--ink-3` | 5.11 | 5.43 | 4.75 | 4.81 | 4.71 | 4.83 |
| `--link` | 9.13 | 9.72 | 8.49 | 8.61 | 8.42 | 8.63 |
| `--link-visited` | 8.04 | 8.55 | 7.47 | 7.58 | 7.41 | 7.59 |
| `--attention` | 5.72 | 6.08 | 5.32 | 5.39 | 5.28 | 5.40 |
| `--danger` | 7.50 | 7.97 | 6.97 | 7.06 | 6.91 | 7.08 |
| `--success` | 5.82 | 6.19 | 5.41 | 5.49 | 5.37 | 5.50 |

### Dark

| Role | Paper | Surface | Sunken | Attention wash | Danger wash | Success wash |
| --- | --- | --- | --- | --- | --- | --- |
| `--ink` | 14.85 | 13.74 | 15.36 | 12.68 | 13.56 | 13.12 |
| `--ink-2` | 8.12 | 7.51 | 8.40 | 6.93 | 7.41 | 7.17 |
| `--ink-3` | 5.62 | 5.20 | 5.81 | 4.80 | 5.13 | 4.96 |
| `--link` | 9.52 | 8.81 | 9.85 | 8.13 | 8.69 | 8.41 |
| `--link-visited` | 8.65 | 8.00 | 8.94 | 7.38 | 7.89 | 7.64 |
| `--attention` | 8.62 | 7.97 | 8.91 | 7.35 | 7.86 | 7.61 |
| `--danger` | 7.56 | 6.99 | 7.81 | 6.45 | 6.90 | 6.68 |
| `--success` | 8.96 | 8.29 | 9.27 | 7.65 | 8.18 | 7.92 |

The lowest cells are `--ink-3` on the danger wash in light (4.71) and on the attention
wash in dark (4.80); both clear AA. Rules (`--rule`, `--rule-2`) are structural lines,
not text, and are not claimed to meet a text ratio. Focus uses `--link` and a 2px
outline, so it never depends on colour alone.

## Focus

- `:focus-visible` draws `2px solid var(--link)` with a 2px offset on every focusable
  element. The outline follows the element's own radius; no rule mutates geometry.
- Interactive controls are focusable in DOM order: skip link, header search, account
  actions, navigation, page actions, content, footer.
- The skip link is the first focusable element and moves into view on focus. It targets
  `#content`.
- The History API client moves focus to the new heading after a client-side
  navigation and announces the document title through the live region; `popstate`
  does the same without pushing a URL. The heading is marked `data-focus-target` and
  does not draw a focus ring: it is not an interactive control. Interactive
  focusables keep their ring.

## Keyboard and semantics

- Every action is a `<button>` or a link with a name; there are no click-only `div`s.
- The menu, outline on narrow screens, paragraph review and info disclosure use native
  `<details>`/`<summary>`, so Enter/Space, focus and screen-reader semantics come from
  the platform.
- Tables use `<th scope>` for rows and columns; revision facts are real table cells,
  not visually arranged spans.
- Form fields keep a visible `<label>`; hints and errors are adjacent text, not
  placeholder-only instructions.
- `aria-current="page"` marks the active preference tab and the current navigation
  entry. It changes the state's meaning, not only its colour.

## Live regions and feedback

`base.html` renders a visually hidden `role="status" aria-live="polite"` region. The
History API client writes the new document title into it. Form outcomes and notices
use `role="status"` or `role="alert"` according to urgency. Empty states are ordinary
content, not announcements.

## Hit targets

| Target | Minimum |
| --- | --- |
| Buttons, inputs, selects, textareas, menu summaries, language controls | 40px (`--control-h`) |
| Primary buttons and text inputs | 40px (`--control-h-lg`) |
| Inline text links, navigation-tree links, outline links | 24px (WCAG 2.5.8 inline exception) |
| Info disclosure, standalone | 36px (`.info--standalone`) |
| Info disclosure, inline beside a label | 24px |

Links inside a sentence are exempt from the 40px floor because enlarging them would
break the line; they still clear the 24px minimum where the platform measures it.

## Forms and errors

- The error message is text (`.errorlist`) inside the field, in `--danger`.
- Django renders the error list but does not add `aria-invalid`; the stylesheet also
  styles `.field:has(.errorlist)` so the control's border turns to `--danger` when an
  error is present.
- `[aria-invalid="true"]` and `.input--error` remain the component contract for markup
  that supplies them (for example, an API-driven form).
- `disabled` is a documented state and a CSS contract; no current template emits it.
  Disabled controls use the sunken surface, tertiary ink and a `not-allowed` cursor.
- Do not hide an error behind a tooltip, and do not replace a visible label with a
  placeholder.

## Motion

The only motion is a 120ms colour/border transition and the skip link sliding into
view. `prefers-reduced-motion: reduce` sets animation and transition durations to
0.01ms and disables smooth scrolling. There is no page-load animation and no
scroll-triggered reveal.

## Colour independence

Every state that uses colour also carries a word or a shape: chips say "minor", "bot",
"suppressed", "locked", "conflict"; notices have a heading; diff lines keep their `+`,
`-` and space signs; the outline's current section changes weight and rule, not only
colour; links are underlined in prose. Colour is an accent, never the only channel.

## The info disclosure

`apps/webui/templates/webui/_info.html` is the one icon in the interface:

- `<summary>` is focusable and toggles with Enter/Space and touch.
- The trigger carries a visually hidden "More information" name; the glyph is
  `aria-hidden`.
- The panel is not hover-only, so WCAG 1.4.13's dismissible/hoverable requirements do
  not apply; the reader opens and closes it like any disclosure.
- The panel sits in the DOM immediately after the trigger, so a screen reader reaches
  its text when it is open.
- It is used for optional detail, never for a label, an error, or a danger warning.

## Dark mode and print

Dark mode follows the OS. Contrast is measured in both schemes; components contain no
dark-specific rules. Print uses white paper, black ink and underlined links, hides
chrome and the outline, and sets body text to 11pt. The print path is checked as part
of the system, not treated as a separate product.

## Copy and accessibility

Removing explanation must not remove access:

- every field keeps a visible label or an accessible name;
- every icon-only affordance keeps a visually hidden name;
- errors stay as text next to the field;
- delete, suppress, block, protect, move/swap and email-address changes keep a visible
  consequence statement;
- empty states keep the next action.

When a sentence is removed, the first-time-user test still applies: a new reader can
tell where to click next and what will happen.
