"use client";

import { useCallback, useEffect, useMemo, useRef } from "react";
import type { DetectionResult, RuleTrigger } from "@/types";
import { drawDetectionOverlay } from "@/lib/overlay";
import { cn } from "@/lib/utils";

interface MediaOverlayProps {
  src: string;
  mediaType: "video" | "image";
  detections: DetectionResult[];
  events: RuleTrigger[];
  className?: string;
}

interface DetectionGroup {
  timestamp: number;
  detections: DetectionResult[];
}

/** Cap so portrait / 4K uploads don't blow up the analysis panel. */
const MAX_DISPLAY_HEIGHT_CSS = "min(70vh, 560px)";
const MATCH_TOLERANCE_SECONDS = 0.4;

export function MediaOverlay({
  src,
  mediaType,
  detections,
  events,
  className,
}: MediaOverlayProps) {
  const mediaRef = useRef<HTMLVideoElement | HTMLImageElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  const groups = useMemo<DetectionGroup[]>(() => {
    const byTimestamp = new Map<number, DetectionResult[]>();
    for (const detection of detections) {
      const key = Math.round(detection.timestamp * 100) / 100;
      const rows = byTimestamp.get(key);
      if (rows) rows.push(detection);
      else byTimestamp.set(key, [detection]);
    }
    return [...byTimestamp.entries()]
      .map(([timestamp, rows]) => ({ timestamp, detections: rows }))
      .sort((a, b) => a.timestamp - b.timestamp);
  }, [detections]);

  const groupAt = useCallback(
    (time: number): DetectionGroup | null => {
      if (groups.length === 0) return null;
      if (mediaType === "image") return groups[0];

      let nearest: DetectionGroup | null = null;
      let nearestDistance = Number.POSITIVE_INFINITY;
      for (const group of groups) {
        const distance = Math.abs(group.timestamp - time);
        if (distance < nearestDistance) {
          nearest = group;
          nearestDistance = distance;
        }
      }
      return nearestDistance <= MATCH_TOLERANCE_SECONDS ? nearest : null;
    },
    [groups, mediaType],
  );

  const draw = useCallback(() => {
    const media = mediaRef.current;
    const canvas = canvasRef.current;
    if (!media || !canvas) return;

    const sourceWidth =
      mediaType === "video"
        ? (media as HTMLVideoElement).videoWidth
        : (media as HTMLImageElement).naturalWidth;
    const sourceHeight =
      mediaType === "video"
        ? (media as HTMLVideoElement).videoHeight
        : (media as HTMLImageElement).naturalHeight;
    if (!sourceWidth || !sourceHeight) return;

    // Bitmap = source pixels. CSS box = media box. Wrapper hugs the media, so
    // there is no letterbox mismatch between picture and boxes.
    if (canvas.width !== sourceWidth || canvas.height !== sourceHeight) {
      canvas.width = sourceWidth;
      canvas.height = sourceHeight;
    }

    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const rect = media.getBoundingClientRect();
    const time =
      mediaType === "video" ? (media as HTMLVideoElement).currentTime : 0;
    const group = groupAt(time);

    // Transparent overlay on the same box as the media — boxes stay glued to
    // the picture while native controls remain visible underneath.
    drawDetectionOverlay(
      ctx,
      sourceWidth,
      sourceHeight,
      Math.max(1, rect.width),
      Math.max(1, rect.height),
      group?.detections ?? [],
      events,
      group?.timestamp ?? time,
    );
  }, [events, groupAt, mediaType]);

  useEffect(() => {
    const media = mediaRef.current;
    if (!media) return;

    let frame = 0;
    const cancel = () => {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
    };
    const loop = () => {
      draw();
      frame = requestAnimationFrame(loop);
    };
    const onLoaded = () => draw();
    const onPlay = () => {
      cancel();
      loop();
    };
    const onPause = () => {
      cancel();
      draw();
    };

    if (mediaType === "video") {
      const video = media as HTMLVideoElement;
      video.addEventListener("loadedmetadata", onLoaded);
      video.addEventListener("loadeddata", onLoaded);
      video.addEventListener("play", onPlay);
      video.addEventListener("pause", onPause);
      video.addEventListener("seeked", draw);
      video.addEventListener("timeupdate", draw);
      if (video.readyState >= 2) onLoaded();
      if (!video.paused) loop();
    } else {
      const image = media as HTMLImageElement;
      image.addEventListener("load", onLoaded);
      if (image.complete) onLoaded();
    }

    const observer = new ResizeObserver(() => draw());
    observer.observe(media);

    return () => {
      cancel();
      observer.disconnect();
      if (mediaType === "video") {
        const video = media as HTMLVideoElement;
        video.removeEventListener("loadedmetadata", onLoaded);
        video.removeEventListener("loadeddata", onLoaded);
        video.removeEventListener("play", onPlay);
        video.removeEventListener("pause", onPause);
        video.removeEventListener("seeked", draw);
        video.removeEventListener("timeupdate", draw);
      } else {
        (media as HTMLImageElement).removeEventListener("load", onLoaded);
      }
    };
  }, [draw, mediaType, src]);

  return (
    <div
      className={cn(
        "flex w-full justify-center rounded-xl border border-border bg-neutral-950",
        className,
      )}
    >
      {/*
        Hug the media’s own aspect (no forced full-width 16:9 stage). Cap height
        so large source resolutions stay watchable in the report panel.
      */}
      <div
        className="relative max-w-full"
        style={{ maxHeight: MAX_DISPLAY_HEIGHT_CSS, maxWidth: "960px" }}
      >
        {mediaType === "video" ? (
          <video
            ref={mediaRef as React.RefObject<HTMLVideoElement>}
            src={src}
            controls
            playsInline
            className="block h-auto max-w-full"
            style={{ maxHeight: MAX_DISPLAY_HEIGHT_CSS }}
          />
        ) : (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            ref={mediaRef as React.RefObject<HTMLImageElement>}
            src={src}
            alt="Detection result"
            className="block h-auto max-w-full"
            style={{ maxHeight: MAX_DISPLAY_HEIGHT_CSS }}
          />
        )}
        {/*
          Canvas stacks on the same box as the media. pointer-events-none keeps
          native video controls usable; compositing paints boxes into the frame.
        */}
        <canvas
          ref={canvasRef}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 h-full w-full"
        />
      </div>
    </div>
  );
}
