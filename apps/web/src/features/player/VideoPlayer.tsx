import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { ArrowLeftRight, Pause, Play, Video, Volume2, VolumeX } from "lucide-react";
import { api } from "@/lib/api";
import { desktopBridge } from "@/lib/bridge";
import { useI18n, type TranslationKey } from "@/lib/i18n";
import { cn, formatMs } from "@/lib/utils";
import type { IngestStatus, MediaAsset } from "@/types/pacific";

export interface VideoPlayerHandle {
  seekTo: (ms: number) => void;
}

export interface VideoPlayerProps {
  media: MediaAsset | null;
  onTimeUpdateMs: (ms: number) => void;
  onOpenMediaTab?: () => void;
}

const STATUS_STYLE: Record<
  IngestStatus,
  { bg: string; text: string; dot: string; labelKey: TranslationKey }
> = {
  ready: {
    bg: "bg-verified-tint",
    text: "text-verified",
    dot: "bg-verified",
    labelKey: "media.status.ready",
  },
  parsing: {
    bg: "bg-accent-tint",
    text: "text-accent",
    dot: "bg-accent",
    labelKey: "media.status.parsing",
  },
  pending: {
    bg: "bg-warning-tint",
    text: "text-warning",
    dot: "bg-warning",
    labelKey: "media.status.pending",
  },
  failed: {
    bg: "bg-error-tint",
    text: "text-error",
    dot: "bg-error",
    labelKey: "media.status.failed",
  },
};

