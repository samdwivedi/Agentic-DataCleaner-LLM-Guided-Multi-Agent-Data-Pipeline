# AgenticData — Brand Identity, Logo & Icon System

## 1. Logo Concept & Brand Rationale

AgenticData pairs explainable AI reasoning with deterministic data engineering and policy-gated verification. Its brand mark — **the Precision A-Delta Lattice** — encodes three core ideas in a clean geometric silhouette legible from `16px` browser favicons up to full marketing headers:

1. **Dual Convergence Rails (`A` Geometry):** Two ascending strokes converge toward a high-contrast apex node, representing raw tabular datasets and statistical intelligence converging into a clear monogram for **AgenticData**.
2. **Deterministic Verification Crossbar:** A horizontal bridge connects left and right rails through a centered square verification lock, representing policy validation (`StrategyValidator`) and pure Pandas deterministic execution before any output is emitted.
3. **No Generic AI Cliches:** The identity avoids overused tropes such as brain outlines, robot heads, database cylinders, and floating four-point sparkles.

---

## 2. Logo Variations & Vector Assets

All master vector sources live under `frontend/src/assets/branding/` and app metadata binds `frontend/src/app/icon.svg`:

| Variation | Asset / Component | Purpose |
|---|---|---|
| Primary Horizontal Logo | `agenticdata-logo.svg` / `<BrandLogo layout="horizontal" />` | Top navbar, landing header, footer |
| Stacked / Vertical Logo | `agenticdata-logo-stacked.svg` / `<BrandLogo layout="stacked" />` | Center-aligned modals, splash screens, print |
| Standalone Brand Symbol | `agenticdata-symbol.svg` / `<BrandSymbol />` | Badges, compact tiles, sample preview headers |
| Compact Sidebar Mark | `<BrandLogo layout="compact" />` | Condensed navigation and chat sidebars |
| Light Background Lockup | `agenticdata-logo-light.svg` / `<BrandLogo variant="light" />` | Default light SaaS surfaces (`#FFFFFF`, `#F8FAFC`) |
| Dark Background Lockup | `agenticdata-logo-dark.svg` / `<BrandLogo variant="dark" />` | Dark auth split panel, dark sidebar, Admin Gate header |
| Monochrome Lockup | `agenticdata-logo-mono.svg` / `<BrandLogo variant="monochrome" />` | Single-ink receipts, PDFs, high-contrast prints |
| Browser Favicon | `favicon.svg` & `frontend/src/app/icon.svg` | Browser tab icon (`type="image/svg+xml"`) |
| High-Res App Icon | `agenticdata-app-icon.svg` | `512x512` rounded-square emblem for OS/PWA shortcuts |

### Light vs. Dark Background Rules
- On **light surfaces (`#FFFFFF`, `#F8FAFC`)**, use `variant="light"`: slate ink (`#0F172A`) for `"Agentic"`, violet primary (`#6D28D9`) for `"Data"`, and the violet gradient badge with crisp white symbol strokes.
- On **dark surfaces (`#0F172A`, `#1E293B`)**, use `variant="dark"`: pure white (`#FFFFFF`) for `"Agentic"`, soft lavender (`#C4B5FD` / `#DDD6FE`) for `"Data"`, and elevated violet badge (`#7C3AED`) with subtle rim border.
- Never place the `#0F172A` light wordmark over slate-800/900 backgrounds.

---

## 3. Color System (`frontend/src/design-system/colors.ts`)

| Role | Token Path | Hex Value | Usage |
|---|---|---|---|
| Primary Brand | `brand.primary` | `#6D28D9` | Primary buttons, active navigation highlights, wordmark accent |
| Primary Hover | `brand.primaryHover` | `#5B21B6` | Hover state for primary buttons and links |
| Deep Violet | `brand.primaryDeep` | `#4C1D95` | Brand badge gradient end & deep emphasis |
| Secondary Brand | `brand.secondary` | `#7C3AED` | Borders on active pipeline steps, dark emblem fill |
| Soft Brand Tint | `brand.tint` | `#F5F3FF` | Icon wells, active nav pills, inline badges |
| Light Page Background | `surface.light.background` | `#F8FAFC` | Application viewport backdrop |
| Light Card Surface | `surface.light.card` | `#FFFFFF` | Cards, forms, modals, tables |
| Subtle Divider / Border | `surface.light.border` | `#E2E8F0` | Card borders and table row rules |
| Dark Panel Surface | `surface.dark.background` | `#0F172A` | Auth branding panel & Admin login header |
| Primary Text | `text.light.primary` | `#0F172A` | Headings, primary labels, numeric KPIs |
| Secondary Text | `text.light.secondary` | `#475569` | Body paragraphs, descriptions |
| Muted Text | `text.light.muted` | `#64748B` | Captions, table headers, timestamps |
| Success | `semantic.success` | `#059669` | Verified jobs, passed policy gates, positive quality lift |
| Warning | `semantic.warning` | `#D97706` | Pending approvals, sampled metric notices, admin gate notice |
| Error | `semantic.error` | `#DC2626` | Rejected actions, validation errors, failed jobs |
| Info | `semantic.info` | `#0284C7` | Informational banners and neutral telemetry |

---

## 4. Typography (`frontend/src/design-system/typography.ts`)

