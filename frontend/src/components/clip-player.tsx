"use client";

import { Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { API_BASE } from "@/lib/api";
import { formatDuration, formatTimecode } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";

interface Props {
  src: string | null;
  startMs?: number | null;
  endMs?: number | null;
  title?: string;
  onTimeChange?: (ms: number) => void;
}

/**
 * Плеер исходника с проигрыванием выделенного фрагмента.
 *
 * Ограничения MVP честные: это не предпросмотр рендера, а исходное видео,
 * открытое на нужных таймкодах. Оверлеи субтитров и кадрирование появятся с рендером.
 */
export function ClipPlayer({ src, startMs, endMs, title, onTimeChange }: Props) {
  const { t } = useI18n();
  const videoRef = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  const [current, setCurrent] = useState(0);

  const absolute = src ? (src.startsWith("http") ? src : `${API_BASE}${src}`) : null;

  useEffect(() => {
    setPlaying(false);
    setCurrent(0);
  }, [absolute]);

  function seekTo(ms: number) {
    const video = videoRef.current;
    if (!video) return;
    video.currentTime = ms / 1000;
    setCurrent(ms);
  }

  async function playFragment() {
    const video = videoRef.current;
    if (!video || startMs == null) return;
    video.currentTime = startMs / 1000;
    try {
      await video.play();
      setPlaying(true);
    } catch {
      setPlaying(false);
    }
  }

  function stop() {
    videoRef.current?.pause();
    setPlaying(false);
  }

  if (!absolute) {
    return (
      <div className="flex h-40 items-center justify-center rounded-xl border border-dashed border-line text-xs text-muted">
        {t("project.player.empty")}
      </div>
    );
  }

  return (
    <div className="space-y-2">
      <div className="overflow-hidden rounded-xl border border-line bg-black">
        <video
          ref={videoRef}
          src={absolute}
          controls
          preload="metadata"
          className="aspect-video w-full"
          onTimeUpdate={(event) => {
            const ms = Math.round(event.currentTarget.currentTime * 1000);
            setCurrent(ms);
            onTimeChange?.(ms);
            if (playing && endMs != null && ms >= endMs) {
              event.currentTarget.pause();
              setPlaying(false);
            }
          }}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
        />
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
        <span className="tabular-nums">{formatTimecode(current)}</span>
        {startMs != null && endMs != null && (
          <span className="tabular-nums">
            · {formatTimecode(startMs)}–{formatTimecode(endMs)} ({formatDuration(endMs - startMs)})
          </span>
        )}
        {title && <span className="truncate text-muted/70">· {title}</span>}
        <div className="ml-auto flex items-center gap-1.5">
          {startMs != null && (
            <>
              <Button size="sm" variant="secondary" onClick={() => seekTo(startMs)}>
                {t("project.player.jump")}
              </Button>
              <Button size="sm" variant={playing ? "ghost" : "primary"} onClick={() => (playing ? stop() : void playFragment())}>
                {playing ? <Pause size={13} /> : <Play size={13} />}
                {playing ? t("project.player.pause") : t("project.player.playFragment")}
              </Button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
