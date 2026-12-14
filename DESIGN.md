# Design System: Pacific

## 1. Visual Theme & Atmosphere
A calm, high-clarity research studio workbench for multi-modal video analysis. Balanced density (6/10) with crisp hairline borders, generous whitespace around reading artifacts, and zero decorative clutter. Designed for long-form concentration — like a sunlit editorial & engineering studio.

## 2. Color Palette & Roles
- **Canvas** (`#FAFAFA`) — Primary application background surface
- **Pure Surface** (`#FFFFFF`) — Panels, cards, and artifact reading surface
- **Subtle Panel** (`#F4F4F5`) — Secondary toolbars, filmstrip tracks, and inactive pills
- **Charcoal Ink** (`#18181B`) — Primary text and headings (never pure `#000000`)
- **Muted Slate** (`#71717A`) — Secondary labels, metadata, and subtle captions
- **Hairline Border** (`#E4E4E7`) — 1px structural dividers and card outlines
- **Pacific Teal** (`#0F766E`) — Single accent color for primary actions, active timeline ranges, and focus rings (hover `#115E59`, subtle tint `#F0FDFA`)
- **Semantic Status**:
  - Verified (`#15803D`, tint `#F0FDF4`)
  - Warning (`#B45309`, tint `#FFFBEB`)
  - Error (`#B91C1C`, tint `#FEF2F2`)

## 3. Typography Rules
- **Sans**: `Plus Jakarta Sans`, `Geist`, system-ui, sans-serif — Clean geometric clarity (`Inter` is BANNED)
- **Mono**: `JetBrains Mono`, `Geist Mono`, ui-monospace, monospace — All timestamps (`[mm:ss]`), durations, and numeric counts (`tabular-nums`)
- **Scale**: Strictly 4 sizes across the app: `12px` (metadata/timestamps), `13px` (dense controls/sidebar), `14px` (chat & artifact body), `18px` (top header & artifact title)

## 4. Component Stylings
- **Buttons**: Flat, crisp 1px border or solid Pacific Teal fill for primary CTA. No outer glow, no gradients.
- **Cards**: Flat 1px hairline border (`#E4E4E7`), zero heavy drop shadows, single-layer grouping. Inner radius = outer radius - padding (`rounded-md` inside `rounded-lg`).
- **Icons**: Lucide React icons exclusively. Zero emojis in UI text, buttons, or headers.
- **Loaders**: Minimal inline status text or subtle skeletal bars. No bouncing/floating decorative animations.

## 5. Layout Principles
- Three-pane desktop workbench (`min-h-[100dvh]`, CSS Grid):
  1. Left Pane: Workspace Media, Video Player, Chapter Tree, Keyframe Filmstrip with range selection, Skill Launcher
  2. Center Pane: Streaming Chat Turn Viewer, Runtime & Retriever selectors, Collapsible MCP Tool Cards, VLM Inspected Frame Strip, Claim Verification Badges
  3. Right Pane: Dynamic Artifact Canvas (`structured_report`, `study_deck`, `comparison_matrix`, `markdown`) with Version & Export controls
- Collapses cleanly below `1024px` / `768px` without horizontal overflow.

## 6. Anti-Patterns (Banned)
- No emojis anywhere in the UI
- No `Inter` font, no generic serif fonts
- No pure black (`#000000`)
- No purple/blue AI neon gradients or outer glow shadows
- No fabricated metrics or fake uptime/latency cards
