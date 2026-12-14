import { forwardRef } from "react";
import { ChapterList } from "@/features/player/ChapterList";
import { KeyframeFilmstrip } from "@/features/player/KeyframeFilmstrip";
import { MediaList } from "@/features/player/MediaList";
import { SkillLauncher } from "@/features/player/SkillLauncher";
import { VideoPlayer, type VideoPlayerHandle } from "@/features/player/VideoPlayer";
import type {
  KeyframeInfo,
  MediaAsset,
  SelectedRange,
  SemanticChapter,
  SkillManifest,
} from "@/types/pacific";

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
    },
    ref,
  ) {
    return (
      <aside className="flex flex-col bg-[#FFFFFF] border-r border-[#E4E4E7] min-h-0 overflow-y-auto">
        <MediaList
          mediaAssets={mediaAssets}
          activeMediaId={activeMedia?.id ?? null}
          onSelectMedia={onSelectMedia}
          onImportLocal={onImportLocal}
          onImportUrl={onImportUrl}
          onRefresh={onRefreshMedia}
          disabled={disabled}
        />

        <VideoPlayer
          ref={ref}
          media={activeMedia}
          onTimeUpdateMs={onTimeUpdateMs}
        />

        <KeyframeFilmstrip
          mediaId={activeMedia?.id ?? null}
          durationMs={activeMedia?.duration_ms ?? 0}
          currentTimeMs={currentTimeMs}
          keyframes={keyframes}
          onSeek={onSeek}
          onAttachRange={onAttachRange}
        />

        <ChapterList
          chapters={chapters}
          currentTimeMs={currentTimeMs}
          onSeek={onSeek}
        />

        <SkillLauncher
          skills={skills}
          activeSkillId={activeSkillId}
          onRunSkill={onRunSkill}
          onReloadSkills={onReloadSkills}
          disabled={disabled}
        />
      </aside>
    );
  },
);