export const VideoPlayer = forwardRef<VideoPlayerHandle, VideoPlayerProps>(
  function VideoPlayer({ media, onTimeUpdateMs, onOpenMediaTab }, ref) {
    const { t } = useI18n();
    const videoRef = useRef<HTMLVideoElement | null>(null);
    const pendingSeekMsRef = useRef<number | null>(null);
    const [streamUrl, setStreamUrl] = useState<string>("");
    const [currentMs, setCurrentMs] = useState(0);
    const [durationMs, setDurationMs] = useState(0);
    const [isPlaying, setIsPlaying] = useState(false);
    const [isMuted, setIsMuted] = useState(false);

    useEffect(() => {
      let cancelled = false;

      async function resolveUrl() {
        setIsPlaying(false);
        if (!media) {
          setStreamUrl("");
          setCurrentMs(0);
          setDurationMs(0);
          return;
        }
        setDurationMs(media.duration_ms || 0);
        setCurrentMs(0);
        if (desktopBridge.isDesktop && media.source_type === "local_file" && media.source_uri) {
          try {
            const localUrl = await desktopBridge.getLocalMediaUrl(media.source_uri);
            if (!cancelled && localUrl) {
              setStreamUrl(localUrl);
              return;
            }
          } catch {
            // Fall back to backend stream endpoint
          }
        }
        if (!cancelled) {
          setStreamUrl(api.getMediaStreamUrl(media.id));
        }
      }

      void resolveUrl();
      return () => {
        cancelled = true;
      };
    }, [media]);

    useImperativeHandle(ref, () => ({
      seekTo(ms: number) {
        const targetSec = Math.max(0, ms / 1000);
        const el = videoRef.current;
        if (!el) return;
        if (el.readyState >= 1) {
          el.currentTime = targetSec;
          void el.play().catch(() => {});
          setCurrentMs(ms);
          onTimeUpdateMs(ms);
        } else {
          pendingSeekMsRef.current = ms;
        }
      },
    }));

    const togglePlay = () => {
      const el = videoRef.current;
      if (!el) return;
      if (el.paused) {
        void el.play().catch(() => {});
      } else {
        el.pause();
      }
    };

    const toggleMute = () => {
      const el = videoRef.current;
      if (!el) return;
      el.muted = !el.muted;
      setIsMuted(el.muted);
    };

    const handleScrub = (clientX: number, rect: DOMRect) => {
      const el = videoRef.current;
      const total = durationMs || media?.duration_ms || 0;
      if (!el || total <= 0) return;
      const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
      const targetMs = Math.round(ratio * total);
      el.currentTime = targetMs / 1000;
      setCurrentMs(targetMs);
      onTimeUpdateMs(targetMs);
    };

    const totalMs = durationMs || media?.duration_ms || 0;
    const progressPct = totalMs > 0 ? Math.min(100, (currentMs / totalMs) * 100) : 0;
    const statusStyle = media
      ? (STATUS_STYLE[media.ingest_status] ?? STATUS_STYLE.pending)
      : null;

    return (
      <div className="space-y-2.5">
        {/* Compact Video Header Row */}
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-[13px] font-semibold text-ink truncate">
            {media ? media.title : t("player.noVideoSelected")}
          </h2>
          <div className="flex items-center gap-1.5 shrink-0">
            {statusStyle ? (
              <span
                className={cn(
                  "inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-xs font-medium",
                  statusStyle.bg,
                  statusStyle.text,
                )}
              >
                <span className={cn("w-1.5 h-1.5 rounded-full", statusStyle.dot)} />
                <span>{t(statusStyle.labelKey)}</span>
              </span>
            ) : null}
            {onOpenMediaTab ? (
              <button
                type="button"
                onClick={onOpenMediaTab}
                title={t("player.switchMedia")}
                aria-label={t("player.switchMedia")}
                className="p-1 rounded-md border border-border bg-surface hover:bg-panel text-muted hover:text-ink transition-colors cursor-pointer"
              >
                <ArrowLeftRight className="w-3.5 h-3.5" />
              </button>
            ) : null}
          </div>
        </div>

        {/* 16:9 Widescreen Video Player Frame */}
        {!media ? (
          <div className="aspect-video w-full rounded-lg bg-panel border border-border flex flex-col items-center justify-center gap-1.5 text-muted">
            <Video className="w-5 h-5" />
            <span className="text-xs">{t("player.selectVideo")}</span>
          </div>
        ) : (
          <div className="rounded-lg overflow-hidden border border-border bg-[#0B0D11]">
            <div className="aspect-video w-full relative bg-[#0B0D11]">
              {streamUrl ? (
                <video
                  ref={videoRef}
                  key={streamUrl}
                  src={streamUrl}
                  preload="metadata"
                  onClick={togglePlay}
                  className="w-full h-full object-contain cursor-pointer"
                  onPlay={() => setIsPlaying(true)}
                  onPause={() => setIsPlaying(false)}
                  onEnded={() => setIsPlaying(false)}
                  onLoadedMetadata={(e) => {
                    const el = e.currentTarget;
                    if (Number.isFinite(el.duration) && el.duration > 0) {
                      setDurationMs(Math.round(el.duration * 1000));
                    }
                    if (pendingSeekMsRef.current !== null) {
                      const target = pendingSeekMsRef.current;
                      pendingSeekMsRef.current = null;
                      el.currentTime = Math.max(0, target / 1000);
                      void el.play().catch(() => {});
                    }
                  }}
                  onTimeUpdate={(e) => {
                    const ms = Math.round(e.currentTarget.currentTime * 1000);
                    setCurrentMs(ms);
                    onTimeUpdateMs(ms);
                  }}
                />
              ) : null}
            </div>

            {/* Crisp Stitch-inspired Bottom Playback Bar */}
            <div className="bg-surface border-t border-border px-2.5 py-1.5 flex items-center gap-2.5">
              <button
                type="button"
                onClick={togglePlay}
                aria-label={t("player.playPause")}
                className="text-ink hover:text-accent transition-colors cursor-pointer shrink-0"
              >
                {isPlaying ? (
                  <Pause className="w-3.5 h-3.5" />
                ) : (
                  <Play className="w-3.5 h-3.5" />
                )}
              </button>

              <div
                role="slider"
                tabIndex={0}
                aria-label={t("player.seekTimeline")}
                aria-valuemin={0}
                aria-valuemax={totalMs}
                aria-valuenow={currentMs}
                onClick={(e) => handleScrub(e.clientX, e.currentTarget.getBoundingClientRect())}
                onKeyDown={(e) => {
                  const el = videoRef.current;
                  if (!el) return;
                  if (e.key === "ArrowRight") {
                    el.currentTime = Math.min((totalMs || 0) / 1000, el.currentTime + 5);
                  } else if (e.key === "ArrowLeft") {
                    el.currentTime = Math.max(0, el.currentTime - 5);
                  }
                }}
                className="flex-1 h-1.5 bg-panel rounded-full overflow-hidden cursor-pointer relative"
              >
                <div
                  className="h-full bg-accent rounded-full transition-[width] duration-75"
                  style={{ width: `${progressPct.toFixed(2)}%` }}
                />
              </div>

              <button
                type="button"
                onClick={toggleMute}
                aria-label={t("player.toggleMute")}
                className="text-muted hover:text-ink transition-colors cursor-pointer shrink-0"
              >
                {isMuted ? (
                  <VolumeX className="w-3.5 h-3.5" />
                ) : (
                  <Volume2 className="w-3.5 h-3.5" />
                )}
              </button>

              <span className="font-mono text-xs text-ink tabular-nums shrink-0">
                {formatMs(currentMs)} / {formatMs(totalMs)}
              </span>
            </div>
          </div>
        )}
      </div>
    );
  },
);
