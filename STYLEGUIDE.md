# AbhiHub Design System & Front-End Styleguide

This styleguide documents the canonical design tokens, typographic scales, border radii, and consolidated breakpoint tiers for AbhiHub.

---

## 1. Design Tokens (`static/css/tokens.css`)

Always import `tokens.css` first. All application components must use CSS custom properties instead of hardcoded hex values or arbitrary numbers.

### A. Colors

| Token | Hex / CSS Value | Semantic Role |
| :--- | :--- | :--- |
| `--brand-primary` | `#0071e3` | Main interactive brand color (buttons, active tabs, links) |
| `--brand-primary-hover` | `#0077ed` | Button / link hover state |
| `--brand-primary-active` | `#0062c4` | Button pressed / active state |
| `--brand-primary-subtle` | `rgba(0, 113, 227, 0.08)` | Chip background, active nav item background |
| `--text-primary` | `#0f172a` (Slate 900) | High-contrast headings and body copy (WCAG AAA) |
| `--text-secondary` | `#475569` (Slate 600) | Secondary metadata, labels, and table cells (WCAG AA) |
| `--text-muted` | `#64748b` (Slate 500) | Tertiary hints, timestamps, icons |
| `--text-inverse` | `#ffffff` | Text on dark or brand colored surfaces |
| `--bg` | `#ffffff` | Pure white card and page surface |
| `--bg-subtle` | `#f8fafc` (Slate 50) | App shell backdrop, page background |
| `--bg-muted` | `#f1f5f9` (Slate 100) | Input field backdrops, hover states |
| `--border` | `#e2e8f0` (Slate 200) | Standard 1px divider, card and input border |
| `--border-strong` | `#cbd5e1` (Slate 300) | Interactive borders on focus/hover |
| `--success` | `#10b981` (Emerald 500) | Success indicators and badges |
| `--success-text` | `#047857` (Emerald 700) | WCAG accessible green text on light surfaces |
| `--danger` | `#ef4444` (Red 500) | Error alerts, delete buttons |
| `--danger-text` | `#b91c1c` (Red 700) | WCAG accessible red text on light surfaces |
| `--warning` | `#f59e0b` (Amber 500) | Warning badges, pending status |

### B. Typography

- **Primary Font Stack**:
  ```css
  --font-primary: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  ```
- **Monospace Stack**:
  ```css
  --font-mono: ui-monospace, SFMono-Regular, "SF Mono", Menlo, Consolas, "Liberation Mono", monospace;
  ```

#### Typographic Scale

| Token | Size | Purpose |
| :--- | :--- | :--- |
| `--fs-xs` | `0.75rem` (12px) | Timestamps, compact badges, caption notes |
| `--fs-sm` | `0.875rem` (14px) | Secondary descriptions, button text, search hints |
| `--fs-md` | `1.000rem` (16px) | Standard body copy, form inputs, modal paragraphs |
| `--fs-lg` | `1.250rem` (20px) | Card titles, section subheadings |
| `--fs-xl` | `1.500rem` (24px) | Section headers, modal titles |
| `--fs-2xl`| `2.250rem` (36px) | Hero titles, page headings |

### C. Border Radius

| Token | Value | Applied To |
| :--- | :--- | :--- |
| `--radius-sm` | `6px` | Compact tag badges, code blocks, checkboxes |
| `--radius-md` | `12px` | Standard buttons, input fields, dropdown menus, cards |
| `--radius-lg` | `16px` | Large cards, modal dialogs, preview viewers |
| `--radius-pill`| `999px`| Floating status pills, search chips, pill CTA buttons |
| `--radius-full`| `50%` | Round user avatars, circular icon buttons |

---

## 2. Consolidated Responsive Breakpoint System

All custom CSS and media queries standardize on the following 5 documented tiers:

| Tier | Breakpoint Query | Common Devices | Primary Layout Shift |
| :--- | :--- | :--- | :--- |
| **Compact Mobile** | `@media (max-width: 360px)` | iPhone SE, Fold outer screen | Clamped margins (8px), single-column stacked actions |
| **Standard Mobile** | `@media (max-width: 480px)` | Modern iOS & Android phones | Full-width buttons (100%), 1-col forms, bottom mobile bar |
| **Tablet** | `@media (max-width: 768px)` | iPads, Android tablets | **Core Drawer Collapse**: Desktop nav turns into drawer |
| **Laptop / Desktop** | `@media (min-width: 769px)` and `1024px` | Laptops, small desktops | Persistent sidebars, multi-column grids (2-to-3 cols) |
| **Widescreen Bounds** | `max-width: var(--max-width-page)` | 1080p, 2K, 4K Ultrawide | Global containers lock at `1200px` centered with auto margins |

---

## 3. Front-End Best Practices

1. **No Hardcoded Hex**: Use `var(--brand-primary)` and tokens defined above.
2. **Touch Targets**: All interactive elements (`<button>`, `<a>`, `<input>`) must have minimum height of `44px` on mobile screens (`<= 480px`).
3. **Labels & Accessibility**: Every `<input>` must have a matching `<label for="inputId">` or `aria-label`.
4. **Mutually Exclusive DOM IDs**: Never render identical `id` attributes in the same DOM tree. If an element appears in separate `{% elif %}` blocks, document the mutual exclusivity with a Jinja comment.
