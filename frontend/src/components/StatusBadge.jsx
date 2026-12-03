// Every status the backend can send, in plain words, coloured RED / AMBER / GREY only.
// There is no green and no all-clear verdict (SPEC safety rule 1).
const STATUS = {
  ALERT_MATCH: ["red", "Batch is in a DRAP alert"],
  POSSIBLE_MATCH: ["amber", "Batch looks like an alert batch"],
  NO_ALERT_FOUND: ["grey", "No DRAP alert found"],
  UNREADABLE: ["amber", "Batch not readable"],
  EXPIRED: ["red", "Expired"],
  EXPIRES_SOON: ["amber", "Expires within 90 days"],
  OK: ["grey", "Not expired"],
  UNKNOWN: ["amber", "Expiry not readable"],
  MATCHES_READING: ["grey", "Matches the prescription reading"],
  SAME_GENERIC_DIFFERENT_BRAND: ["amber", "Same medicine, different brand"],
  STRENGTH_DIFFERS: ["red", "Strength differs"],
  CHECK_WITH_PHARMACIST: ["amber", "Check with a pharmacist"],
  NOT_FOUND_IN_PACKS: ["amber", "Not found in the packs"],
  NOT_ON_PRESCRIPTION: ["amber", "Not on the prescription"],
  RED: ["red", "Problem found"],
  AMBER: ["amber", "Needs checking"],
  GREY: ["grey", "No problems found in what we could read"],
};

const TONE = {
  red: "bg-red text-sheet",
  amber: "bg-amber-wash text-amber ring-1 ring-inset ring-amber/40",
  grey: "bg-grey-wash text-grey",
};

export function toneOf(status) {
  return (STATUS[status] || ["amber"])[0];
}

export default function StatusBadge({ status }) {
  const [tone, label] = STATUS[status] || ["amber", status];
  return (
    <span className={`inline-flex items-center gap-1.5 rounded px-2 py-1 text-sm font-semibold ${TONE[tone]}`}>
      <span aria-hidden="true">{tone === "red" ? "!" : tone === "amber" ? "?" : "–"}</span>
      {label}
    </span>
  );
}
