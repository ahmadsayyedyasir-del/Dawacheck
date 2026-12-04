import { useEffect, useRef, useState } from "react";
import { speakCheck } from "../api.js";

// Plays the Urdu schedule (POST /speak). Any failure, 501 included: the button goes away and a small grey
// note says "Audio not available". The Urdu text stays on screen; audio is optional (SPEC 7.6).
export default function AudioButton({ checkId }) {
  const [state, setState] = useState("idle"); // idle | loading | playing | unavailable
  const urlRef = useRef(null);
  const audioRef = useRef(null);

  useEffect(
    () => () => {
      audioRef.current?.pause();
      if (urlRef.current) URL.revokeObjectURL(urlRef.current);
    },
    [],
  );

  async function play() {
    if (state === "playing") {
      audioRef.current?.pause();
      setState("idle");
      return;
    }
    if (!urlRef.current) {
      setState("loading");
      const res = await speakCheck(checkId);
      if (!res.blob) {
        setState("unavailable");
        return;
      }
      urlRef.current = URL.createObjectURL(res.blob);
    }
    const audio = audioRef.current || new Audio(urlRef.current);
    audioRef.current = audio;
    audio.onended = () => setState("idle");
    audio.currentTime = 0;
    try {
      await audio.play();
      setState("playing");
    } catch {
      setState("unavailable");
    }
  }

  if (state === "unavailable") {
    return <p className="mt-2 text-sm text-grey">Audio not available</p>;
  }
  return (
    <button
      type="button"
      onClick={play}
      disabled={state === "loading"}
      className="mt-3 rounded-md border-2 border-ink px-4 py-2 font-print font-bold disabled:opacity-60"
    >
      {state === "loading" ? "Loading audio…" : state === "playing" ? "Stop" : "Play in Urdu"}
    </button>
  );
}
