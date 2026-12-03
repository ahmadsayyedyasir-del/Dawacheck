import { useState } from "react";
import { addAlert } from "../api.js";

const EMPTY = {
  alert_no: "",
  product_name: "",
  classification: "",
  reason: "",
  batch_nos: "",
  source_url: "",
};

const inputClass = "mt-1 w-full rounded-md border border-rule bg-white px-3 py-2";

export default function AlertForm({ onAdded }) {
  const [form, setForm] = useState(EMPTY);
  const [errors, setErrors] = useState({});
  const [submitError, setSubmitError] = useState("");
  const [saving, setSaving] = useState(false);

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value });
  }

  function validate() {
    const found = {};
    for (const name in form) {
      if (form[name].trim() === "") found[name] = "This field is required.";
    }
    return found;
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitError("");

    const found = validate();
    setErrors(found);
    if (Object.keys(found).length > 0) return;

    const batchList = form.batch_nos
      .split(",")
      .map((b) => b.trim())
      .filter((b) => b !== "");

    setSaving(true);
    const res = await addAlert({
      alert_no: form.alert_no.trim(),
      product_name: form.product_name.trim(),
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
    onAdded();
  }

  const errorText = (name) =>
    errors[name] ? <p className="mt-1 text-sm font-normal text-red">{errors[name]}</p> : null;

  return (
    <form onSubmit={handleSubmit} noValidate className="space-y-4 rounded-lg border border-rule bg-sheet p-4">
      <h2 className="font-print text-xl font-bold">Add a new DRAP alert</h2>

      <label className="block text-sm font-semibold">
        Alert no
        <input name="alert_no" value={form.alert_no} onChange={handleChange} className={inputClass} />
        {errorText("alert_no")}
      </label>

      <label className="block text-sm font-semibold">
        Product name
        <input name="product_name" value={form.product_name} onChange={handleChange} className={inputClass} />
        {errorText("product_name")}
      </label>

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

      <label className="block text-sm font-semibold">
        Reason
        <input name="reason" value={form.reason} onChange={handleChange} className={inputClass} />
        {errorText("reason")}
      </label>

      <label className="block text-sm font-semibold">
        Batch numbers (separate with commas)
        <input name="batch_nos" value={form.batch_nos} onChange={handleChange} className={inputClass} />
        {errorText("batch_nos")}
      </label>

      <label className="block text-sm font-semibold">
        DRAP link
        <input name="source_url" value={form.source_url} onChange={handleChange} className={inputClass} />
        {errorText("source_url")}
      </label>

      {submitError && <p className="text-sm font-semibold text-red">{submitError}</p>}

      <button type="submit" disabled={saving} className="rounded-md bg-ink px-5 py-3 font-semibold text-white">
        {saving ? "Saving..." : "Add alert"}
      </button>
    </form>
  );
}