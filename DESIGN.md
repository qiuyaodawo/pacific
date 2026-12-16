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

### Dark Mode Palette (`.dark`)
- **Canvas** (`#0F1115`) — Deep charcoal slate background (never pure `#000000`)
- **Pure Surface** (`#16191F`) — Panels, cards, and artifact reading surface
- **Subtle Panel** (`#1E222A`) — Secondary toolbars, filmstrip tracks, and inactive pills
- **Primary Text** (`#F4F4F5`) — High-clarity off-white primary text
- **Muted Slate** (`#9CA3AF`) — Secondary labels and metadata
- **Hairline Border** (`#272C35`) — Crisp 1px dark structural dividers
- **Pacific Teal** (`#14B8A6`) — Luminous flat accent (hover `#0D9488`, tint `#0F2926`, on-accent `#042F2E`)
- **Semantic Status (Dark)**:
  - Verified (`#22C55E`, tint `#052E16`)
  - Warning (`#F59E0B`, tint `#451A03`)
  - Error (`#EF4444`, tint `#450A0A`)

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
- No boxed-off bottom dock strips (`border-t` trays) solely to hold action buttons or chat inputs — composers and bottom controls should emerge cleanly as floating elevated surfaces from a single continuous pane background
- No boxed cards or redundant speaker-name headers around assistant chat replies — render assistant responses as borderless editorial flow directly on the surface, using soft fit-content bubbles only for user messages
