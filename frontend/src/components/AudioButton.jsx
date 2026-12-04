import { useEffect, useRef, useState } from "react";
import { speakCheck } from "../api.js";
import { btnSecondary } from "./ui.js";
import { useLang } from "../i18n/lang.jsx";

// Plays the Urdu schedule (POST /speak). Any failure, 501 included: the button goes away and a small grey
// note says "Audio not available". The Urdu text stays on screen; audio is optional (SPEC 7.6).
// `src`: Demo mode only. A WAV saved once from real Gemini TTS in public/demo/audio/; no network call.
// If that file is missing, the note says "Audio not in sample data".
export default function AudioButton({ checkId, src, className = "" }) {
  const { t } = useLang();
  const [state, setState] = useState("idle"); // idle | loading | playing | unavailable
  const urlRef = useRef(null);
  const audioRef = useRef(null);

  useEffect(
    () => () => {
      audioRef.current?.pause();
      if (urlRef.current && !src) URL.revokeObjectURL(urlRef.current);
    },
    [src],
  );

  async function play() {
    if (state === "playing") {
      audioRef.current?.pause();
      setState("idle");
      return;
    }
    if (!urlRef.current) {
      if (src) {
        urlRef.current = src;
      } else {
        setState("loading");
        const res = await speakCheck(checkId);
        if (!res.blob) {
          setState("unavailable");
          return;
        }
        urlRef.current = URL.createObjectURL(res.blob);
      }
    }
    const audio = audioRef.current || new Audio(urlRef.current);
    audioRef.current = audio;
    audio.onended = () => setState("idle");
    audio.onerror = () => setState("unavailable");
    audio.currentTime = 0;
    try {
      await audio.play();
      setState("playing");
    } catch {
      setState("unavailable");
    }
  }

  if (state === "unavailable") {
    return (
      <p role="status" className={`py-2 text-sm text-grey ${className}`}>
        {src ? t("audio.notSample") : t("audio.na")}
      </p>
    );
  }
  return (
    <button
      type="button"
      onClick={play}
      disabled={state === "loading"}
      aria-pressed={state === "playing"}
      className={`${btnSecondary} ${className}`}
    >
      <svg aria-hidden="true" viewBox="0 0 20 20" className="size-4" fill="currentColor">
        {state === "playing" ? <path d="M5 4h4v12H5zM11 4h4v12h-4z" /> : <path d="M6 4l10 6-10 6z" />}
      </svg>
      {state === "loading" ? t("audio.loading") : state === "playing" ? t("stop") : t("listen")}
    </button>
  );
}
