import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

export function formatMs(ms: number): string {
  const safeMs = Math.max(0, Math.floor(ms));
  const totalSec = Math.floor(safeMs / 1000);
  const hours = Math.floor(totalSec / 3600);
  const minutes = Math.floor((totalSec % 3600) / 60);
  const seconds = totalSec % 60;

  const mm = String(minutes).padStart(2, "0");
  const ss = String(seconds).padStart(2, "0");

  if (hours > 0) {
    const hh = String(hours).padStart(2, "0");
    return `${hh}:${mm}:${ss}`;
  }
  return `${mm}:${ss}`;
}

export function parseTimestampToMs(raw: string): number {
  const clean = raw.replace(/^\[|\]$/g, "").trim();
  const parts = clean.split(":").map((part) => Number.parseInt(part, 10));
  if (parts.some((n) => Number.isNaN(n))) {
    return 0;
  }
  if (parts.length === 2) {
    return (parts[0] * 60 + parts[1]) * 1000;
  }
  if (parts.length === 3) {
    return (parts[0] * 3600 + parts[1] * 60 + parts[2]) * 1000;
  }
  return 0;
}

export function apiOrigin(): string {
  if (typeof window !== "undefined" && window.location.protocol === "mygo:") {
    return "http://127.0.0.1:8000";
  }
  return "";
}

export function resolveApiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) {
    return path;
  }
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${apiOrigin()}${normalized}`;
}

export function keyframeUrl(mediaId: string, thumbPath: string): string {
  const normalized = thumbPath.replace(/\\/g, "/");
  const segments = normalized.split("/");
  const filename = segments[segments.length - 1] || normalized;
  return resolveApiUrl(
    `/api/media/${encodeURIComponent(mediaId)}/keyframes/${encodeURIComponent(filename)}`,
  );
}