- **UI Sans Font:** `Inter` (`--font-inter`, weights `400`, `500`, `600`, `700`).
- **Monospace Font:** `JetBrains Mono` for column names, action identifiers, session hashes, API tokens, and statistical values.
- **Hierarchy:**
  - Display Hero: `text-4xl sm:text-5xl font-bold tracking-tight leading-[1.12]`
  - Page Heading: `text-2xl font-bold tracking-tight`
  - Section Heading: `text-sm font-semibold`
  - Body Copy: `text-sm leading-relaxed` (cards/forms use compact `text-xs`)
  - Labels & Eyebrows: `text-xs font-semibold` / `text-[11px] font-semibold uppercase tracking-wider`
  - Numeric KPIs: `font-bold tabular-nums`

---

## 5. Standardized Optical Icon Sizing (`frontend/src/design-system/tokens.ts`)

All interface icons use a unified **`strokeWidth={1.75}`** (`2.1` for filled active states) via `<AppIcon />` or `<StatusIcon />`:

| Size Key | Pixel Size | Tailwind Class | Usage |
|---|---|---|---|
| `xs` | `14px` | `w-3.5 h-3.5` | Inline navbar links, compact metadata, table pills |
| `sm` | `16px` | `w-4 h-4` | Settings nav items, section header wells, buttons |
| `md` | `18px` | `w-[18px] h-[18px]` | Standalone nav controls, workflow feature tiles |
| `lg` | `20px` | `w-5 h-5` | Primary page hero actions & elevated cards |
| `xl` | `24px` | `w-6 h-6` | Feature callouts & category anchors |
| `empty` | `40px` | `w-10 h-10` | Empty state / upload zones |

Custom SVG illustrations (`<BrandIllustration />` in `frontend/src/components/branding/Illustrations.tsx`) cover `empty_datasets`, `cleaning_success`, `file_upload`, `ai_analysis`, `no_search_results`, `no_activity`, `processing`, and `error_recovery` with both `light` and `dark` theme palettes.

---

## 6. Domain Icon Mapping (`frontend/src/design-system/icon-map.ts`)

| Domain Key | Label | Implementation | Area |
|---|---|---|---|
| `overview` | Overview | `LayoutDashboard` | Dashboard & Workspace |
| `ingestion` | Data Ingestion | `UploadCloud` | Pipeline Step 1 / Landing Workflow |
| `datasets` | Datasets | `FileSpreadsheet` | Dataset KPIs & Tables |
| `profiling` | Statistical Profiling | `ScanSearch` | Pipeline Step 2 / Overview Tab |
| `missing_values` | Missing Values | Custom SVG Grid-Gap Vector | Diagnostics Missingness Tab |
| `duplicates` | Duplicate Detection | `GitCompareArrows` | Deduplication Analysis |
| `anomalies` | Anomaly Detection | Custom SVG Outlier Excursion Vector | Diagnostics Anomalies Tab |
| `ai_cleaning` | AI Cleaning | Custom SVG Transform Lattice Vector | Pipeline Step 3 & Strategy Review |
| `recommendations` | Recommendations | `SlidersHorizontal` | Strategy Action Rows |
| `validation` | Policy Validation | `ShieldCheck` | Pipeline Step 4 & Safety Settings |
| `execution` | Deterministic Execution | `Play` | Execution Controls |
| `audit_trail` | Audit Trail | `History` | Verification & Settings Audit Logs |
| `research` | Research Assistant | `FileSearch` | Navbar Research & Chat Avatar/Input |
| `settings` | Settings | `Settings` | Workspace Configuration |
| `observability` | Observability | `Activity` | Admin Telemetry Console |
| `model_config` | Model Configuration | Custom SVG 3-Node Model Lattice | LLM Config & Local LLM Tools |
| `administration` | Administration | `ShieldAlert` | Admin Console & Governance |

Tool badges (`TOOL_META` in `frontend/src/lib/api.ts` rendered via `frontend/src/components/ToolBadge.tsx`) strictly use `<AppIcon />` vector glyphs—no Unicode emojis are permitted as UI icons.

---

## 7. Component Usage & Rules for Future Icons

```tsx
import { BrandLogo, BrandSymbol, AppIcon, StatusIcon, BrandIllustration } from '@/components/branding'

<BrandLogo size="md" variant="light" layout="horizontal" />
<BrandLogo size="sm" variant="dark" layout="compact" />
<AppIcon name="anomalies" size="sm" className="text-violet-700" />
<StatusIcon status="verified" size="sm" withContainer />
<BrandIllustration kind="empty_datasets" size="md" />
```

### Rules for Adding Future Icons
1. Register every new domain concept in `frontend/src/design-system/icon-map.ts` first—do not scatter ad-hoc Lucide imports or emoji characters across pages.
2. Always render via `<AppIcon name="..." size="xs|sm|md|lg|xl" />` so optical sizing and `strokeWidth={1.75}` remain consistent.
3. Only author a custom SVG vector in `AppIcon.tsx` when Lucide lacks a domain-specific visual metaphor (e.g., dashed missing cell, outlier excursion curve, noisy-to-clean transformation gate).
4. Pair every standalone SVG with `aria-label` (or `aria-hidden="true"` when adjacent text already names the action).

