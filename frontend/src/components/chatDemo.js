// Demo mode answers for the chat assistant: built from the bundled sample check, offline, with no AI.
// A smaller copy of the backend's routes (backend/app/services/assistant.py): emergency, health and medicine
// information questions get fixed replies; questions about the app and greetings get short fixed answers;
// NO_ALERT_FOUND is "no alert found in our verified list"; unreadable values are never guessed; "safe" is never said.

export const HEALTH_EN = "I can't tell this, please ask a pharmacist or doctor.";
export const HEALTH_UR = "میں یہ نہیں بتا سکتا، براہِ کرم فارماسسٹ یا ڈاکٹر سے پوچھیں۔";
export const EMERGENCY_EN =
  "This may be an emergency. Call 1122 now or go to the nearest hospital emergency. Tell the doctor which medicine was taken.";
export const EMERGENCY_UR = "یہ ایمرجنسی ہو سکتی ہے۔ ابھی 1122 پر کال کریں یا قریبی ہسپتال کی ایمرجنسی جائیں۔ ڈاکٹر کو بتائیں کہ کون سی دوا لی گئی۔";
const APP = [
  "DawaCheck reads the photos of your medicine packs and prescription. It checks each batch number against verified DRAP alerts and reads the expiry date. It does not give medical advice. In Demo mode, run a sample and ask me about it.",
  "ڈوا چیک آپ کی دواؤں کے ڈبوں اور نسخے کی تصویریں پڑھتا ہے۔ یہ ہر بیچ نمبر کو تصدیق شدہ ڈریپ الرٹس سے ملاتا ہے اور میعاد کی تاریخ پڑھتا ہے۔ یہ طبی مشورہ نہیں دیتا۔ ڈیمو موڈ میں کوئی نمونہ چلائیں اور اس کے بارے میں پوچھیں۔",
];
const HELLO = [
  "Hello! I can explain this check: the colour, the DRAP alert, the expiry or the prescription.",
  "السلام علیکم! میں اس چیک کے بارے میں بتا سکتا ہوں: رنگ، ڈریپ الرٹ، میعاد یا نسخہ۔",
];

