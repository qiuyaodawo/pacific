import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { Video } from "lucide-react";
import { api } from "@/lib/api";
import { desktopBridge } from "@/lib/bridge";
import { formatMs } from "@/lib/utils";
import type { MediaAsset } from "@/types/pacific";

export interface VideoPlayerHandle {
  seekTo: (ms: number) => void;
}

export interface VideoPlayerProps {
  media: MediaAsset | null;
  onTimeUpdateMs: (ms: number) => void;
}

export const VideoPlayer = forwardRef<VideoPlayerHandle, VideoPlayerProps>(
  function VideoPlayer({ media, onTimeUpdateMs }, ref) {
    const videoRef = useRef<HTMLVideoElement | null>(null);
    const pendingSeekMsRef = useRef<number | null>(null);
    const [streamUrl, setStreamUrl] = useState<string>("");
    const [currentMs, setCurrentMs] = useState(0);
    const [durationMs, setDurationMs] = useState(0);

    useEffect(() => {
      let cancelled = false;

      async function resolveUrl() {
        if (!media) {
          setStreamUrl("");
          setCurrentMs(0);
          setDurationMs(0);
          return;
        }
        setDurationMs(media.duration_ms || 0);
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

    if (!media) {
      return (
        <div className="border-b border-[#E4E4E7] p-3">
          <div className="aspect-video w-full rounded-md bg-[#F4F4F5] border border-[#E4E4E7] flex flex-col items-center justify-center gap-1.5 text-[#71717A]">
            <Video className="w-5 h-5" />
            <span className="text-xs">Select a video to play</span>
          </div>
        </div>
      );
    }

    return (
      <div className="border-b border-[#E4E4E7] p-3 space-y-1.5">
        <div className="aspect-video w-full rounded-md overflow-hidden bg-[#18181B] border border-[#E4E4E7]">
          {streamUrl ? (
            <video
              ref={videoRef}
              key={streamUrl}
              src={streamUrl}
              controls
              preload="metadata"
              className="w-full h-full object-contain"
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
        <div className="flex items-center justify-between text-xs text-[#71717A]">
          <span className="truncate font-medium text-[#18181B]">{media.title}</span>
          <span className="font-mono tabular-nums shrink-0">
            {formatMs(currentMs)} / {formatMs(durationMs || media.duration_ms)}
          </span>
        </div>
      </div>
    );
  },
);
