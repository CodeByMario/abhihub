# Changelog

All notable changes to the AbhiHub front-end architecture, styling, and design system are documented in this file.

## [Unreleased] - 2026-11-24

### Phase 0 — Baseline Auditing
- Added `scripts/audit.py` to capture raw/gzip weights and token metrics for CI/CD regression testing.
- Baseline metrics established: 4,754 CSS rules, 65 media queries, 529 custom properties, 6,777 hex colors.

### Phase 1 — Duplicate IDs & Template Bug Fixes
- **payment_receipt.html**: Removed 99 lines of duplicated signature strip markup and scripts erroneously placed inside `{% block title %}`; restored clean textual title.
- **resource.html**: Annotated `#imageCanvas` and `#previewImage` Jinja2 blocks with mutual exclusivity documentation.
- **A11y Verification**: Ran automated checks confirming 0 missing `<label for>` bindings and 0 dangling `aria-*` references.

### Phase 2 — Unified Design Tokens & Color Harmonization
- Created `static/css/tokens.css` with canonical CSS variables:
  - `--brand-primary` (`#0071e3`), `--brand-primary-hover` (`#0077ed`), `--text-primary` (`#0f172a`), `--text-secondary` (`#475569`), `--text-muted` (`#64748b`), `--border` (`#e2e8f0`).
  - Font scale tokens: `--fs-xs` (0.75rem) through `--fs-2xl` (2.25rem).
  - Shape radius tokens: `--radius-sm` (6px) through `--radius-pill` (999px).
  - Semantic accessible status tokens: `--success-text` (`#047857`) and `--danger-text` (`#b91c1c`) providing >= 4.5:1 contrast against white backgrounds.
- Replaced 84 occurrences of hardcoded `#2563eb` with `var(--brand-primary)` across 21 stylesheets.
- Replaced rogue `"Kanit", serif` declarations with `var(--font-primary)`.
- Published `STYLEGUIDE.md` detailing token schemas and layout constraints.

### Phase 3 — Breakpoint Consolidation & JS Synchronization
- Created `static/js/breakpoints.js` providing standard `AbhiBreakpoints` query helpers (`isMobile()`, `isDesktop()`, `matches()`) and media query event listeners.
- Updated `static/js/settings_responsive.js` and `static/js/chat.js` to eliminate brittle hardcoded `window.innerWidth > 768` resize checks in favor of centralized breakpoint predicates.
- Enforced 5 canonical breakpoint tiers: 360px, 480px, 768px, 1024px, and 1280px.

### Phase 4, 5 & 6 — Accessibility, Shared Utilities & Passive Scrolling
- Injected `:focus-visible` accessible outline rings in `tokens.css`.
- Injected `@media (prefers-reduced-motion: reduce)` killswitch for animations and scroll behavior in `tokens.css`.
- Pre-connected Google Fonts with `display=swap`.
- Created `static/js/utils.js` consolidating universal helpers: `debounce`, `throttle`, `copyText`, `formatFileSize`, and null-safe DOM selectors.
- Converted touch and scroll listeners in `carousel-personalization.js` and `bulk_upload.js` to `{ passive: true }` to guarantee non-blocking compositor scroll performance.
