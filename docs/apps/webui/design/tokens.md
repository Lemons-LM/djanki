# Design tokens

Every value the interface is allowed to use. Tokens live in `@layer tokens` at the top
of `apps/webui/static/webui/djanki.css`; a component that needs a colour, size,
duration or stacking order reaches for one of these instead of inventing a value.

Light values are declared on `:root`. Dark mode redefines **roles only** under
`prefers-color-scheme: dark`, so a component never needs a dark branch. `color-mix()`
borders resolve per mode on their own. Print redefines the paper/ink/rule roles and
hides chrome; it does not add component rules.

## Colour

### Surfaces and text

| Token | Light | Dark | Role |
| --- | --- | --- | --- |
| `--paper` | `#f4f4ee` | `#141613` | Page background. A pale sage-grey stock, deliberately not cream. |
| `--surface` | `#fbfbf6` | `#1b1e1a` | Inputs, panels, menu, info panel. One step up from paper. |
| `--surface-sunken` | `#ecece4` | `#101210` | Code, diff hunks, table hover, disabled fields. |
| `--ink` | `#1a1d19` | `#e7e9e1` | Body text and headings. Green-black, not neutral black. |
| `--ink-2` | `#565b54` | `#a9afa6` | Secondary text: subtitles, labels, notices. |
| `--ink-3` | `#636961` | `#8a9188` | Tertiary: column headers, timestamps, hints. AA on every surface. |
| `--rule` | `#dddfd5` | `#2c302b` | Hairlines between rows and sections. |
| `--rule-2` | `#c7cabe` | `#3b4039` | Stronger rules: input borders, table headers, panel borders. |
| `--selection` | `#d8dfe8` | `#2f3a4a` | Text selection. |
| `--row-hover` | `color-mix(in srgb, var(--ink) 3%, transparent)` | same | Table row hover. |

### Interactive and semantic

| Token | Light | Dark | Role |
| --- | --- | --- | --- |
| `--link` | `#22407a` | `#a6bbf0` | Links and the focus ring. Indigo, because a wiki link is a reference, not a brand. |
| `--link-visited` | `#5a3e72` | `#c2a9da` | Visited links. |
| `--link-hover` | `#14284f` | `#cdd9f8` | Hovered links. |
| `--attention` | `#8a5310` | `#dea95e` | Locks, pending proposals, old revisions, warnings. |
| `--attention-wash` | `#f6ecda` | `#2a2318` | Background for attention chips and notices. |
| `--attention-border` | `color-mix(in srgb, var(--attention) 45%, transparent)` | same | Attention chip/button border. Notices keep a solid leading rule. |
| `--danger` | `#8b2f2a` | `#e4918b` | Conflicts, deletions, missing pages, errors. |
| `--danger-wash` | `#f8e7e4` | `#2b1a19` | Background for danger chips, notices and deleted diff lines. |
| `--danger-border` | `color-mix(in srgb, var(--danger) 40%, transparent)` | same | Danger chip/button border. |
| `--success` | `#2c6a4a` | `#86c3a2` | Clean merges, diff additions, confirmations. |
| `--success-wash` | `#e5f0e9` | `#17241d` | Background for success chips and notices. |
| `--success-border` | `color-mix(in srgb, var(--success) 40%, transparent)` | same | Success chip/button border. |

### Measured contrast

Ratios are against the surfaces that role is actually used on: `--paper`, `--surface`,
`--surface-sunken`, and the three washes. All text roles clear WCAG AA (4.5:1) on
every one of them, in both schemes. The full matrix is in
[accessibility.md](accessibility.md).

| Role | Light range | Dark range |
| --- | --- | --- |
| `--ink` | 14.22–16.40 | 12.68–15.36 |
| `--ink-2` | 5.81–6.70 | 6.93–8.40 |
| `--ink-3` | 4.71–5.43 | 4.80–5.81 |
| `--link` | 8.42–9.72 | 8.13–9.85 |
| `--link-visited` | 7.41–8.55 | 7.38–8.94 |
| `--attention` | 5.28–6.08 | 7.35–8.91 |
| `--danger` | 6.91–7.97 | 6.45–7.81 |
| `--success` | 5.37–6.19 | 7.65–9.27 |

Rules are structural, not text: they are drawn at 1px and are not required to meet a
text ratio. Focus is carried by `--link` and the 2px outline, not by colour alone.

## Type

Two scales, deliberately separate. The UI/display scale sizes chrome and titles; the
prose scale sizes headings inside article text. Do not use one for the other.

| Token | Size | Role |
| --- | --- | --- |
| `--text-xs` | `0.75rem` (12px) | Labels, timestamps, chips, table headers. Nothing is set below this. |
| `--text-sm` | `0.8125rem` (13px) | UI text, table cells, metadata. |
| `--text-ui` | `0.9375rem` (15px) | Default body/UI size. |
| `--text-body` | `1.125rem` (18px) | Prose. |
| `--text-h3` | `1.25rem` (20px) | Section titles in app pages. |
| `--text-h2` | `1.5rem` (24px) | Page-level secondary headings. |
| `--text-h1` | `clamp(1.875rem, 1.45rem + 1.7vw, 2.375rem)` | Page title. Fluid between 30px and 38px. |
| `--prose-h1` | `1.5rem` | `h1` inside article prose. |
| `--prose-h2` | `1.35rem` | `h2` inside article prose. |
| `--prose-h3` | `1.15rem` | `h3` inside article prose. |
| `--prose-h4` | `1rem` | `h4`–`h6` inside article prose. |

