// The backend's validation errors look like
//   "body.products.0.product_name: String should have at least 1 character; body.source_checked: ..."
// That is fine for a developer but not for a reviewer. This turns each part into a plain sentence.
// Messages that are already plain (e.g. "Product 1 (Betawis-G): batch number has a character ...") are kept.
const FIELD = {
  product_name: "add the product name",
  generic_name: "check the generic name",
  manufacturer: "check the manufacturer",
  classification: "choose a classification",
  reason: "add the reason from the DRAP notice",
  batch_nos: "add at least one batch number",
  include: "tick or untick \"Save this product's batches\"",
};

const RAW = /^(body|query|path)(\.[\w-]+)*: /;

function explain(part) {
  const [loc, ...rest] = part.split(": ");
  const msg = rest.join(": ");
  const keys = loc.split(".").slice(1); // drop "body"

  if (keys[0] === "products" && keys.length === 1) {
    return /at least 1/i.test(msg) ? "Add at least one product first." : "Check the products.";
  }
  if (keys[0] === "products") {
    const n = Number(keys[1]) + 1;
    const field = keys[2];
    return `Product ${Number.isNaN(n) ? "" : n}: ${FIELD[field] || `check "${(field || "this field").replaceAll("_", " ")}"`}.`;
  }
  if (keys[0] === "reason") return "Write why it is rejected (at least 3 characters).";
  if (keys[0] === "source_checked") return "Tick the box to confirm you compared every batch number with DRAP.";
  if (keys[0] === "alert_no") return "The alert number is missing. Open the DRAP page and check it.";
  if (keys[0] === "alert_date") return "Use a date like 2026-12-04 for the alert date.";
  if (keys[0] === "note") return "The note could not be saved. Shorten it and try again.";
  return "Some details are missing or not in the right format. Check the form and try again.";
}

export default function friendlyError(detail) {
  if (!detail) return "Something went wrong. Try again.";
  const parts = String(detail).split("; ");
  if (!parts.some((p) => RAW.test(p))) return detail;
  const lines = parts.map((p) => (RAW.test(p) ? explain(p) : p));
  return [...new Set(lines)].join(" ");
}
