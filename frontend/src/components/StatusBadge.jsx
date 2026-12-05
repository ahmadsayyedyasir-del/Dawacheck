import { useLang } from "../i18n/lang.jsx";

// Every status the backend can send, coloured RED / AMBER / GREY only. The words live in i18n/strings.js.
// There is no green and no all-clear verdict (SPEC safety rule 1).
const STATUS_TONE = {
  ALERT_MATCH: "red",
  POSSIBLE_MATCH: "amber",
  NO_ALERT_FOUND: "grey",
  UNREADABLE: "amber",
  EXPIRED: "red",
  EXPIRES_SOON: "amber",
  OK: "grey",
  UNKNOWN: "amber", // SPEC 8.8 decision: an unread expiry is never grey
  MATCHES_READING: "grey",
  SAME_GENERIC_DIFFERENT_BRAND: "amber",
  STRENGTH_DIFFERS: "red",
  CHECK_WITH_PHARMACIST: "amber",
  NOT_FOUND_IN_PACKS: "amber",
  NOT_ON_PRESCRIPTION: "amber",
  RED: "red",
  AMBER: "amber",
  GREY: "grey",
};

export const TONE = {
  red: "border-red/40 bg-red-wash text-red",
  amber: "border-amber/50 bg-amber-wash text-amber-ink",
  grey: "border-grey/30 bg-grey-wash text-grey",
};
export const INK = { red: "text-red", amber: "text-amber-ink", grey: "text-grey" };

// The thick bar at the start of a result slip (use with border-s-[6px]); it moves to the right in Urdu.
// Full class names written out, so Tailwind finds them.
export const BAR = {
  red: "border-l-red rtl:border-l-border rtl:border-r-red",
  amber: "border-l-amber rtl:border-l-border rtl:border-r-amber",
  grey: "border-l-grey rtl:border-l-border rtl:border-r-grey",
};

export function toneOf(status) {
  return STATUS_TONE[status] || "amber";
}

// The most serious tone among several statuses (red > amber > grey). Unknown statuses count as amber.
export function worstTone(statuses) {
  const tones = statuses.filter(Boolean).map(toneOf);
  if (tones.includes("red")) return "red";
  if (tones.includes("amber")) return "amber";
  return "grey";
}

// Colour is never the only signal: each tone also has its own shape (square, diamond, circle).
export function ToneMark({ tone, className = "size-2.5" }) {
  const shape = {
    red: "bg-red",
    amber: "bg-amber rotate-45 scale-90",
    grey: "bg-grey rounded-full",
  }[tone];
  return <span aria-hidden="true" className={`inline-block shrink-0 ${shape} ${className}`} />;
}

// The words for a line status. "Same medicine, different brand" needs a brand: when none was read on the
// paired pack, it says "Brand not read" instead (same amber tone; the backend status is unchanged).
export function statusKey(status, pack) {
  if (status === "SAME_GENERIC_DIFFERENT_BRAND" && pack && !(pack.brand_name || "").trim()) return "status.BRAND_NOT_READ";
  return `status.${status}`;
}

// `pack`: the pack paired with this line, if any (only used to word SAME_GENERIC_DIFFERENT_BRAND).
export default function StatusBadge({ status, pack }) {
  const { t } = useLang();
  const tone = toneOf(status);
  const label = STATUS_TONE[status] ? t(statusKey(status, pack)) : status;
  return (
    <span className={`inline-flex items-center gap-2 rounded-md border px-2.5 py-1 text-sm font-semibold ${TONE[tone]}`}>
      <ToneMark tone={tone} className="size-2" />
      {label}
    </span>
  );
}
