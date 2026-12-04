import { useState } from "react";
import { addAlert } from "../api.js";
import { btnPrimary, card, h2, input } from "./ui.js";

const EMPTY = {
  alert_no: "",
  alert_date: "",
  product_name: "",
  generic_name: "",
  manufacturer: "",
  classification: "",
  reason: "",
  batch_nos: "",
  source_url: "",
};
const REQUIRED = ["alert_no", "product_name", "classification", "reason", "batch_nos", "source_url"];
const DRAP_URL = /^https?:\/\/(www\.)?dra\.gov\.pk\//i;

const inputClass = input;

export default function AlertForm({ onAdded }) {
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState("");
  const [saved, setSaved] = useState("");
  const [saving, setSaving] = useState(false);

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value });
    setSaved("");
  }

  function validate() {
    const found = {};
    for (const name of REQUIRED) {
      if (form[name].trim() === "") found[name] = "This field is required.";
    }
    if (!found.source_url && !DRAP_URL.test(form.source_url.trim())) {
      found.source_url = "Use the link of the alert page on dra.gov.pk.";
    }
    return found;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitError("");
    setSaved("");

    const found = validate();
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    const batchList = form.batch_nos
      .split(",")
      .map((b) => b.trim())
      .filter((b) => b !== "");
    const optional = (v) => (v.trim() === "" ? null : v.trim());

    setSaving(true);
    const res = await addAlert({
      alert_no: form.alert_no.trim(),
      alert_date: optional(form.alert_date),
      product_name: form.product_name.trim(),
      generic_name: optional(form.generic_name),
      manufacturer: optional(form.manufacturer),
      classification: form.classification,
      reason: form.reason.trim(),
      batch_nos: batchList,
      source_url: form.source_url.trim(),
    });
    setSaving(false);

    if (res.error) {
      setSubmitError(res.detail);
      return;
    }
    setForm(EMPTY);
    setSaved(`Saved alert ${res.alert_no} with ${res.batch_nos.length} batch number(s).`);
    onAdded();
  }

  const errorText = (name) =>
    errors[name] ? <p className="mt-1 text-sm font-normal text-red">{errors[name]}</p> : null;

  const field = (name, label, props = {}) => (
    <label className="block text-sm font-semibold">
      {label}
      <input name={name} value={form[name]} onChange={handleChange} className={inputClass} {...props} />
      {errorText(name)}
    </label>
  );

  return (
    <form onSubmit={handleSubmit} noValidate className={`${card} space-y-4 p-4 sm:p-5`}>
      <h2 className={h2}>Add a new DRAP alert</h2>
      <p className="text-sm text-muted">
        Open the alert on dra.gov.pk and copy the batch numbers exactly as printed there. Today's date is saved as
        the day you checked it.
      </p>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {field("alert_no", "Alert no", { className: `${inputClass} font-mono` })}
        {field("alert_date", "Alert date (optional)", { type: "date" })}
      </div>
      {field("product_name", "Product name")}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {field("generic_name", "Generic name (optional)")}
        {field("manufacturer", "Manufacturer (optional)")}
      </div>

      <label className="block text-sm font-semibold">
        Classification
        <select name="classification" value={form.classification} onChange={handleChange} className={inputClass}>
          <option value="">Choose one</option>
          <option value="falsified">Falsified</option>
          <option value="substandard">Substandard</option>
          <option value="unregistered">Unregistered</option>
          <option value="recall">Recall</option>
        </select>
        {errorText("classification")}
      </label>

      {field("reason", "Reason")}
      {field("batch_nos", "Batch numbers (separate with commas)", { className: `${inputClass} font-mono` })}
      {field("source_url", "DRAP link", { type: "url", placeholder: "https://www.dra.gov.pk/safety_info/…" })}

      {submitError && <p className="text-sm font-semibold text-red">{submitError}</p>}
      {saved && <p role="status" className="text-sm font-semibold">{saved}</p>}

      <button type="submit" disabled={saving} className={btnPrimary}>
        {saving ? "Saving..." : "Add alert"}
      </button>
    </form>
  );
}
