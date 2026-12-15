# ui-kit

Themed controls for apps that use theme-kit. One folder, meant to be copied whole into another app:
a stylesheet of control classes, and React components for the controls a browser will not let CSS
restyle. A pilot in youtube-memoir; it moves into `Libraries/theme-kit` once the owner accepts it.

**Rule for apps:** no control the browser draws. Use these instead of a bare `<select>`,
`<input type="number">`, `<input type="date">`, the `title` tooltip, `alert()` or `confirm()`.

## Files

| File | What it is |
|---|---|
| `ui-kit.css` | Component tokens and every control class |
| `NumberField.tsx` | Number field with step buttons (replaces `type="number"`) |
| `Calendar.tsx` | Month grid for a date popover (replaces the `type="date"` popup) |
| `toast.ts`, `Toasts.tsx` | Notifications: `toast('Saved')`, one `<Toasts />` at the root |
| `Tooltips.tsx` | One delegated tooltip for every `title` and `data-tooltip` |

Needs: theme-kit's stylesheet (`--t-*`), React 19, `lucide-react` for icons.

## Controls

| Control | Use | Notes |
|---|---|---|
| Button | `<button class="btn">`, plus `primary`, `ghost`, `danger`, `small`, `icon` | |
| Text field | `<input class="input">` | `aria-invalid="true"` shows the error edge |
| Dropdown | `<select class="select">` | A real select, drawn by CSS through `appearance: base-select`. Chrome and Edge 135+, Safari 27+; Firefox keeps its own dropdown |
| Number field | `<NumberField value onChange min max>` | Up/Down, PageUp/PageDown, Home/End; hold a button to repeat |
| Checkbox, radio | plain `<input type="checkbox">`, `<input type="radio">` | Styled without a class; `<label class="check">` for the text |
| Toggle bar | `<div class="seg" role="group">` of `<button aria-pressed>` | |
| Chip, badge | `.chip`, `.badge` (`accent`, `good`, `warn`, `danger`, `mini`) | |
| Popover | `<div popover="auto" class="popover">` anchored with `anchor-name` / `position-anchor` | The Popover API gives light dismiss, Escape and the top layer |
| Menu | `.menu` of `.menu-item` inside a popover | |
| Calendar | `<Calendar value onPick>` inside a popover | See `components/DateField.tsx` |
| Toast | `toast(text, 'success' | 'info' | 'error')` | Errors stay until dismissed |
| Tooltip | `title="..."` or `data-tooltip="..."` on any element | |
| Dialog | `.dialog-backdrop` > `.dialog` | |

## Convention

Three tiers of CSS custom properties. This is the structure Material 3 (`--md-ref-*`, `--md-sys-*`,
`--md-<component>-*`), Primer (base, functional, component) and Web Awesome use, and what Obsidian
documents as Foundations and Components.

| Tier | Name | Set by | Example |
|---|---|---|---|
| 1 System | `--t-<role>` | theme-kit, from the theme files and settings | `--t-accent`, `--t-control-border`, `--t-control-radius` |
| 2 Component | `--ui-<part>-<property>[-<state>]` | `ui-kit.css`, from tier 1. Themes and snippets may set these | `--ui-field-border-color-focus`, `--ui-button-bg-hover` |
| 3 Class | `.btn`, `.input`, `.select` ... | `ui-kit.css`, reading tier 2 only | |

- **Names** follow `--<prefix>-<component>-<property>[-<state>]`, the pattern shared by Shoelace
  (`--sl-input-border-color-focus`) and Web Awesome (`--wa-form-control-border-radius`). Properties
  use the CSS property's own words: `radius`, `border-color`, `border-width`, `bg`, `text`, `height`.
- **Families share a group token**, as Web Awesome's `form-control` and `panel` groups do. `control`
  is every single-line control, `field` is the editable ones (text, dropdown, number, toggle bar),
  `button` is buttons and chips, `popover` is every floating surface.
- **One setting drives all control corners**, as in Radix Themes (`--radius-factor`,
  `--radius-full`) and Web Awesome (`--wa-border-radius-scale`). Only single-line controls can
  become pills. Boxes that can wrap use `--ui-box-radius`, capped at 10 px, and the checkbox uses
  `--ui-mark-radius`, capped at 5 px. Radix makes the same split.
- **Not exposed as variables:** internal layout and structure. The class names and the `data-*`
  hooks in the table above are the stable contract for anything deeper.

### System variables this adds (tier 1)

| Variable | Setting | Values |
|---|---|---|
| `--t-control-radius` | Control corners | Match (0.625 of the theme corners), Square 0, Small 3, Medium 6, Large 10, Round 999 px |
| `--t-field-border-color` | Field borders | None, Subtle (45% of `--t-control-border`), Strong (all of it) |
| `--t-button-border-color` | Button borders | the same three |

`--t-control-border` is the kit's 3:1 control edge. Subtle and None fall below that guideline, so
Settings says so, and more contrast (the setting or the system's request) always restores the full
field border. Checkboxes and radios keep the full edge at every setting.

## Injection: themes and snippets

Everything here sits in the `ui-kit` cascade layer. The app declares the order once:

```css
@layer ui-kit, app, theme, user;
```

A later layer wins whatever the selectors are, so an app rule beats a kit rule, a theme beats the
app, and a user snippet beats all of them, with no specificity fights. Web Awesome ships its theme
the same way (`@layer wa-theme`). Two consequences:

- App styles must be layered too (`@layer app`). An unlayered rule beats every layer, including
  `user`. The one exception in youtube-memoir is its overrides of react-colorful, which injects
  unlayered styles.
- A theme or snippet should set tier 2 variables first and reach for classes second:

```css
@layer user {
  :root { --ui-control-height: 34px; --ui-popover-radius: 4px; --ui-button-bg: transparent; }
  .seg button[aria-pressed="true"] { background: var(--t-accent-subtle); }
}
```

Nothing is loaded into `theme` or `user` yet: the layers are reserved so that adding a snippets
folder later (Obsidian's model: a folder of CSS files, each switched on in Settings) needs no change
to this stylesheet.

## Sources

Read on 2026-12-15.

- Obsidian CSS variables (Foundations, Components): `en/Reference/CSS variables/` in https://github.com/obsidianmd/obsidian-developer-docs ; snippets: https://obsidian.md/help/snippets
- VS Code theme colors, color only, no shape: https://code.visualstudio.com/api/references/theme-color
- Shoelace tokens and parts: https://shoelace.style/getting-started/customizing ; Web Awesome's `default.css` theme (`@layer wa-theme`, group tokens)
- Material Web theming (ref, sys, component tokens): `docs/theming/README.md` in https://github.com/material-components/material-web
- Radix Themes radius tokens: `src/styles/tokens/radius.css` in https://github.com/radix-ui/themes
- Primer token names: https://primer.style/product/primitives/token-names
- Cascade layers: https://developer.mozilla.org/en-US/docs/Web/CSS/@layer
- Customizable select: https://developer.mozilla.org/en-US/docs/Learn_web_development/Extensions/Forms/Customizable_select
