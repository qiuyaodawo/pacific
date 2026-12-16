import { forwardRef, useEffect, useState } from "react";
import { ChapterList } from "@/features/player/ChapterList";
import { KeyframeFilmstrip } from "@/features/player/KeyframeFilmstrip";
import { MediaImportFooter } from "@/features/player/MediaImportFooter";
import { MediaList } from "@/features/player/MediaList";
import { RangeSelectorStrip } from "@/features/player/RangeSelectorStrip";
import { SkillLauncher } from "@/features/player/SkillLauncher";
import {
  VideoPlayer,
  type VideoPlaybackSnapshot,
  type VideoPlayerHandle,
} from "@/features/player/VideoPlayer";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";
import type {
  KeyframeInfo,
  MediaAsset,
  SelectedRange,
  SemanticChapter,
  SkillManifest,
} from "@/types/pacific";

type LeftTab = "chapters" | "keyframes" | "media" | "skills";

export interface PlayerPaneProps {
  mediaAssets: MediaAsset[];
  activeMedia: MediaAsset | null;
  chapters: SemanticChapter[];
  keyframes: KeyframeInfo[];
  currentTimeMs: number;
  onTimeUpdateMs: (ms: number) => void;
  onSelectMedia: (mediaId: string) => void;
  onImportLocal: (filePath: string, title: string | null) => Promise<void>;
  onImportUrl: (url: string, title: string | null) => Promise<void>;
  onRefreshMedia: () => void;
  onSeek: (ms: number) => void;
  onAttachRange: (range: SelectedRange) => void;
  skills: SkillManifest[];
  activeSkillId: string | null;
  onRunSkill: (skill: SkillManifest) => void;
  onReloadSkills: () => void;
  disabled?: boolean;
  videoExpanded?: boolean;
  onToggleVideoExpand?: () => void;
  initialPlayback?: VideoPlaybackSnapshot | null;
  rangeStartMs?: number;
  rangeEndMs?: number;
  onChangeRangeStartMs?: (ms: number) => void;
  onChangeRangeEndMs?: (ms: number) => void;
}

export const PlayerPane = forwardRef<VideoPlayerHandle, PlayerPaneProps>(
  function PlayerPane(
    {
      mediaAssets,
      activeMedia,
      chapters,
      keyframes,
      currentTimeMs,
      onTimeUpdateMs,
      onSelectMedia,
      onImportLocal,
      onImportUrl,
      onRefreshMedia,
      onSeek,
      onAttachRange,
      skills,
      activeSkillId,
      onRunSkill,
      onReloadSkills,
      disabled = false,
      videoExpanded = false,
      onToggleVideoExpand,
      initialPlayback = null,
      rangeStartMs,
      rangeEndMs,
      onChangeRangeStartMs,
      onChangeRangeEndMs,
    },
    ref,
  ) {
    const { t } = useI18n();
    const [activeTab, setActiveTab] = useState<LeftTab>("chapters");
    const [internalStartMs, setInternalStartMs] = useState(0);
    const [internalEndMs, setInternalEndMs] = useState(30000);

    const startMs = rangeStartMs ?? internalStartMs;
    const endMs = rangeEndMs ?? internalEndMs;
    const setStartMs = onChangeRangeStartMs ?? setInternalStartMs;
    const setEndMs = onChangeRangeEndMs ?? setInternalEndMs;

    const mediaId = activeMedia?.id ?? null;
    const durationMs = activeMedia?.duration_ms ?? 0;

    useEffect(() => {
      if (rangeStartMs === undefined) {
        setInternalStartMs(0);
      }
      if (rangeEndMs === undefined) {
        setInternalEndMs(durationMs > 0 ? Math.min(durationMs, 30000) : 30000);
      }
    }, [mediaId, durationMs, rangeStartMs, rangeEndMs]);

    // Auto-switch to Media tab if workspace has no active video yet
    useEffect(() => {
      if (!activeMedia && mediaAssets.length === 0) {
        setActiveTab("media");
      }
    }, [activeMedia, mediaAssets.length]);

    const maxMs = Math.max(
      durationMs,
      keyframes.length > 0 ? keyframes[keyframes.length - 1].timestamp_ms : 0,
      1000,
    );

    const tabs: Array<{ id: LeftTab; label: string }> = [
      { id: "chapters", label: `${t("player.tab.chapters")} (${chapters.length})` },
      { id: "keyframes", label: `${t("player.tab.keyframes")} (${keyframes.length})` },
      { id: "media", label: `${t("player.tab.media")} (${mediaAssets.length})` },
      { id: "skills", label: `${t("player.tab.skills")} (${skills.length})` },
    ];

    return (
      <aside className="flex flex-col flex-1 min-h-0 bg-surface border-r border-border overflow-hidden">
        {/* Top Pinned Video Player Stage (docked in sidebar unless expanded to center) */}
        {!videoExpanded ? (
          <div className="p-3 border-b border-border shrink-0 space-y-2.5">
            <VideoPlayer
              ref={ref}
              media={activeMedia}
              onTimeUpdateMs={onTimeUpdateMs}
              onOpenMediaTab={() => setActiveTab("media")}
              expanded={false}
              onToggleExpand={onToggleVideoExpand}
              initialPlayback={initialPlayback}
            />

            <RangeSelectorStrip
              mediaId={mediaId}
              maxMs={maxMs}
              currentTimeMs={currentTimeMs}
              startMs={startMs}
              endMs={endMs}
              onChangeStartMs={setStartMs}
              onChangeEndMs={setEndMs}
              onAttachRange={onAttachRange}
            />
          </div>
        ) : null}

        {/* Segmented Navigation Tabs */}
        <div
          role="tablist"
          className="grid grid-cols-4 border-b border-border bg-surface shrink-0"
        >
          {tabs.map((tab) => {
            const selected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveTab(tab.id)}
                className={cn(
                  "py-2 px-1 text-center text-xs font-medium border-b-2 transition-colors cursor-pointer truncate",
                  selected
                    ? "text-accent border-accent bg-accent-tint/50"
                    : "text-muted border-transparent hover:text-ink",
                )}
              >
                {tab.label}
              </button>
            );
          })}
        </div>

        {/* Scrollable Tab Panel */}
        <div className="flex-1 min-h-0 overflow-y-auto pane-scroll p-3">
          {activeTab === "chapters" ? (
            <ChapterList
              chapters={chapters}
              currentTimeMs={currentTimeMs}
              onSeek={onSeek}
            />
          ) : activeTab === "keyframes" ? (
            <KeyframeFilmstrip
              keyframes={keyframes}
              startMs={startMs}
              endMs={endMs}
              onSeek={onSeek}
            />
          ) : activeTab === "media" ? (
            <MediaList
              mediaAssets={mediaAssets}
              activeMediaId={mediaId}
              onSelectMedia={(id) => {
                onSelectMedia(id);
                setActiveTab("chapters");
              }}
              onRefresh={onRefreshMedia}
              disabled={disabled}
            />
          ) : (
            <SkillLauncher
              skills={skills}
              activeSkillId={activeSkillId}
              onRunSkill={onRunSkill}
              onReloadSkills={onReloadSkills}
              disabled={disabled}
            />
          )}
        </div>

        {/* Sticky Subtle Footer Bar */}
        <MediaImportFooter
          onImportLocal={onImportLocal}
          onImportUrl={onImportUrl}
          disabled={disabled}
        />
      </aside>
    );
  },
);
