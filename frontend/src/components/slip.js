// Which medicine goes on the printed slip, and which stamp it gets. Only reads the statuses Python decided.
import { worstTone } from "./StatusBadge.jsx";

// The stamp says what is wrong, in words. It is never a positive or "approved" mark.
export const STAMP_TONE = {
  DRAP_ALERT: "red",
  EXPIRED: "red",
  STRENGTH: "red",
  NOT_READABLE: "amber",
  CHECK: "amber",
  ASK: "grey",
};
const RANK = Object.keys(STAMP_TONE);

export function stampFor(statuses) {
  const s = new Set(statuses.filter(Boolean));
  if (s.has("ALERT_MATCH")) return "DRAP_ALERT";
  if (s.has("EXPIRED")) return "EXPIRED";
  if (s.has("STRENGTH_DIFFERS")) return "STRENGTH";
  if (s.has("UNREADABLE")) return "NOT_READABLE";
  if (worstTone([...s]) === "amber") return "CHECK";
  return "ASK";
}

export const itemStatuses = (item) => [item.status, item.pack?.alert_status, item.pack?.expiry_status];

// One row per prescription line, plus one per extra pack (compare), or one per pack (packs only).
export function resultItems(result) {
  if (result.mode === "compare") {
    const { compare, lines, packs } = result.check;
    const lineById = Object.fromEntries(lines.map((l) => [l.id, l]));
    const packById = Object.fromEntries(packs.map((p) => [p.id, p]));
    return [
      ...compare.results.map((r) => ({
        key: `l${r.line_id}`,
        line: lineById[r.line_id],
        pack: packById[r.pack_id] || null,
        status: r.status,
        reason: r.reason,
        result: r,
      })),
      ...compare.extra_packs
        .filter((x) => packById[x.pack_id])
        .map((x) => ({ key: `p${x.pack_id}`, line: null, pack: packById[x.pack_id], status: x.status, reason: x.reason })),
    ];
  }
  return (result.packs || []).map((p) => ({ key: `p${p.id}`, line: null, pack: p, status: null, reason: null }));
}

const NOT_SAFE = /\s*This does not mean the medicine is safe\.?/i;
export const withoutNotSafe = (note) => (note || "").replace(NOT_SAFE, "").trim();

export function withStrength(name, strength) {
  const flat = (v) => (v || "").toLowerCase().replace(/\s+/g, "");
  return strength && name && !flat(name).includes(flat(strength)) ? `${name} ${strength}` : name;
}

// The plain-English reason that explains the stamp, taken from Python's own notes.
export function whyFor(stamp, item) {
  const p = item.pack;
  const amber = (st) => st && worstTone([st]) === "amber";
  switch (stamp) {
    case "DRAP_ALERT":
    case "NOT_READABLE":
      return p?.alert_note;
    case "EXPIRED":
      return p?.expiry_note;
    case "STRENGTH":
      return item.reason;
    case "CHECK":
      if (amber(item.status)) return item.reason;
      if (amber(p?.alert_status)) return p.alert_note;
      return p?.expiry_note;
    default:
      return item.reason || p?.alert_note;
  }
}

// The most serious item of a result, ready to print. null when there is nothing to print.
export function pickSlip(result) {
  const items = resultItems(result);
  if (!items.length) return null;
  const ranked = items
    .map((item) => ({ item, stamp: stampFor(itemStatuses(item)) }))
    .sort((a, b) => RANK.indexOf(a.stamp) - RANK.indexOf(b.stamp));
  const { item, stamp } = ranked[0];
  const p = item.pack;
  const name = item.line ? withStrength(item.line.drug_text, item.line.strength) : withStrength(p?.brand_name || p?.generic_name, p?.strength);
  const alert = p?.alert && (p.alert_status === "ALERT_MATCH" || p.alert_status === "POSSIBLE_MATCH") ? p.alert : null;
  return {
    stamp,
    tone: STAMP_TONE[stamp],
    name: name || null,
    batch: p?.batch_no || null,
    expiry: p?.exp_raw || null,
    alert,
    why: withoutNotSafe(whyFor(stamp, item)) || null,
    noAlertFound: p?.alert_status === "NO_ALERT_FOUND",
    urdu: item.result?.schedule_ur || null,
    imageIndex: p ? p.image_index : 0,
  };
}