| Token | Value | Role |
| --- | --- | --- |
| `--lh-prose` | `1.72` | Prose leading. A serif at a 68ch measure needs the room. |
| `--lh-ui` | `1.5` | UI leading. |
| `--lh-tight` | `1.2` | Display headings. |
| `--measure` | `68ch` | Reading measure. Less than 80 characters, per typographic guidance. |
| `--frame` | `76rem` | Maximum page frame. |

Families:

| Token | Stack | Role |
| --- | --- | --- |
| `--font-prose` | `Literata`, `Songti SC`, `Source Han Serif SC`, `Noto Serif SC`, `Iowan Old Style`, Palatino, Georgia, serif | Article text and titles. Literata is self-hosted (OFL, latin + latin-ext). |
| `--font-ui` | `Schibsted Grotesk`, `PingFang SC`, `Hiragino Sans GB`, `Source Han Sans SC`, `Noto Sans SC`, `-apple-system`, `Segoe UI`, sans-serif | Chrome, forms, tables. Self-hosted (OFL). |
| `--font-mono` | `ui-monospace`, `SF Mono`, `JetBrains Mono`, Menlo, Consolas, monospace | Source editor, diff, checksums. |

Chinese text falls through to a CJK stack that matches the role: a serif CJK face next
to a serif Latin one, a sans CJK face next to Schibsted. CJK faces are system fonts,
not self-hosted; a full subset would dwarf the page. Numerals in tables, counts and
timestamps use `font-variant-numeric: tabular-nums` so columns line up.

## Space

A 4px scale, with a 2px step for dense lists and hairline separations.

| Token | Value | Use |
| --- | --- | --- |
| `--s0` | `0.125rem` (2px) | Navigation-tree gaps, outline gaps, dense list rhythm. |
| `--s1` | `0.25rem` | Tight inline gaps. |
| `--s2` | `0.5rem` | Control gaps, running-head padding. |
| `--s3` | `0.75rem` | Cell padding, form gaps. |
| `--s4` | `1rem` | Standard block spacing. |
| `--s5` | `1.5rem` | Section spacing. |
| `--s6` | `2rem` | Large section spacing. |
| `--s7` | `3rem` | Page-level separation. |
| `--s8` | `4.5rem` | Main bottom padding. |

## Controls, radii, containers

| Token | Value | Use |
| --- | --- | --- |
| `--control-h` | `2.25rem` (36px) | Floor for buttons, inputs, selects, menu summaries, language controls. |
| `--control-h-lg` | `2.5rem` (40px) | Primary buttons and inputs. |
| `--control-pad-y` / `--control-pad-x` | `0.4rem` / `0.9rem` | Default button geometry. |
| `--input-pad-y` / `--input-pad-x` | `0.5rem` / `0.65rem` | Input/select/textarea geometry. |
| `--r-control` | `4px` | Controls, inputs and chips. |
| `--r-panel` | `8px` | Menu panel, info panel. |
| `--header-h` | `3.5rem` (56px) | Sticky header height and sticky offsets. |
| `--sidebar` | `12.5rem` | Navigation column at ≥80rem. |
| `--margin-col` | `13.5rem` | Outline margin at ≥72rem. |
| `--margin-gap` | `2.5rem` | Gap between the reading column and the outline. |
| `--editor-min-h` | `24rem` | Source textarea working height. |
| `--shadow-panel` | `0 10px 24px rgb(0 0 0 / 8%)` | The menu and info panel's only shadow. |

The info disclosure's circular trigger is the one exception to the radius scale: a
circle is the form the glyph needs, not a third radius.

## Motion, focus, stacking

| Token | Value | Use |
| --- | --- | --- |
| `--duration` | `120ms` | The single interaction duration. |
| `--ease` | `cubic-bezier(0.2, 0, 0.2, 1)` | The single easing curve. |
| `--focus` | `2px solid var(--link)` | Focus outline. |
| `--focus-offset` | `2px` | Focus outline offset. |
| `--z-header` | `20` | Sticky header and info panel. |
| `--z-skip` | `100` | Skip link, above everything. |

There is no page-load animation and no scroll-triggered reveal. Only colour and border
change on interaction, plus the skip link entering view. `prefers-reduced-motion:
reduce` collapses durations.

## Dark mode

Dark mode follows `prefers-color-scheme`. There is no in-page toggle and no stored
preference. Only the colour roles above change; typography, spacing, radii, control
heights, motion and stacking are identical in both schemes. A component must never
contain a dark-mode branch of its own.

## Print

Print redefines `--paper` to white, `--ink` to black, `--ink-2` to `#333` and `--rule`
to `#ccc`. It hides the header, outline margin, outline disclosure, action row, pager
and skip link, and sets body/prose to 11pt. Links print black and underlined. A
reference work is meant to be printable; the print path is part of the system, not an
afterthought.