const EMERGENCY = new RegExp(
  [
    "chest pain", "(can'?t|cannot|difficulty|trouble) breath", "not breathing", "unconscious", "faint", "passed out",
    "seizure", "over ?dos", "took too many", "swallowed", "poison", "bleeding", "suicid",
    "see?ne? (mein|me) dard", "saa?ns (nahi|nai|nahin|ruk|band)", "be ?hosh", "\\bdou?ra\\b", "zeh?[ae]r", "khud ?kushi",
    "سینے میں درد", "سانس نہیں", "سانس رک", "بے ہوش", "بیہوش", "دورہ", "زہر", "خودکشی",
  ].join("|"),
  "i",
);
const DRUG_INFO = new RegExp(
  [
    "used? (for|to treat)", "\\buses? of\\b", "side[- ]?effects?", "\\b(mix|combine|interact)", "together with",
    "\\bsa+th\\b.*\\b(le|kha|mila)\\b", "\\b(le|kha) (sakta|sakti|sakte)\\b", "kis (cheez|liye|kaam|bimari)",
    "کس لیے", "کس کام", "سائیڈ ایفیکٹ", "ملا کر",
  ].join("|"),
  "i",
);
const APP_Q = new RegExp(
  [
    "dawa ?ch?e?c?k", "waht is daw", "\\b(what|wat|waht) (can|can'?t|cannot|do|don'?t) (you|u)\\b", "\\b(your|ur) limi?ts?",
    "\\blimitations?\\b", "\\b(who|what) are (you|u)\\b", "how (do|can|should) (i|we) use", "how to use", "\\b(help|hlep)\\b",
    "\\b(aap|ap|tum) (kya|kia) (nahi?n? |nhi |na )?(kar|kr) (sakt|skt)", "kaise use", "madad",
    "ڈوا چیک", "دوا چیک", "کیا کر سکت", "کیا نہیں کر سکت", "کیسے استعمال", "مدد",
  ].join("|"),
  "i",
);
// A concrete check word keeps a question about the check, even if it also asks for help.
const CHECK_Q = /expir|batch|alert|drap|colou?r|\b(red|amber|gr[ae]y)\b|prescri|result|\biski\b|\biska\b|میعاد|بیچ|الرٹ|نسخ|رنگ/i;
const GREETING = /\b(salaam?|assalam|aoa|hello|hi|hey|shukriya|thanks|thank you)\b|السلام|سلام|شکریہ/i;
// "X kya hai?" / "what is X?" about something that is not the app or the check.
const CHECK_WORDS = /expir|batch|alert|drap|colou?r|red|amber|gr[ae]y|prescri|pack|result|this|it\b|iski|iska|ye\b|yeh|dawa ?check|daw|your|name|naam|haal|میعاد|بیچ|الرٹ|نسخ|رنگ|یہ|اس |ڈوا|آپ/i;
function asksWhatMedicineIs(text) {
  const m = text.match(/\b(?:what\s+is|what's|whats|waht\s+is)\s+(.+)$/i) || text.match(/^(.+?)\s+(?:kya|kia)\s+(?:hai|he|h)\b/i)
    || text.match(/^(.+?)\s+کیا\s+(?:ہے|ہیں)/);
  return Boolean(m && !CHECK_WORDS.test(m[1]));
}

const HEALTH = new RegExp(
  [
    "\\bhealth", "\\bsafe", "\\bdos(e|es|age|ing)\\b", "\\b(can|should|may) (i|we) (take|have|eat|stop)\\b",
    "\\bhow (many|much|often)\\b", "\\bside[- ]?effects?\\b", "\\bdiagnos", "\\bdisease\\b", "\\bdo i have\\b",
    "\\b(treat|cure)", "\\bpregnan", "\\ballerg",
    "\\b(sehat|sehet|sihat|sehhat)\\b", "\\bkh[ou]+r[ae]+k\\b", "\\bkitni\\b", "\\bkha (sakta|sakti|sakte)\\b",
    "\\bb[ie]+m[ae]+ri\\b", "\\bil+a+j\\b", "\\bmeh?fooz\\b", "\\bmahfooz\\b",
    "صحت", "خوراک", "کتنی", "بیماری", "علاج", "کھا سکت", "تشخیص", "محفوظ", "حمل",
  ].join("|"),
  "i",
);

export const isHealthQuestion = (text) => HEALTH.test(text || "");

// emergency | health | drug_info | app | smalltalk | check, in the backend's order.
export function demoRoute(text) {
  const s = text || "";
  if (EMERGENCY.test(s)) return "emergency";
  if (HEALTH.test(s)) return "health";
  if (DRUG_INFO.test(s) || asksWhatMedicineIs(s.trim())) return "drug_info";
  if (APP_Q.test(s) && !CHECK_Q.test(s)) return "app";
  if (GREETING.test(s)) return "smalltalk";
  return "check";
}

const COLOUR_UR = { RED: "سرخ", AMBER: "پیلا (امبر)", GREY: "سرمئی" };
const OVERALL = {
  RED: ["Overall: RED. A problem was found. Contact a pharmacist before using this medicine.",
    "مجموعی نتیجہ: سرخ۔ مسئلہ ملا ہے۔ دوا استعمال کرنے سے پہلے فارماسسٹ سے رابطہ کریں۔"],
  AMBER: ["Overall: AMBER. Some things need checking. Ask your pharmacist.",
    "مجموعی نتیجہ: پیلا (امبر)۔ کچھ چیزوں کی جانچ ضروری ہے۔ فارماسسٹ سے پوچھیں۔"],
  GREY: ["Overall: GREY. No problems found in what we could read. Confirm with your pharmacist.",
    "مجموعی نتیجہ: سرمئی۔ جو ہم پڑھ سکے اس میں کوئی مسئلہ نہیں ملا۔ اپنے فارماسسٹ سے تصدیق کریں۔"],
};
const LINE = {
  MATCH: ["matches the pack", "ڈبے سے ملتی ہے"],
  MATCHES_READING: ["matches what we read on the prescription", "نسخے کی تحریر سے ملتی ہے"],
  BRAND_NOT_READ: ["the brand could not be read", "برانڈ پڑھا نہیں جا سکا"],
  SAME_GENERIC_DIFFERENT_BRAND: ["same generic, different brand", "وہی دوا، مختلف برانڈ"],
  STRENGTH_DIFFERS: ["the strength is different from the pack", "طاقت ڈبے سے مختلف ہے"],
  CHECK_WITH_PHARMACIST: ["check with your pharmacist", "فارماسسٹ سے چیک کروائیں"],
  NOT_FOUND_IN_PACKS: ["not found in the packs", "ڈبوں میں نہیں ملی"],
};

function alertText(p, ur) {
  const b = p.batch_no;
  const no = p.alert?.alert_no || "";
  if (!b || p.alert_status === "UNREADABLE") return ur ? "بیچ نمبر پڑھا نہیں جا سکا۔" : "The batch number could not be read.";
  if (p.alert_status === "ALERT_MATCH")
    return ur ? `بیچ ${b} ڈریپ الرٹ ${no} میں شامل ہے۔ استعمال سے پہلے فارماسسٹ سے رابطہ کریں۔`
      : `Batch ${b} is listed in DRAP alert ${no}. Contact a pharmacist before use.`;
  if (p.alert_status === "POSSIBLE_MATCH")
    return ur ? `بیچ ${b} ڈریپ الرٹ ${no} کے ایک بیچ سے ملتا جلتا ہے۔ بیچ نمبر دوبارہ دیکھیں۔`
      : `Batch ${b} is close to one in DRAP alert ${no}. Recheck the batch number.`;
  return ur ? `بیچ ${b}: ہماری تصدیق شدہ فہرست میں کوئی الرٹ نہیں ملا۔` : `Batch ${b}: no alert found in our verified list.`;
}

function expiryText(p, ur) {
  const d = p.exp_date;
  if (!d || p.expiry_status === "UNKNOWN") return ur ? "ایکسپائری کی تاریخ پڑھی نہیں جا سکی۔" : "The expiry date could not be read.";
  if (p.expiry_status === "EXPIRED") return ur ? `میعاد ${d} کو ختم ہو چکی ہے۔` : `Expired on ${d}.`;
  if (p.expiry_status === "EXPIRES_SOON") return ur ? `میعاد ${d} کو ختم ہو رہی ہے (۹۰ دن کے اندر)۔` : `Expires on ${d}, within 90 days.`;
  return ur ? `میعاد: ${d}۔` : `Expiry: ${d}.`;
}

const packLabel = (p) => [p.brand_name || p.generic_name || "unreadable", p.strength].filter(Boolean).join(" ");

// Pack colour from its own statuses (and its prescription line), like report.pack_status in Python.
const RED = ["ALERT_MATCH", "EXPIRED", "STRENGTH_DIFFERS"];
const OK = ["NO_ALERT_FOUND", "OK", "MATCH", "MATCHES_READING", null, undefined];
function packColour(p, lineStatus) {
  const s = [p.alert_status, p.expiry_status, lineStatus];
  if (s.some((x) => RED.includes(x))) return "RED";
  return s.every((x) => OK.includes(x)) ? "GREY" : "AMBER";
}

// intent: "expiry" | "match" | "all"
function summary(check, ur, intent) {
  const out = [];
  const results = check.compare?.results || [];
  const lineStatus = Object.fromEntries(results.filter((r) => r.pack_id).map((r) => [r.pack_id, r.status]));
  if (intent === "all" && OVERALL[check.overall]) out.push(OVERALL[check.overall][ur ? 1 : 0]);
  if (intent !== "match") {
    check.packs.forEach((p, i) => {
      const n = i + 1;
      if (intent === "expiry") {
        out.push(ur ? `ڈبہ ${n} (${packLabel(p)}): ${expiryText(p, true)}` : `Pack ${n} (${packLabel(p)}): ${expiryText(p, false)}`);
        return;
      }
      const c = packColour(p, lineStatus[p.id]);
      out.push(ur
        ? `ڈبہ ${n} (${packLabel(p)}): ${COLOUR_UR[c]}۔ ${alertText(p, true)} ${expiryText(p, true)}`
        : `Pack ${n} (${packLabel(p)}): ${c}. ${alertText(p, false)} ${expiryText(p, false)}`);
    });
  }
  if (intent !== "expiry") {
    const lines = Object.fromEntries((check.lines || []).map((l) => [l.id, l]));
    results.forEach((r) => {
      const l = lines[r.line_id];
      if (!l) return;
      const [en, urt] = LINE[r.status] || LINE.CHECK_WITH_PHARMACIST;
      const name = l.drug_text || "unreadable";
      out.push(ur ? `نسخے کی سطر ${l.line_no} (${name}): ${urt}۔` : `Prescription line ${l.line_no} (${name}): ${en}.`);
    });
    if (!results.length && intent === "match")
      out.push(ur ? "اس چیک میں نسخے سے موازنہ نہیں ہوا۔" : "This check was not compared with a prescription.");
  }
  return out.join("\n");
}

function intentOf(text) {
  const s = (text || "").toLowerCase();
  if (/expir|exp\b|میعاد|ایکسپائر|tareekh|تاریخ/.test(s)) return "expiry";
  if (/prescri|match|نسخ|milti|nuskh/.test(s)) return "match";
  return "all";
}

export function demoReply(check, message, lang) {
  const ur = lang === "ur";
  const route = demoRoute(message);
  if (route === "emergency") return `${EMERGENCY_EN}\n${EMERGENCY_UR}\n\n${HEALTH_EN}\n${HEALTH_UR}`;
  if (route === "health" || route === "drug_info") return `${HEALTH_EN}\n${HEALTH_UR}`;
  if (route === "app") return APP[ur ? 1 : 0];
  if (route === "smalltalk") return HELLO[ur ? 1 : 0];
  if (!check) return ur ? "ڈیمو موڈ میں پہلے کوئی نمونہ چلائیں، پھر اس کے بارے میں پوچھیں۔" : "In Demo mode, run a sample first, then ask about it.";
  return summary(check, ur, intentOf(message));
}

export const demoPhotoReply = (lang) =>
  lang === "ur"
    ? "ڈیمو موڈ میں تصویریں چیک نہیں ہوتیں۔ اپنی تصویر کے لیے \"دوائیں چیک کریں\" استعمال کریں۔"
    : "Photos are not checked in Demo mode. Use Check medicines for your own photo.";
