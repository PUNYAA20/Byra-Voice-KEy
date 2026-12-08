// BYRA VoiceKey frontend. Plain JavaScript, no build step.
const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
let CONFIG = { languages: {}, demo_mode: false, high_value_inr: 10000 };
let challenge = null;
let adminPin = "";

const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

// ------------------------------------------------------------ navigation
function go(view) {
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === view));
  $$("nav button").forEach((b) => b.classList.toggle("on", b.dataset.go === view));
  if (view === "admin" && adminPin) loadAdmin();
  window.scrollTo(0, 0);
}
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-go]");
  if (t) go(t.dataset.go);
});

// ------------------------------------------------------------ helpers
async function api(path, opts = {}) {
  const r = await fetch(path, opts);
  let body = {};
  try { body = await r.json(); } catch (_) {}
  if (!r.ok) throw new Error(body?.error?.message || `Request failed (${r.status})`);
  return body;
}
function msg(el, text, kind = "info") { el.innerHTML = `<div class="msg ${kind}">${esc(text)}</div>`; }
function speak(text, langCode) {
  if (!("speechSynthesis" in window)) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = langCode; u.rate = 0.8;
  speechSynthesis.speak(u);
}

// ------------------------------------------------------------ interface language (EN / ಕನ್ನಡ / हिंदी)
// The whole interface switches, not just the prompts. English is read from the page itself; Kannada and Hindi
// below were written for this demo and should be proofread by native speakers before real use.
const I18N = {
  kn: {
    "nav.enrol": "ನೋಂದಣಿ", "nav.verify": "ಪರಿಶೀಲನೆ", "nav.admin": "ಸಿಬ್ಬಂದಿ",
    "hero.t1": "ನಿಮ್ಮ ಧ್ವನಿ. ನಿಮ್ಮ ಗುರುತು.", "hero.t2": "ಬೆರಳಚ್ಚು ಬೇಕಿಲ್ಲ.",
    "hero.lead": "ಅನೇಕ ಹಿರಿಯರು ಮತ್ತು ಕೂಲಿ ಕಾರ್ಮಿಕರ ಬೆರಳಚ್ಚು ಸರಿಯಾಗಿ ಓದಲಾಗುವುದಿಲ್ಲ, ಹಾಗಾಗಿ ಪಿಂಚಣಿ ಪಡೆಯಲು ಅಥವಾ ಹಣ ಪಾವತಿ ದೃಢಪಡಿಸಲು ಕಷ್ಟವಾಗುತ್ತದೆ. VoiceKey ಮೂಲಕ ಅವರು ತಮ್ಮದೇ ಭಾಷೆಯಲ್ಲಿ ಮಾತನಾಡಿ ಗುರುತು ದೃಢಪಡಿಸಬಹುದು. ಧ್ವನಿ ಪರಿಶೀಲನೆ ಆಗದಿದ್ದರೆ OTP ಅಥವಾ ಸಿಬ್ಬಂದಿಯ ಸಹಾಯ ಇದೆ.",
    "chip.explain": "ಪ್ರತಿ ನಿರ್ಧಾರಕ್ಕೂ ಕಾರಣ ತೋರಿಸುತ್ತದೆ", "chip.noaudio": "ಧ್ವನಿ ರೆಕಾರ್ಡಿಂಗ್ ಉಳಿಸುವುದಿಲ್ಲ",
    "cta.verify": "ನಿಮ್ಮ ಧ್ವನಿಯಿಂದ ಪರಿಶೀಲಿಸಿ", "cta.enrol": "ನೋಂದಣಿ ಮಾಡಿ", "orb.match": "ಧ್ವನಿ ಹೊಂದಿಕೆಯಾಗಿದೆ",
    "stat.lang": "ಭಾಷೆಗಳು: ಕನ್ನಡ, ಹಿಂದಿ, ಇಂಗ್ಲಿಷ್", "stat.checks.b": "3 ಪರಿಶೀಲನೆ", "stat.checks": "ಪ್ರತಿ ಪ್ರಯತ್ನದಲ್ಲೂ: ಧ್ವನಿ, AI ಧ್ವನಿ, ಇಂದಿನ ಸಂಖ್ಯೆ",
    "stat.code.b": "2 ನಿಮಿಷ", "stat.code": "ಒಮ್ಮೆ ಮಾತ್ರ ಬಳಸುವ ಮಾತಿನ ಸಂಖ್ಯೆ", "stat.audio": "ಉಳಿಸಿದ ಧ್ವನಿ ರೆಕಾರ್ಡಿಂಗ್‌ಗಳು",
    "card1.t": "ಸೇವಾ ಕೇಂದ್ರದಲ್ಲಿ ನೋಂದಣಿ", "card1.p": "ಒಪ್ಪಿಗೆಯ ನಂತರ ಸಿಬ್ಬಂದಿ ಸಣ್ಣ ಓದನ್ನು ರೆಕಾರ್ಡ್ ಮಾಡುತ್ತಾರೆ. Eidos ಧ್ವನಿ ಗುರುತನ್ನು ಉಳಿಸುತ್ತದೆ; ನಾವು ಧ್ವನಿಯನ್ನು ಉಳಿಸುವುದಿಲ್ಲ.",
    "card2.t": "ಧ್ವನಿಯಿಂದ ಪರಿಶೀಲನೆ", "card2.p": "ನಿಮ್ಮ ಹೆಸರು ಮತ್ತು ಒಂದು ಬಾರಿಯ ಸಂಖ್ಯೆಯನ್ನು ನಿಮ್ಮ ಭಾಷೆಯಲ್ಲಿ ಹೇಳಿ. Eidos ಧ್ವನಿಯನ್ನು, Aletheia AI ಧ್ವನಿಯನ್ನು, ನಮ್ಮ ಸರ್ವರ್ ಇಂದಿನ ಸಂಖ್ಯೆಯನ್ನು ಪರಿಶೀಲಿಸುತ್ತದೆ.",
    "card3.t": "ಸಿಬ್ಬಂದಿ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್", "card3.p": "ಸಂಶಯಾಸ್ಪದ ಪ್ರಯತ್ನಗಳನ್ನು ಪರಿಶೀಲಿಸಿ, ಧ್ವನಿಯಿಂದ ಆಗದವರಿಗೆ ಸಹಾಯ ಮಾಡಿ, ಭಾಷೆಗಳ ನಡುವೆ ಫಲಿತಾಂಶ ಹೋಲಿಸಿ.",
    "principle": "ಧ್ವನಿ ಪರಿಶೀಲನೆ ವಿಫಲವಾದರೆ ಬೇರೆ ದಾರಿ ಇದೆ. ಧ್ವನಿ ಫಲಿತಾಂಶದಿಂದ ಮಾತ್ರ ಯಾರಿಗೂ ಸೇವೆ ನಿರಾಕರಿಸುವುದಿಲ್ಲ.",
    "en.h2": "ವ್ಯಕ್ತಿಯ ನೋಂದಣಿ", "en.sub": "ಬ್ಯಾಂಕ್ ಅಥವಾ ಸೇವಾ ಕೇಂದ್ರದಲ್ಲಿ, ಸಿಬ್ಬಂದಿಯ ಸಹಾಯದಿಂದ, ಒಮ್ಮೆ ಮಾತ್ರ.",
    "en.id": "ಫಲಾನುಭವಿ / ಖಾತೆ ಐಡಿ", "en.name": "ಹೆಸರು (ಸಿಬ್ಬಂದಿಗೆ ಕಾಣುತ್ತದೆ)", "en.lang": "ಆದ್ಯತೆಯ ಭಾಷೆ",
    "en.consent": "ಗುರುತು ದೃಢೀಕರಣಕ್ಕಾಗಿ ತಮ್ಮ ಧ್ವನಿಯನ್ನು ರೆಕಾರ್ಡ್ ಮಾಡಲು ಈ ವ್ಯಕ್ತಿ ಒಪ್ಪುತ್ತಾರೆ. ಯಾವಾಗ ಬೇಕಾದರೂ ಅಳಿಸಲು ಕೇಳಬಹುದು. ಈ ಆ್ಯಪ್ ಧ್ವನಿಯನ್ನು ಉಳಿಸುವುದಿಲ್ಲ.",
    "en.read": "ಇದನ್ನು ಜೋರಾಗಿ ಓದಲು ಹೇಳಿ (ಸುಮಾರು 20 ಸೆಕೆಂಡ್):", "en.newtext": "↻ ಬೇರೆ ಪಠ್ಯ ತೋರಿಸಿ",
    "rec.start": "ರೆಕಾರ್ಡಿಂಗ್ ಪ್ರಾರಂಭಿಸಿ", "rec.speak": "ಮಾತನಾಡಲು ಪ್ರಾರಂಭಿಸಿ", "rec.listen": "ಕೇಳುತ್ತಿದೆ… ಈಗ ಮಾತನಾಡಿ",
    "rec.tap": "ಮುಗಿದಾಗ ಒತ್ತಿ", "rec.again": "ಮತ್ತೆ ರೆಕಾರ್ಡ್ ಮಾಡಿ", "rec.recording": "ರೆಕಾರ್ಡ್ ಆಗುತ್ತಿದೆ… ನಿಲ್ಲಿಸಲು ಒತ್ತಿ",
    "v.what": "ನೀವು ಏನು ಮಾಡಬೇಕು?", "v.pension": "ಮಾಸಿಕ ಪಿಂಚಣಿ", "v.pension.s": "ಪಿಂಚಣಿ ಮುಂದುವರಿಯಲು ನೀವೇ ಎಂದು ದೃಢಪಡಿಸಿ",
    "v.transfer": "ಬ್ಯಾಂಕ್ ವರ್ಗಾವಣೆ", "v.transfer.s": "ನಿಮ್ಮ ಖಾತೆಯಿಂದ ಪಾವತಿಯನ್ನು ದೃಢಪಡಿಸಿ", "v.amount": "ಮೊತ್ತ (₹)",
    "v.id": "ನಿಮ್ಮ ಐಡಿ", "v.lang": "ಭಾಷೆ", "v.df": "AI ಧ್ವನಿಯೇ ಎಂದು ಸಹ ಪರಿಶೀಲಿಸಿ", "v.df.s": "(ದೊಡ್ಡ ಮೊತ್ತದ ವರ್ಗಾವಣೆಗೆ ಯಾವಾಗಲೂ)",
    "v.get": "ನನ್ನ ಸಂಖ್ಯೆ ಪಡೆಯಿರಿ", "v.hint": "<b>ನನ್ನ ಸಂಖ್ಯೆ ಪಡೆಯಿರಿ</b> ಒತ್ತಿ. ಚಿತ್ರ ಪರಿಶೀಲನೆಯ ನಂತರ ನಿಮ್ಮ ಸಂಖ್ಯೆ ಕಾಣಿಸುತ್ತದೆ; ಅದನ್ನು ಹೇಳಲು 6 ಸೆಕೆಂಡ್ ಇದೆ.",
    "why": "ಈ ನಿರ್ಧಾರ ಏಕೆ",
  },
  hi: {
    "nav.enrol": "नामांकन", "nav.verify": "सत्यापन", "nav.admin": "स्टाफ़",
    "hero.t1": "आपकी आवाज़. आपकी पहचान.", "hero.t2": "फ़िंगरप्रिंट की ज़रूरत नहीं.",
    "hero.lead": "कई बुज़ुर्गों और मज़दूरों के फ़िंगरप्रिंट ठीक से नहीं पढ़े जाते, इसलिए पेंशन लेना या भुगतान की पुष्टि करना मुश्किल हो जाता है। VoiceKey से वे अपनी भाषा में बोलकर अपनी पहचान की पुष्टि कर सकते हैं। आवाज़ से पुष्टि न हो तो OTP या स्टाफ़ की मदद मिलती है।",
    "chip.explain": "हर फ़ैसले का कारण बताता है", "chip.noaudio": "आवाज़ की रिकॉर्डिंग नहीं रखी जाती",
    "cta.verify": "अपनी आवाज़ से सत्यापन करें", "cta.enrol": "नामांकन करें", "orb.match": "आवाज़ मेल खाती है",
    "stat.lang": "भाषाएँ: कन्नड़, हिंदी, अंग्रेज़ी", "stat.checks.b": "3 जाँच", "stat.checks": "हर प्रयास में: आवाज़, AI आवाज़, आज का कोड",
    "stat.code.b": "2 मिनट", "stat.code": "एक बार इस्तेमाल होने वाला बोला गया कोड", "stat.audio": "रखी गई आवाज़ रिकॉर्डिंग",
    "card1.t": "सेवा केंद्र पर नामांकन", "card1.p": "सहमति के बाद स्टाफ़ एक छोटा पाठ रिकॉर्ड करता है। Eidos आवाज़ की पहचान रखता है; हम ऑडियो नहीं रखते।",
    "card2.t": "आवाज़ से सत्यापन", "card2.p": "अपना नाम और एक बार का कोड अपनी भाषा में बोलें। Eidos आवाज़ जाँचता है, Aletheia AI आवाज़ जाँचता है, और हमारा सर्वर आज का कोड जाँचता है।",
    "card3.t": "स्टाफ़ डैशबोर्ड", "card3.p": "संदिग्ध प्रयास देखें, आवाज़ से सत्यापन न हो पाने वालों की मदद करें, और भाषाओं के नतीजों की तुलना करें।",
    "principle": "आवाज़ से पुष्टि न हो तो दूसरा तरीका है। सिर्फ़ आवाज़ के नतीजे की वजह से किसी को सेवा से मना नहीं किया जाता।",
    "en.h2": "व्यक्ति का नामांकन", "en.sub": "बैंक या सेवा केंद्र पर, स्टाफ़ की मदद से, सिर्फ़ एक बार।",
    "en.id": "लाभार्थी / खाता आईडी", "en.name": "नाम (स्टाफ़ को दिखेगा)", "en.lang": "पसंदीदा भाषा",
    "en.consent": "यह व्यक्ति पहचान की पुष्टि के लिए अपनी आवाज़ रिकॉर्ड करने की सहमति देता है। वे कभी भी इसे हटाने को कह सकते हैं। यह ऐप ऑडियो नहीं रखता।",
    "en.read": "इसे ज़ोर से पढ़ने को कहें (लगभग 20 सेकंड):", "en.newtext": "↻ दूसरा पाठ दिखाएँ",
    "rec.start": "रिकॉर्डिंग शुरू करें", "rec.speak": "बोलना शुरू करें", "rec.listen": "सुन रहे हैं… अब बोलिए",
    "rec.tap": "पूरा होने पर दबाएँ", "rec.again": "फिर से रिकॉर्ड करें", "rec.recording": "रिकॉर्डिंग… रोकने के लिए दबाएँ",
    "v.what": "आप क्या करना चाहते हैं?", "v.pension": "मासिक पेंशन", "v.pension.s": "पेंशन जारी रहे, इसके लिए पुष्टि करें कि आप ही हैं",
    "v.transfer": "बैंक ट्रांसफ़र", "v.transfer.s": "अपने खाते से भुगतान की पुष्टि करें", "v.amount": "राशि (₹)",
    "v.id": "आपकी आईडी", "v.lang": "भाषा", "v.df": "AI से बनी आवाज़ की भी जाँच करें", "v.df.s": "(बड़ी रकम के ट्रांसफ़र पर हमेशा)",
    "v.get": "मेरा कोड पाएँ", "v.hint": "<b>मेरा कोड पाएँ</b> दबाएँ। तस्वीर वाली जाँच के बाद आपका कोड दिखेगा; उसे बोलने के लिए 6 सेकंड हैं।",
    "why": "यह फ़ैसला क्यों",
  },
};
const EN = { "rec.listen": "Listening… speak now", "rec.tap": "Tap when finished", "rec.again": "Record again",
  "rec.recording": "Recording… tap to stop", "rec.speak": "Start speaking", "why": "Why this decision",
  "v.get": "Get my code", "v.needid": "Enter your ID first.",
  "v.notenrolled": "This ID is not enrolled on this system. Verification will fail; please enrol first.",
  "v.getnew": "Press “Get my code” to start again.",
  "cap.title": "First, type the characters you see in the picture.", "cap.alt": "Picture with characters to type",
  "cap.ph": "Type the characters", "cap.go": "Show my code", "cap.new": "Show a different picture",
  "cap.note": "When your code appears, recording starts at once. You have {s} seconds to say it.",
  "cap.speaknow": "Speak now: you have {s} seconds.", "rec.saynow": "Listening… Say the numbers now.",
  "rec.notsent": "Not sent to Eidos, so nothing was charged. Please press “Get my code” for a new code." };
Object.assign(I18N.kn, {
  "v.needid": "ಮೊದಲು ನಿಮ್ಮ ಐಡಿ ನಮೂದಿಸಿ.", "v.notenrolled": "ಈ ಐಡಿ ನೋಂದಣಿಯಾಗಿಲ್ಲ. ಮೊದಲು ನೋಂದಣಿ ಮಾಡಿ.",
  "v.getnew": "ಮತ್ತೆ ಪ್ರಾರಂಭಿಸಲು “ನನ್ನ ಸಂಖ್ಯೆ ಪಡೆಯಿರಿ” ಒತ್ತಿ.",
  "cap.title": "ಮೊದಲು, ಚಿತ್ರದಲ್ಲಿರುವ ಅಕ್ಷರಗಳನ್ನು ಟೈಪ್ ಮಾಡಿ.", "cap.alt": "ಟೈಪ್ ಮಾಡಬೇಕಾದ ಅಕ್ಷರಗಳಿರುವ ಚಿತ್ರ",
  "cap.ph": "ಅಕ್ಷರಗಳನ್ನು ಟೈಪ್ ಮಾಡಿ", "cap.go": "ನನ್ನ ಸಂಖ್ಯೆ ತೋರಿಸಿ", "cap.new": "ಬೇರೆ ಚಿತ್ರ ತೋರಿಸಿ",
  "cap.note": "ಸಂಖ್ಯೆ ಕಾಣಿಸಿದ ತಕ್ಷಣ ರೆಕಾರ್ಡಿಂಗ್ ಶುರುವಾಗುತ್ತದೆ. ಹೇಳಲು ನಿಮಗೆ {s} ಸೆಕೆಂಡ್ ಇದೆ.",
  "cap.speaknow": "ಈಗ ಮಾತನಾಡಿ: ನಿಮಗೆ {s} ಸೆಕೆಂಡ್ ಇದೆ.", "rec.saynow": "ಕೇಳುತ್ತಿದೆ… ಈಗ ಅಂಕೆಗಳನ್ನು ಹೇಳಿ.",
  "rec.notsent": "Eidos ಗೆ ಕಳುಹಿಸಿಲ್ಲ, ಯಾವುದೇ ಶುಲ್ಕವಿಲ್ಲ. ಹೊಸ ಸಂಖ್ಯೆಗಾಗಿ “ನನ್ನ ಸಂಖ್ಯೆ ಪಡೆಯಿರಿ” ಒತ್ತಿ.",
});
Object.assign(I18N.hi, {
  "v.needid": "पहले अपनी आईडी डालें।", "v.notenrolled": "यह आईडी नामांकित नहीं है। पहले नामांकन करें।",
  "v.getnew": "फिर से शुरू करने के लिए “मेरा कोड पाएँ” दबाएँ।",
  "cap.title": "पहले, तस्वीर में दिख रहे अक्षर टाइप करें।", "cap.alt": "टाइप करने के लिए अक्षरों वाली तस्वीर",
  "cap.ph": "अक्षर टाइप करें", "cap.go": "मेरा कोड दिखाएँ", "cap.new": "दूसरी तस्वीर दिखाएँ",
  "cap.note": "कोड दिखते ही रिकॉर्डिंग शुरू हो जाएगी। उसे बोलने के लिए आपके पास {s} सेकंड हैं।",
  "cap.speaknow": "अब बोलिए: आपके पास {s} सेकंड हैं।", "rec.saynow": "सुन रहे हैं… अब अंक बोलिए।",
  "rec.notsent": "Eidos को नहीं भेजा गया, कोई शुल्क नहीं लगा। नए कोड के लिए “मेरा कोड पाएँ” दबाएँ।",
});
let UI = "en";
const t = (k) => (I18N[UI] && I18N[UI][k]) || EN[k] || k;
function applyLang(lang, syncSpeech = true) {
  UI = I18N[lang] ? lang : "en";
  document.documentElement.lang = UI;
  $$("[data-i18n]").forEach((el) => {
    if (el.dataset.en == null) el.dataset.en = el.textContent;
    el.textContent = UI === "en" ? el.dataset.en : (I18N[UI][el.dataset.i18n] ?? el.dataset.en);
  });
  $$("[data-i18n-html]").forEach((el) => {
    if (el.dataset.en == null) el.dataset.en = el.innerHTML;
    el.innerHTML = UI === "en" ? el.dataset.en : (I18N[UI][el.dataset.i18nHtml] ?? el.dataset.en);  // trusted, static strings only
  });
  $$(".langsw button").forEach((b) => b.classList.toggle("on", b.dataset.ui === UI));
  // The person's speaking language follows the interface language.
  if (syncSpeech) for (const sel of ["#enLang", "#vLang"]) { const s = $(sel); if (s && [...s.options].some((o) => o.value === UI)) s.value = UI; }
  if ($("#enLang") && $("#enLang").options.length) loadPassage();
  try { localStorage.setItem("byra.ui", UI); } catch (_) {}
}
document.addEventListener("click", (e) => { const b = e.target.closest("[data-ui]"); if (b) applyLang(b.dataset.ui, true); });

// ------------------------------------------------------------ recorder
// Records from the mic. Optionally runs the browser's speech recogniser at the
// same time so we can check that the person said today's code.
function pickMime() {
  const opts = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
  for (const m of opts) if (window.MediaRecorder && MediaRecorder.isTypeSupported(m)) return m;
  return "";
}
function extFor(mime) { return mime.includes("mp4") ? "m4a" : mime.includes("ogg") ? "ogg" : "webm"; }

async function record({ root, minSec, maxSec, speechLang, onTranscript }) {
  const btn = root.querySelector(".rec-btn"), label = btn.querySelector(".t");
  const fill = root.querySelector(".meter-fill"), timer = root.querySelector(".timer");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
  const mime = pickMime();
  const rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
  const chunks = [];
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);

  // level meter
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const an = ctx.createAnalyser(); an.fftSize = 512;
  ctx.createMediaStreamSource(stream).connect(an);
  const buf = new Uint8Array(an.fftSize);
  let raf;
  // Same measurements as the WAV recorder, for the audio pre-check before enrolment is sent.
  const frames = []; let qNoise = 0.01, qVoiced = 0, qClip = 0, qTotal = 0, qLast = performance.now(); const qStart = qLast;
  const draw = () => {
    an.getByteTimeDomainData(buf);
    let peak = 0, s = 0;
    for (const v of buf) { const x = (v - 128) / 128; peak = Math.max(peak, Math.abs(v - 128)); s += x * x; if (v <= 1 || v >= 254) qClip++; }
    qTotal += buf.length;
    const rms = Math.sqrt(s / buf.length), now = performance.now(), dt = (now - qLast) / 1000; qLast = now;
    frames.push(rms);
    if (now - qStart < 600) qNoise = Math.max(qNoise * 0.9 + rms * 0.1, 0.002);
    else if (rms > Math.max(qNoise * 3, 0.015)) qVoiced += dt;
    fill.style.width = Math.min(100, (peak / 128) * 160) + "%";
    raf = requestAnimationFrame(draw);
  };
  draw();

  // speech recognition (Chrome/Edge). Optional.
  let recog = null, finalText = "", recogEnded = Promise.resolve();
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (speechLang && SR) {
    recog = new SR();
    recog.lang = speechLang; recog.continuous = true; recog.interimResults = true;
    recog.onresult = (ev) => {
      let interim = "";
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        if (ev.results[i].isFinal) finalText += " " + ev.results[i][0].transcript;
        else interim += " " + ev.results[i][0].transcript;
      }
      onTranscript && onTranscript((finalText + interim).trim());
    };
    recogEnded = new Promise((res) => { recog.onend = res; recog.onerror = res; });
    try { recog.start(); } catch (_) { recog = null; recogEnded = Promise.resolve(); }
  }

  rec.start(250);
  const t0 = Date.now();
  btn.classList.add("on"); label.textContent = t("rec.recording");
  btn.disabled = true; // can't stop before the minimum
  const needTxt = timer.querySelector("small")?.outerHTML || "";

  return await new Promise((resolve) => {
    let stopped = false;
    const tick = setInterval(() => {
      const s = Math.floor((Date.now() - t0) / 1000);
      timer.innerHTML = `${s}s ${needTxt}`;
      if (s >= minSec) btn.disabled = false;
      if (s >= maxSec) stop();
    }, 200);
    async function stop() {
      if (stopped) return; stopped = true;
      clearInterval(tick); cancelAnimationFrame(raf);
      btn.onclick = null;
      const seconds = (Date.now() - t0) / 1000;
      const done = new Promise((r) => (rec.onstop = r));
      rec.stop();
      if (recog) { try { recog.stop(); } catch (_) {} }
      await done;
      await Promise.race([recogEnded, new Promise((r) => setTimeout(r, 1500))]);
      stream.getTracks().forEach((t) => t.stop()); ctx.close();
      btn.classList.remove("on"); btn.disabled = false; label.textContent = t("rec.again"); fill.style.width = "0";
      const type = mime || "audio/webm";
      const quality = audioQuality({ frames, voiced: qVoiced, clipRatio: qTotal ? qClip / qTotal : 0, minSpeech: 8, kind: "enrol" });
      resolve({ blob: new Blob(chunks, { type }), filename: `rec.${extFor(type)}`, seconds,
        transcript: recog ? finalText.trim() : null, quality });
    }
    btn.onclick = stop;
  });
}

// ------------------------------------------------------------ audio quality pre-check
// Runs in the browser on every recording BEFORE anything is sent to Eidos, so a bad take costs no credits and
// the person gets a plain tip at once. frames = per-frame RMS levels; voiced = seconds of speech we detected.
function audioQuality({ frames, voiced, clipRatio, minSpeech, kind }) {
  const sorted = [...frames].sort((a, b) => a - b);
  const noise = Math.max(sorted[Math.floor(sorted.length * 0.1)] || 0, 1e-4);
  const loud = sorted.slice(Math.floor(sorted.length * 0.7));
  const speech = loud.length ? Math.sqrt(loud.reduce((a, v) => a + v * v, 0) / loud.length) : 0;
  const snr = Math.round(20 * Math.log10(Math.max(speech, 1e-4) / noise));
  const issues = [];
  if (voiced < minSpeech) issues.push({ k: "speech", block: true, tip: kind === "enrol"
    ? `We heard only ${voiced.toFixed(1)} s of speech. Please read the whole passage aloud.`
    : "We heard very little speech. Say your name, then all five numbers." });
  if (speech < 0.015) issues.push({ k: "level", block: true, tip: "Very quiet. Hold the microphone closer and speak a little louder." });
  if (clipRatio > 0.08) issues.push({ k: "level", block: true, tip: "Too loud and distorted. Move the microphone a little further away." });
  else if (clipRatio > 0.02) issues.push({ k: "level", block: false, tip: "A little loud. Next time, hold the microphone slightly further away." });
  if (snr < 5) issues.push({ k: "noise", block: true, tip: "Too much background noise. Please move somewhere quieter." });
  else if (snr < 10) issues.push({ k: "noise", block: false, tip: "Some background noise. A quieter spot gives a more reliable check." });
  return { snr, voiced, clipRatio, speech, issues, ok: !issues.some((i) => i.block) };
}
function qualityHtml(q) {
  const has = (k) => q.issues.find((i) => i.k === k);
  const chip = (k, label) => { const i = has(k); return `<span class="qchip ${i ? (i.block ? "bad" : "warn") : "ok"}">${i ? (i.block ? "✕" : "!") : "✓"} ${label}</span>`; };
  return `<div class="qa"><span class="qa-t">Audio check</span>${chip("speech", `Speech ${q.voiced.toFixed(1)} s`)}${chip("noise", `Clarity ${q.snr} dB`)}${chip("level", "Level")}</div>` +
    (q.issues.length ? `<ul class="qa-tips">${q.issues.map((i) => `<li>${esc(i.tip)}</li>`).join("")}</ul>` : "");
}

// WAV recorder for verification. Captures 16 kHz mono PCM in the browser (no codec, no server ffmpeg),
// so the server can run speech-to-text on exactly the audio Eidos checks. Stops by itself ~1.2 s after
// the person finishes speaking: elderly users don't have to find a stop button, and the trailing
// silence stops the recogniser from dropping the last digit (smoke test: 4/8 -> 8/8).
function encodeWav(f32, sr) {
  const b = new ArrayBuffer(44 + f32.length * 2), v = new DataView(b);
  const w = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  w(0, "RIFF"); v.setUint32(4, 36 + f32.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, sr, true);
  v.setUint32(28, sr * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data");
  v.setUint32(40, f32.length * 2, true);
  for (let i = 0; i < f32.length; i++) v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, f32[i])) * 0x7fff, true);
  return new Blob([b], { type: "audio/wav" });
}

// G.711 mu-law (what phone networks carry; /v1/stream?encoding=mulaw). Standard bias/clip table.
function mulaw(f32) {
  const out = new Uint8Array(f32.length);
  for (let i = 0; i < f32.length; i++) {
    let s = Math.max(-32768, Math.min(32767, Math.round(f32[i] * 32767)));
    const sign = s < 0 ? 0x80 : 0; if (sign) s = -s;
    if (s > 32635) s = 32635; s += 0x84;
    let exp = 7; for (let m = 0x4000; (s & m) === 0 && exp > 0; exp--, m >>= 1);
    out[i] = ~(sign | (exp << 4) | ((s >> (exp + 3)) & 0x0f)) & 0xff;
  }
  return out;
}

async function recordWav({ root, minSec, maxSec, silenceSec = 1.2, minVoiced = 1.5, sampleRate = 16000, onChunk }) {
  const btn = root.querySelector(".rec-btn"), label = btn.querySelector(".t");
  const fill = root.querySelector(".meter-fill"), timer = root.querySelector(".timer");
  const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
  let ctx;
  try { ctx = new AudioContext({ sampleRate }); } catch (_) { ctx = new AudioContext(); }
  if (ctx.sampleRate !== sampleRate && onChunk) throw new Error(`This browser cannot record at ${sampleRate} Hz.`);
  const src = ctx.createMediaStreamSource(stream);
  const proc = ctx.createScriptProcessor(sampleRate <= 8000 ? 1024 : 2048, 1, 1);
  const chunks = [], frames = [];
  let noise = 0.01, voiced = 0, lastVoice = 0, started = performance.now(), clipped = 0, total = 0;
  proc.onaudioprocess = (e) => {
    const d = e.inputBuffer.getChannelData(0);
    chunks.push(new Float32Array(d));
    if (onChunk) onChunk(d);
    let s = 0; for (let i = 0; i < d.length; i++) { s += d[i] * d[i]; if (Math.abs(d[i]) > 0.98) clipped++; }
    total += d.length;
    const rms = Math.sqrt(s / d.length);
    frames.push(rms);
    fill.style.width = Math.min(100, rms * 900) + "%";
    const el = (performance.now() - started) / 1000;  // not "t": that name is the translation function
    if (el < 0.6) noise = Math.max(noise * 0.9 + rms * 0.1, 0.002);      // learn the room's noise floor
    else if (rms > Math.max(noise * 3, 0.015)) { voiced += d.length / ctx.sampleRate; lastVoice = el; }
  };
  src.connect(proc); proc.connect(ctx.destination);
  btn.classList.add("on"); label.textContent = t("rec.listen"); btn.disabled = true;
  const needTxt = timer.querySelector("small")?.outerHTML || "";

  return await new Promise((resolve) => {
    let stopped = false;
    const tick = setInterval(() => {
      const el = (performance.now() - started) / 1000;  // not "t": that name is the translation function
      timer.innerHTML = `${Math.floor(el)}s ${needTxt}`;
      if (el >= minSec) { btn.disabled = false; label.textContent = t("rec.tap"); }
      const quietFor = el - lastVoice;
      if (el >= minSec && voiced > minVoiced && quietFor >= silenceSec) stop("silence");
      if (el >= minSec && voiced > 1.5 && quietFor >= 4) stop("silence");  // short answer: don't hold the line until maxSec
      if (el >= maxSec) stop("max");
    }, 100);
    async function stop(why) {
      if (stopped) return; stopped = true;
      clearInterval(tick); btn.onclick = null;
      proc.disconnect(); src.disconnect(); stream.getTracks().forEach((t) => t.stop());
      const n = chunks.reduce((a, c) => a + c.length, 0), all = new Float32Array(n);
      let o = 0; for (const c of chunks) { all.set(c, o); o += c.length; }
      const sr = ctx.sampleRate; await ctx.close();
      btn.classList.remove("on"); btn.disabled = false; label.textContent = t("rec.again"); fill.style.width = "0";
      const quality = audioQuality({ frames, voiced, clipRatio: total ? clipped / total : 0, minSpeech: 1.2, kind: "verify" });
      resolve({ blob: encodeWav(all, sr), filename: "rec.wav", seconds: n / sr, voicedSeconds: voiced, stoppedBy: why, quality });
    }
    btn.onclick = () => stop("button");
  });
}

// ------------------------------------------------------------ init
async function init() {
  CONFIG = await api("/api/config");
  $("#demoBanner").classList.toggle("hidden", !CONFIG.demo_mode);
  $("#mockWrap").classList.toggle("hidden", !CONFIG.demo_mode);
  for (const sel of ["#enLang", "#vLang"]) {
    $(sel).innerHTML = Object.entries(CONFIG.languages)
      .map(([k, v]) => `<option value="${k}">${esc(v.label)}</option>`).join("");
  }
  $("#enLang").value = "kn"; $("#vLang").value = "kn";
  let savedUi = "en"; try { savedUi = localStorage.getItem("byra.ui") || "en"; } catch (_) {}
  applyLang(savedUi, savedUi !== "en");
  $("#hvNote").textContent = `Transfers of ₹${CONFIG.high_value_inr.toLocaleString("en-IN")} or more always get the AI-voice check.`;
  loadPassage();
}
async function loadPassage() {
  // New random text each time: per enrolment, per extra sample, or on request.
  const avoid = encodeURIComponent($("#enPassage").textContent || "");
  const { text } = await api(`/api/passage?lang=${$("#enLang").value}&avoid=${avoid}`);
  $("#enPassage").textContent = text;
}
$("#enLang").addEventListener("change", loadPassage);
$("#enNewText").addEventListener("click", loadPassage);
// A different person starts: give them fresh text too.
$("#enId").addEventListener("change", loadPassage);

// ------------------------------------------------------------ enrol
function enrolFields() {
  const id = $("#enId").value.trim();
  if (!id) throw new Error("Enter the person's ID first.");
  if (!$("#enConsent").checked) throw new Error("Tick the consent box first. We never record without consent.");
  return id;
}
async function sendEnrol(blob, filename) {
  const fd = new FormData();
  fd.append("speaker_id", $("#enId").value.trim());
  fd.append("display_name", $("#enName").value.trim());
  fd.append("language", $("#enLang").value);
  fd.append("consent", $("#enConsent").checked ? "yes" : "no");
  fd.append("file", blob, filename);
  msg($("#enOut"), "Sending to Eidos…");
  try {
    const r = await api("/api/enroll", { method: "POST", body: fd });
    msg($("#enOut"), r.message, "ok");
    loadPassage();  // next sample reads something different
    const n = r.speaker?.samples || 1;
    $("#enSamples").innerHTML = Array.from({ length: n }, (_, i) => `<span class="pill">✓ Sample ${i + 1}</span>`).join("") +
      (r.quality ? `<p class="small muted">Eidos heard ${r.quality.speech_seconds}s of speech in ${r.quality.duration_seconds}s.</p>` : "");
  } catch (e) { msg($("#enOut"), e.message, "bad"); }
}
$("#enRecBtn").addEventListener("click", async function handler(ev) {
  if (this.classList.contains("on")) return; // stop handled inside record()
  try { enrolFields(); } catch (e) { return msg($("#enOut"), e.message, "bad"); }
  $("#enOut").innerHTML = "";
  try {
    const r = await record({ root: $("#enRec"), minSec: 20, maxSec: 50 });
    $("#enQa").innerHTML = qualityHtml(r.quality);
    if (!r.quality.ok) return msg($("#enOut"), "Not sent to Eidos, so nothing was charged. Please record again.", "bad");
    await sendEnrol(r.blob, r.filename);
  } catch (e) { msg($("#enOut"), "Microphone problem: " + e.message, "bad"); }
});

// ------------------------------------------------------------ verify
$$("input[name=purpose]").forEach((r) => r.addEventListener("change", () => {
  $("#amtWrap").classList.toggle("hidden", purpose() !== "transfer");
}));
const purpose = () => document.querySelector("input[name=purpose]:checked").value;

const channel = () => document.querySelector("input[name=channel]:checked").value;

// Step 1 "Get my code": the server makes a code but keeps it hidden behind a picture CAPTCHA.
// Step 2 the CAPTCHA is solved: the code appears and recording starts AT ONCE, for at most `window_s` seconds
// (6 by default). The server rejects answers that arrive later, so a voice-cloning tool has almost no time.
let expiryTimer;
async function getCode() {
  const id = $("#vId").value.trim();
  if (!id) return alert(t("v.needid"));
  $("#vResult").classList.add("hidden");
  $("#vCall").classList.add("hidden"); $("#vCall").innerHTML = "";
  // Ask for the microphone now, so a permission pop-up can't eat into the 6-second window later.
  try { const s = await navigator.mediaDevices.getUserMedia({ audio: true }); s.getTracks().forEach((tr) => tr.stop()); }
  catch (e) { return alert("We need the microphone to check your voice. Please allow it and try again."); }
  const phone = channel() === "phone";
  try {
    challenge = await api(phone ? "/api/phone/start" : "/api/challenge", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ speaker_id: id, language: $("#vLang").value,
        mock_outcome: CONFIG.demo_mode ? $("#vMock").value : undefined }) });
    challenge.phone = phone;
  } catch (e) { return alert(e.message); }
  $("#vRec").classList.add("hidden"); $("#vHeard").classList.add("hidden"); $("#vQa").classList.add("hidden");
  $("#vStaffWrap").classList.add("hidden");
  clearInterval(expiryTimer);
  if (challenge.captcha) showCaptcha(); else showCode(false);
}
$("#vGetCode").addEventListener("click", getCode);

function greeting() {
  const hello = challenge.display_name ? `<p class="muted">Namaskara, ${esc(challenge.display_name)}</p>` : "";
  const warn = challenge.known_user ? "" : `<p class="msg bad">${esc(t("v.notenrolled"))}</p>`;
  return hello + warn;
}
function showCaptcha(errText) {
  $("#vChallenge").className = "challenge";
  $("#vChallenge").innerHTML = `${greeting()}
    <p class="prompt">${esc(t("cap.title"))}</p>
    <img class="captcha-img" id="capImg" src="${challenge.captcha}" alt="${esc(t("cap.alt"))}" width="240" height="84">
    <div class="caprow"><input id="capIn" autocomplete="off" autocapitalize="characters" spellcheck="false" maxlength="8"
        placeholder="${esc(t("cap.ph"))}" aria-label="${esc(t("cap.title"))}">
      <button class="primary" type="button" id="capGo">${esc(t("cap.go"))}</button></div>
    <button class="speak" type="button" id="capNew">↻ ${esc(t("cap.new"))}</button>
    ${errText ? `<div class="msg bad">${esc(errText)}</div>` : ""}
    <p class="cap-note">⏱ ${esc(t("cap.note").replace("{s}", challenge.window_s))}</p>`;
  $("#capIn").focus();
  $("#capIn").addEventListener("keydown", (e) => e.key === "Enter" && $("#capGo").click());
  $("#capGo").onclick = revealCode;
  $("#capNew").onclick = async () => {
    try {
      const r = await api("/api/challenge/captcha", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ challenge_id: challenge.challenge_id, speaker_id: $("#vId").value.trim() }) });
      Object.assign(challenge, r); showCaptcha();
    } catch (e) { codeGone(e.message); }
  };
}
async function revealCode() {
  const r = await fetch("/api/challenge/reveal", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ challenge_id: challenge.challenge_id, speaker_id: $("#vId").value.trim(), answer: $("#capIn").value }) });
  const body = await r.json().catch(() => ({}));
  if (r.ok) { Object.assign(challenge, body, { captcha: null, revealed: true }); return showCode(true); }
  if (body.error?.code === "captcha_wrong") { Object.assign(challenge, { captcha: body.captcha }); return showCaptcha(body.error.message); }
  codeGone(body.error?.message || "This code is no longer valid.");
}
function codeGone(text) {
  challenge = null;
  $("#vChallenge").innerHTML = `<div class="msg bad">${esc(text)}</div><p class="muted">${esc(t("v.getnew"))}</p>`;
  $("#vRec").classList.add("hidden");
}
function showCode(autoStart) {
  $("#vChallenge").className = "challenge";
  $("#vChallenge").innerHTML = `${greeting()}
    <p class="prompt">${esc(challenge.prompt)}</p>
    <p class="digits" aria-label="${esc(challenge.digits)}">${String(challenge.digits).replace(/\D/g, "").split("")
      .map((d, i) => `<span style="--i:${i}">${d}</span>`).join("")}</p>
    <p class="words">${esc(challenge.words)}</p>
    ${autoStart ? `<div class="window"><div class="window-bar" style="animation-duration:${challenge.window_s}s"></div></div>
      <p class="expiry" id="expiry">⏱ ${esc(t("cap.speaknow").replace("{s}", challenge.window_s))}</p>` : `<p class="expiry" id="expiry"></p>`}`;
  $("#vRec").classList.remove("hidden");
  $("#vRecBtn .t").textContent = challenge.phone ? "Start the call" : t("rec.speak");
  $("#vRec .timer").innerHTML = `0s <small>/ ${challenge.window_s || 6} s</small>`;
  if (autoStart) startAnswer();   // no extra tap: recording begins the moment the code is shown
}

async function startAnswer() {
  if (!challenge) return;
  window.speechSynthesis?.cancel();
  $("#vHeard").classList.remove("hidden");
  $("#vHeard").textContent = t("rec.saynow");
  if (challenge.phone) return phoneCall();
  try {
    const w = challenge.window_s || 6;
    const r = await recordWav({ root: $("#vRec"), minSec: Math.min(3, w), maxSec: w });
    challenge.answered = true;
    $("#vQa").innerHTML = qualityHtml(r.quality); $("#vQa").classList.remove("hidden");
    if (!r.quality.ok) {   // the window has passed, so this code can't be used again: ask for a new one
      $("#vHeard").textContent = t("rec.notsent");
      challenge = null; $("#vRecBtn .t").textContent = t("v.get");
      return;
    }
    $("#vHeard").textContent = `Recorded ${r.seconds.toFixed(1)} s. Checking your voice and the code…`;
    await sendVerify(r.blob, r.filename, "mic");
    $("#vRecBtn .t").textContent = t("v.get");   // each code works once: the button now asks for a new one
  } catch (e) { alert("Microphone problem: " + e.message); }
}
$("#vRecBtn").addEventListener("click", function () {
  if (this.classList.contains("on")) return;            // while recording, the button stops it (set in recordWav)
  if (!challenge || challenge.answered || challenge.captcha) return getCode();   // used or not yet revealed: new code
  startAnswer();
});

async function sendVerify(blob, filename, source) {
  const fd = new FormData();
  fd.append("speaker_id", $("#vId").value.trim());
  fd.append("challenge_id", challenge.challenge_id);
  fd.append("language", $("#vLang").value);
  fd.append("purpose", purpose());
  fd.append("amount", purpose() === "transfer" ? $("#vAmount").value : "0");
  fd.append("source", source);
  fd.append("detect_deepfake", $("#vDeepfake").checked ? "yes" : "no");
  fd.append("staff_confirmed", $("#vStaff").checked ? "yes" : "no");
  if (CONFIG.demo_mode) fd.append("mock_outcome", $("#vMock").value);
  fd.append("file", blob, filename);
  const box = $("#vResult");
  box.className = "result"; box.innerHTML = `<p>Checking with Eidos…</p>`;
  try {
    const r = await api("/api/verify", { method: "POST", body: fd });
    challenge = null; // single use
    renderResult(r);
  } catch (e) {
    box.className = "result FALLBACK";
    box.innerHTML = `<span class="badge FALLBACK">ERROR</span><h3>${esc(e.message)}</h3>`;
  }
  box.scrollIntoView({ behavior: "smooth" });
}

// ------------------------------------------------------------ phone call (live stream)
// The browser plays the caller on a basic phone: 8 kHz G.711 audio, streamed live to DetectifAI with a
// single-use token from our server. The live messages below are only for display; the decision is made by
// our server, which fetches the stream's result from DetectifAI itself.
function callLog(text, kind = "") {
  const li = document.createElement("li"); li.className = kind;
  li.innerHTML = `<span class="t">${((performance.now() - (callLog.t0 || performance.now())) / 1000).toFixed(1)}s</span> ${esc(text)}`;
  $("#vCall").appendChild(li);
}
async function phoneCall() {
  const box = $("#vCall"); box.classList.remove("hidden"); box.innerHTML = "";
  callLog.t0 = performance.now();
  callLog(`Calling BYRA…${challenge.demo_mode ? "(demo mode: simulated line)" : "(DetectifAI live stream, 8 kHz)"}`);
  let ws, streamId = null, completed = null;
  const done = new Promise((resolve) => {
    ws = new WebSocket(challenge.ws_url); ws.binaryType = "arraybuffer";
    ws.onmessage = (ev) => {
      let m; try { m = JSON.parse(ev.data); } catch (_) { return; }
      if (m.type === "ready") { streamId = m.stream_id; callLog("Line connected. Speak now.", "ok"); }
      else if (m.type === "verification") {
        const r = m.result || {};
        callLog(`Voice check (Eidos)${m.early ? ", early decision" : ""}: ${r.decision === "match" ? "matches the enrolled voice" : "does not match"} ` +
          `(similarity ${Number(r.similarity).toFixed(2)}, after ${r.duration_seconds ?? "?"} s of speech)`, r.decision === "match" ? "ok" : "bad");
      } else if (m.type === "deepfake") {
        callLog(`AI-voice check (Aletheia)${m.early ? ", early" : ""}: ${m.verdict === "fake" ? "signs of AI-generated speech" : "no signs of AI speech"} (score ${Number(m.score).toFixed(2)})`,
          m.verdict === "fake" ? "bad" : "ok");
      } else if (m.type === "completed") {
        completed = m;
        callLog(`Call ended (${m.seconds ?? "?"} s audio, ${m.speech_seconds ?? "?"} s speech). Fetching the final result on our server…`);
        resolve();
      }
      else if (m.type === "error") { callLog(`Line error: ${m.message || m.code}`, "bad"); }
    };
    ws.onclose = () => resolve();
    ws.onerror = () => { callLog("Could not connect the call.", "bad"); resolve(); };
  });
  await new Promise((r) => { if (ws.readyState === 1) r(); else { ws.addEventListener("open", r, { once: true }); ws.addEventListener("close", r, { once: true }); } });
  if (ws.readyState !== 1) { $("#vHeard").textContent = "The call could not be connected. Use the app option or an OTP."; return; }
  let rec;
  try {
    // Live test + DetectifAI docs: on a stream, Eidos decides early only when the match is clear (our genuine
    // 8 kHz caller: at 10 s of speech); otherwise at hang-up, and only if the call had >= 3 s of speech.
    // So don't auto-hang-up before ~3.5 s of voice (the caller can still tap to finish).
    rec = await recordWav({ root: $("#vRec"), minSec: 4, maxSec: 20, minVoiced: 3.5, sampleRate: 8000,
      onChunk: (f32) => { if (ws.readyState === 1) ws.send(mulaw(f32)); } });
  } catch (e) { ws.close(); return alert("Microphone problem: " + e.message); }
  if (ws.readyState === 1) ws.send(JSON.stringify({ type: "stop" }));
  await Promise.race([done, new Promise((r) => setTimeout(r, 15000))]);
  try { ws.close(); } catch (_) {}
  if (!streamId) { $("#vHeard").textContent = "The call dropped before it started. Please try again."; return; }
  $("#vHeard").textContent = `Call lasted ${rec.seconds.toFixed(1)} s. Checking the code and the final result…`;
  const fd = new FormData();
  fd.append("speaker_id", $("#vId").value.trim());
  fd.append("challenge_id", challenge.challenge_id);
  fd.append("stream_id", streamId);
  fd.append("language", $("#vLang").value);
  fd.append("purpose", purpose());
  fd.append("amount", purpose() === "transfer" ? $("#vAmount").value : "0");
  fd.append("file", rec.blob, "call8k.wav");
  const out = $("#vResult");
  out.className = "result"; out.innerHTML = `<p>Getting the result from DetectifAI…</p>`;
  try {
    const r = await api("/api/phone/finish", { method: "POST", body: fd });
    challenge = null;
    renderResult(r);
  } catch (e) {
    out.className = "result FALLBACK";
    out.innerHTML = `<span class="badge FALLBACK">ERROR</span><h3>${esc(e.message)}</h3>`;
  }
  out.scrollIntoView({ behavior: "smooth" });
}

const ICON = { pass: "✓", fail: "✕", warn: "!", skip: "–" };

// "Why this decision": the evidence behind the outcome, drawn from what Eidos/Aletheia and our server returned.
// Positions on a fixed scale; we only draw thresholds the APIs themselves returned (never one of ours).
function explainHtml(r) {
  const e = r.eidos || {}, sp = r.speech || {}, parts = [];
  const pos = (v, lo, hi) => Math.max(0, Math.min(100, ((v - lo) / (hi - lo)) * 100));
  if (e.similarity != null) {
    const ok = e.decision === "match", p = pos(e.similarity, -0.2, 1);
    parts.push(`<div class="xp"><div class="xp-h"><b>Voice match <small>Eidos</small></b>
        <span class="xp-v ${ok ? "good" : "bad"}">${e.similarity.toFixed(2)} · ${ok ? "same voice" : "different voice"}</span></div>
      <div class="gauge"><div class="g-fill ${ok ? "good" : "bad"}" style="width:${p}%"></div>
        ${e.threshold != null ? `<div class="g-tick" style="left:${pos(e.threshold, -0.2, 1)}%"><span>Eidos threshold ${e.threshold}</span></div>` : ""}</div>
      <small class="xp-n">Eidos makes the decision; we never set our own threshold. Similarity is not a percentage.</small></div>`);
  }
  const df = e.deepfake;
  if (df && df.score != null) {
    const fake = df.verdict === "fake";
    parts.push(`<div class="xp"><div class="xp-h"><b>AI-voice check <small>Aletheia</small></b>
        <span class="xp-v ${fake ? "bad" : "good"}">${fake ? "signs of AI speech" : "real human voice"} · ${Number(df.score).toFixed(2)}</span></div>
      <div class="gauge"><div class="g-fill ${fake ? "bad" : "good"}" style="width:${pos(df.score, 0, 1)}%"></div>
        ${df.threshold != null ? `<div class="g-tick" style="left:${pos(df.threshold, 0, 1)}%"><span>Aletheia threshold ${df.threshold}</span></div>` : ""}</div>
      <small class="xp-n">Higher = more likely AI-generated. Evidence, not proof.</small></div>`);
  }
  const exp = sp.expected_digits || [], heard = sp.heard_digits || [];
  if (exp.length) {
    const tile = (d, cls) => `<span class="dt ${cls}">${d}</span>`;
    const heardRow = sp.heard_text == null ? `<span class="mini">speech check unavailable</span>`
      : heard.length ? heard.map((d, i) => tile(d, d === exp[i] ? "same" : "diff")).join("") : `<span class="mini">no digits heard</span>`;
    const st = sp.status === "passed" ? ["good", "all digits match"] : sp.status === "passed_tolerant" ? ["good", "one digit off, allowed"]
      : sp.status === "failed" ? ["bad", "not today’s code"] : ["", "not checked"];
    parts.push(`<div class="xp"><div class="xp-h"><b>Today’s code <small>our server</small></b><span class="xp-v ${st[0]}">${st[1]}</span></div>
      <div class="dcmp"><div><small>Shown</small>${exp.map((d) => tile(d, "exp")).join("")}</div><div><small>Heard</small>${heardRow}</div></div></div>`);
  }
  return parts.length ? `<div class="explain"><p class="explain-t">${esc(t("why"))}</p>${parts.join("")}</div>` : "";
}

function renderResult(r) {
  const box = $("#vResult");
  box.className = `result ${r.outcome}`;
  const lang = $("#vLang").value;
  if (r.speech) {
    const sp = r.speech;
    $("#vHeard").classList.remove("hidden");
    $("#vHeard").textContent = sp.heard_text != null
      ? `Our server heard: “${sp.heard_text || "(no words)"}”`
      : "Speech check unavailable right now. A staff member can confirm the code instead.";
  }
  const checks = r.checks.map((c) => `<li><span class="ic ${c.status}">${ICON[c.status]}</span>
     <div><b>${esc(c.name)}</b><small>${esc(c.detail)}</small></div></li>`).join("");
  let actions = "";
  if (r.outcome === "RETRY") actions = `<button class="primary" id="aRetry">Get a new code and try again</button>
      <button class="secondary" id="aOtp">Use an OTP instead</button><button class="secondary" id="aStaff">Ask a staff member</button>`;
  if (r.outcome === "FALLBACK") actions = `<button class="primary" id="aOtp">Verify with OTP</button>
      <button class="secondary" id="aStaff">Ask a staff member</button><button class="secondary" id="aRetry">Try voice again</button>`;
  if (r.outcome === "FLAG") actions = `<p class="mini">Sent to the staff review queue (attempt #${r.attempt_id}).</p><div id="flagStatus"></div>`;
  const success = r.outcome === "PASS" ? successText() + certButton(r.attempt_id) + voiceStatusHtml(r.voiceprint) + refreshOffer(r.attempt_id, r.voiceprint) : "";
  box.innerHTML = `
    <span class="badge ${r.outcome}">${r.outcome}</span>${r.demo_mode ? ' <span class="mini">simulated (demo mode)</span>' : ""}
    <h3>${esc(r.headline)}</h3>
    ${lang !== "en" ? `<p class="muted">${esc(r.headline_en)}</p>` : ""}
    <p>${esc(r.message)}</p>
    <p class="next">Next: ${esc(r.next_step)}</p>
    ${success}
    <div class="actions">${actions}</div>
    <div id="fbArea"></div>
    ${explainHtml(r)}
    <ul class="checks">${checks}</ul>
    <details class="raw"><summary>What Eidos returned</summary><pre>${esc(JSON.stringify(r.eidos, null, 2))}</pre></details>`;
  speak(r.headline, CONFIG.languages[lang]?.speech_code || "en-IN");
  $("#aRetry") && ($("#aRetry").onclick = getCode);
  $("#aOtp") && ($("#aOtp").onclick = () => startOtp(r.attempt_id));
  $("#aStaff") && ($("#aStaff").onclick = () => askStaff(r.attempt_id));
  if (r.outcome === "FLAG") pollStatus(r.attempt_id);
}
// Voiceprint status the person sees after a PASS: when it was last updated and when the next 2-yearly update is due.
function voiceStatusHtml(vp) {
  if (!vp) return "";
  const state = vp.is_due ? `<span class="vs-pill due">Update due now</span>` : vp.early_update_allowed
    ? `<span class="vs-pill early">Early update approved by staff</span>` : `<span class="vs-pill ok">Up to date</span>`;
  return `<div class="vstatus"><div class="vs-h"><b>Your voiceprint</b>${state}</div>
    <div class="vs-grid"><div><small>Last updated</small><b>${esc(vp.last_update)}</b></div>
      <div><small>Next routine update</small><b>${esc(vp.next_due)}</b></div>
      <div><small>Updates this year</small><b>${vp.updates_this_year}</b></div></div>
    <p class="mini">Voices change with age and illness, so you can update your voiceprint once every ${esc(vp.period)}.
      ${vp.can_self_update ? "" : "Need it sooner? A staff member can approve an early update."}</p></div>`;
}
function certButton(aid) {
  return `<div class="actions"><button class="secondary" type="button" data-cert="${aid}">🧾 Proof-of-life certificate</button></div>`;
}
// Optional, controlled voiceprint update: only right after a voice PASS (when the 2-yearly update is due, or staff
// approved an early one) or after an in-person staff check (vp = null: staff path, always allowed).
function refreshOffer(aid, vp) {
  if (vp && !vp.can_self_update) return "";
  const why = !vp ? "A staff member confirmed you in person, so you can update your voiceprint now."
    : vp.is_due ? `Your voiceprint is ${esc(vp.period)} old: time for its routine update.` : "A staff member approved an early update.";
  return `<details class="alt refresh" open><summary>Update your voiceprint</summary>
    <p class="small">${why} Read the passage below for about 20 seconds. This adds a recording to your voiceprint
      (up to 5) and is recorded in your history.</p>
    <blockquote class="passage" id="rfPassage">${esc($("#enPassage").textContent)}</blockquote>
    <div class="recorder" id="rfRec" data-aid="${aid}">
      <button class="rec-btn" id="rfBtn"><span class="dot"></span> <span class="t">Start reading</span></button>
      <div class="meter"><div class="meter-fill"></div></div><div class="timer">0s <small>/ need 20s</small></div></div>
    <div id="rfOut"></div></details>`;
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("#rfBtn");
  if (!b || b.classList.contains("on")) return;
  const root = $("#rfRec");
  try {
    const r = await record({ root, minSec: 20, maxSec: 50 });
    const fd = new FormData();
    fd.append("speaker_id", $("#vId").value.trim()); fd.append("attempt_id", root.dataset.aid);
    fd.append("file", r.blob, r.filename);
    msg($("#rfOut"), "Updating your voiceprint…");
    const out = await api("/api/voiceprint/refresh", { method: "POST", body: fd });
    msg($("#rfOut"), out.message, "ok");
  } catch (er) { msg($("#rfOut"), er.message, "bad"); }
});

// Proof-of-life certificate: shown in a printable card. The verification code is signed by our server, so the
// pension office can check it (Staff dashboard → Check a certificate) and any change to the details is detected.
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-cert]");
  if (b) {
    try {
      const c = await api(`/api/attempt/${b.dataset.cert}/certificate`), f = c.facts;
      const method = { voice: "Voice (DetectifAI Eidos + Aletheia) and today’s spoken code", otp: "One-time password (fallback)", staff_in_person: "Staff member, in person" }[f.method];
      const what = f.purpose === "transfer" ? `Bank transfer of ₹${Number(f.amount).toLocaleString("en-IN")} approved` : "Proof of life for this month’s pension";
      const m = document.createElement("div"); m.className = "cert-modal";
      m.innerHTML = `<div class="cert" role="dialog" aria-label="Proof-of-life certificate">
        <div class="cert-top"><span class="logo">B</span><div><b>BYRA VoiceKey</b><small>Proof-of-life certificate</small></div>
          ${f.demo_mode ? '<span class="cert-demo">DEMO</span>' : ""}</div>
        <p class="cert-what">${esc(what)}</p>
        <dl><dt>Name</dt><dd>${esc(f.name || "–")}</dd><dt>ID</dt><dd>${esc(f.speaker_id)}</dd>
          <dt>Confirmed by</dt><dd>${esc(method)}</dd><dt>Date</dt><dd>${esc(f.confirmed_at)}</dd>
          <dt>Certificate</dt><dd><b>${esc(f.certificate_id)}</b></dd></dl>
        <div class="cert-code"><small>Verification code</small><b>${esc(c.code)}</b></div>
        <p class="mini">Signed by the BYRA server. Check it at any service centre: Staff dashboard → Check a certificate.
          Any change to the details above makes the code invalid. No voice recording is stored.</p>
        <div class="actions no-print"><button class="primary" type="button" data-print>Print</button><button class="secondary" type="button" data-close>Close</button></div></div>`;
      document.body.appendChild(m);
      m.addEventListener("click", (ev) => {
        if (ev.target === m || ev.target.closest("[data-close]")) m.remove();
        if (ev.target.closest("[data-print]")) window.print();
      });
    } catch (er) { alert(er.message); }
  }
});

function successText() {
  if (purpose() === "transfer") {
    const amt = Number($("#vAmount").value || 0).toLocaleString("en-IN");
    return `<div class="success-box">✓ Mock bank: transfer of <b>₹${amt}</b> released.</div>`;
  }
  return `<div class="success-box">✓ Mock pension office: proof of life recorded for this month. The pension continues.</div>`;
}
async function startOtp(aid) {
  const area = $("#fbArea");
  try {
    const r = await api("/api/fallback/otp", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ attempt_id: aid }) });
    area.innerHTML = `<div class="otpbox">
      <p class="mini">SMS simulator (a real system would send this by SMS to the registered phone number):</p>
      <span class="sms">BYRA: Your one-time code is ${esc(r.sms_simulator)}</span>
      <label>Enter the OTP<input id="otpIn" inputmode="numeric" maxlength="6"></label>
      <button class="primary" id="otpGo">Confirm</button><div id="otpOut"></div></div>`;
    $("#otpGo").onclick = async () => {
      try {
        const v = await api("/api/fallback/otp/verify", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ attempt_id: aid, otp: $("#otpIn").value }) });
        $("#otpOut").innerHTML = `<div class="msg ok">${esc(v.message)}</div>${successText()}${certButton(aid)}`;
      } catch (e) { msg($("#otpOut"), e.message, "bad"); }
    };
  } catch (e) { msg(area, e.message, "bad"); }
}
async function askStaff(aid) {
  try {
    const r = await api("/api/fallback/staff", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ attempt_id: aid }) });
    $("#fbArea").innerHTML = `<div class="msg info">${esc(r.message)}</div><div id="flagStatus"></div>`;
    pollStatus(aid);
  } catch (e) { msg($("#fbArea"), e.message, "bad"); }
}
function pollStatus(aid) {
  const t = setInterval(async () => {
    const el = $("#flagStatus"); if (!el) return clearInterval(t);
    try {
      const s = await api(`/api/attempt/${aid}`);
      if (s.resolution === "staff_approved") { clearInterval(t); el.innerHTML = `<div class="msg ok">A staff member confirmed your identity.</div>${successText()}${certButton(aid)}${voiceStatusHtml(s.voiceprint)}${refreshOffer(aid, null)}`; }
      else if (s.resolution === "staff_rejected") { clearInterval(t); el.innerHTML = `<div class="msg bad">A staff member could not confirm this request. Please visit the counter with your documents.</div>`; }
      else el.innerHTML = `<p class="mini">Waiting for staff review…</p>`;
    } catch (_) {}
  }, 2500);
}

// ------------------------------------------------------------ certificate check (pension office / staff)
$("#certCheck").addEventListener("click", async () => {
  const out = $("#certOut");
  try {
    const r = await api("/api/certificate/verify", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ certificate_id: $("#certId").value, code: $("#certCode").value }) });
    out.innerHTML = r.valid
      ? `<div class="msg ok">✓ Genuine. ${esc(r.facts.name || r.facts.speaker_id)} (${esc(r.facts.speaker_id)}) was confirmed on ${esc(r.facts.confirmed_at)} by ${esc({ voice: "voice", otp: "OTP", staff_in_person: "a staff member in person" }[r.facts.method] || r.facts.method)}.${r.facts.demo_mode ? " (demo mode)" : ""}</div>`
      : `<div class="msg bad">✕ Not valid. The certificate ID or code is wrong, or the details were changed.</div>`;
  } catch (e) { msg(out, e.message, "bad"); }
});

// ------------------------------------------------------------ admin
$("#pinBtn").addEventListener("click", async () => { adminPin = $("#pin").value; await loadAdmin(); });
$("#pin").addEventListener("keydown", (e) => e.key === "Enter" && $("#pinBtn").click());
const COLORS = { PASS: "var(--pass)", RETRY: "var(--retry)", FALLBACK: "var(--fallback)", FLAG: "var(--flag)" };
let adminTimer;

const ago = (ts) => { const s = Math.max(0, Date.now() / 1000 - ts); return s < 60 ? "just now" : s < 3600 ? `${Math.floor(s / 60)} min ago` : `${Math.floor(s / 3600)} h ago`; };
function renderFraud(f) {
  const al = f.alerts || [];
  $("#alerts").innerHTML = al.length ? `<div class="alerts">${al.map((a) => `
    <div class="alert ${a.severity}"><span class="sev">${a.severity === "high" ? "High" : "Medium"}</span>
      <div><b>${esc(a.kind)}</b> · ID ${esc(a.speaker_id)} · ×${a.count} · <span class="mini">${ago(a.last_ts)}</span>
      <div class="mini">${esc(a.text)}</div></div></div>`).join("")}</div>`
    : `<div class="alert calm"><span class="sev">Clear</span><div>No suspicious patterns right now.</div></div>`;
  // Stacked bars of outcomes per time bucket. One series per outcome, fixed order; legend + hover titles + the
  // outcome table above give the same numbers as text, so colour never carries the meaning alone.
  const tl = f.timeline;
  if (!tl || !tl.buckets) { $("#timeline").innerHTML = `<p class="muted">No attempts yet.</p>`; }
  else {
    const K = ["PASS", "RETRY", "FALLBACK", "FLAG"], B = tl.buckets, W = 560, H = 190, pad = 26, bw = (W - pad) / B.length;
    const max = Math.max(1, ...B.map((b) => K.reduce((a, k) => a + b[k], 0)));
    const y = (v) => (v / max) * (H - 34);
    const fmt = (t) => new Date(t * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    let bars = "";
    B.forEach((b, i) => {
      let acc = 0; const x = pad + i * bw + 3, w = Math.max(4, bw - 6), tot = K.reduce((a, k) => a + b[k], 0);
      K.forEach((k) => {
        if (!b[k]) return;
        const h = y(b[k]), top = H - 18 - acc - h;
        bars += `<rect x="${x}" y="${top + 1}" width="${w}" height="${Math.max(1, h - 2)}" rx="3" fill="${COLORS[k]}"><title>${fmt(b.t)} · ${k}: ${b[k]} of ${tot}</title></rect>`;
        acc += h;
      });
      if (i % 3 === 0) bars += `<text x="${x + w / 2}" y="${H - 2}" text-anchor="middle" class="ax">${fmt(b.t)}</text>`;
    });
    const grid = [0.5, 1].map((g) => `<line x1="${pad}" x2="${W}" y1="${H - 18 - y(max * g)}" y2="${H - 18 - y(max * g)}" class="gl"/><text x="${pad - 6}" y="${H - 14 - y(max * g)}" text-anchor="end" class="ax">${Math.round(max * g)}</text>`).join("");
    $("#timeline").innerHTML = `<div class="legend">${K.map((k) => `<span><i style="background:${COLORS[k]}"></i>${k}</span>`).join("")}</div>
      <svg class="tlchart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Attempts per ${tl.step_s / 60}-minute window by outcome">${grid}<line x1="${pad}" x2="${W}" y1="${H - 18}" y2="${H - 18}" class="base"/>${bars}</svg>
      <p class="small muted">${tl.step_s / 60}-minute windows. Hover a bar for exact counts.</p>`;
  }
  const rk = f.risk || [], top = Math.max(1, ...rk.map((r) => r.score));
  $("#riskTable").innerHTML = rk.length ? `<table><tr><th>ID</th><th>Risk</th><th>AI</th><th>Replay</th><th>Mismatch</th></tr>${rk.map((r) => `
    <tr><td>${esc(r.speaker_id)}</td><td><div class="rbar"><i style="width:${(r.score / top) * 100}%"></i><b>${r.score}</b></div></td>
    <td>${r.flags}</td><td>${r.replays}</td><td>${r.no_match}</td></tr>`).join("")}</table>` : `<p class="muted">No risky IDs.</p>`;
}
async function loadAdmin() {
  let s;
  try { s = await api("/api/admin/stats", { headers: { "X-Admin-Pin": adminPin } }); }
  catch (e) { adminPin = ""; return alert(e.message); }
  $("#pinRow").classList.add("hidden"); $("#adminBody").classList.remove("hidden");
  $("#adminNote").textContent = s.demo_mode ? "Demo mode: these attempts used simulated Eidos results." :
    "Live: results from DetectifAI Eidos. Raw audio is not stored; only decisions and scores are logged.";
  const o = s.by_outcome, tot = s.total_attempts || 0;
  const fbUsed = (s.resolutions.otp_verified || 0) + (s.resolutions.staff_approved || 0);
  $("#tiles").innerHTML = [
    ["Enrolled", s.users.length], ["Attempts", tot], ["Passed", o.PASS || 0],
    ["Flagged (AI voice)", o.FLAG || 0], ["Helped by fallback", fbUsed],
  ].map(([k, v]) => `<div class="tile"><b>${v}</b><span>${k}</span></div>`).join("");
  renderFraud(s.fraud || {});
  $("#outcomeBars").innerHTML = ["PASS", "RETRY", "FALLBACK", "FLAG"].map((k) => {
    const n = o[k] || 0, pct = tot ? (n / tot) * 100 : 0;
    return `<div class="bar"><span>${k}</span><div class="track"><div class="fill" style="width:${pct}%;background:${COLORS[k]}"></div></div><b>${n}</b></div>`;
  }).join("") + `<p class="small muted">Average Eidos round trip: ${s.avg_latency_ms ?? "–"} ms</p>`;
  const rows = Object.entries(s.by_language).map(([l, v]) => {
    const pr = v.total ? Math.round(((v.PASS || 0) / v.total) * 100) : 0;
    return `<tr><td>${esc(CONFIG.languages[l]?.label || l)}</td><td>${v.total}</td><td>${pr}%</td><td>${v.RETRY || 0}</td><td>${v.FALLBACK || 0}</td><td>${v.FLAG || 0}</td></tr>`;
  }).join("");
  $("#langTable").innerHTML = rows ? `<table><tr><th>Language</th><th>Attempts</th><th>Passed</th><th>Retry</th><th>Fallback</th><th>Flag</th></tr>${rows}</table>` : `<p class="muted">No attempts yet.</p>`;
  $("#queue").innerHTML = s.queue.length ? `<table><tr><th>#</th><th>Person</th><th>Why</th><th></th></tr>${s.queue.map((a) => `
    <tr><td>${a.id}</td><td>${esc(a.speaker_id)}<div class="mini">${esc(a.purpose)}${a.amount ? " ₹" + a.amount.toLocaleString("en-IN") : ""}</div></td>
    <td><span class="badge ${a.outcome}">${a.outcome}</span><div class="mini">${esc(a.reasons.join(", "))}</div></td>
    <td><button class="primary rowbtn" data-rev="approve" data-id="${a.id}">Approve after ID check</button>
        <button class="secondary rowbtn" data-rev="reject" data-id="${a.id}">Reject</button></td></tr>`).join("")}</table>` : `<p class="muted">Nobody is waiting.</p>`;
  $("#attempts").innerHTML = s.attempts.length ? `<table><tr><th>#</th><th>Time</th><th>Person</th><th>Lang</th><th>Eidos</th><th>AI voice</th><th>Code</th><th>Outcome</th></tr>${s.attempts.map((a) => `
    <tr><td>${a.id}</td><td class="mini">${new Date(a.ts * 1000).toLocaleTimeString()}</td><td>${esc(a.speaker_id)}<div class="mini">${a.source}</div></td><td>${esc(a.language)}</td>
    <td>${esc(a.decision || "–")}<div class="mini">${a.similarity != null ? "sim " + a.similarity.toFixed(2) : ""}</div></td>
    <td>${esc(a.deepfake_verdict || "–")}</td><td>${esc(a.challenge_status)}</td>
    <td><span class="badge ${a.outcome}">${a.outcome}</span><div class="mini">${esc(a.resolution || "")}</div></td></tr>`).join("")}</table>` : `<p class="muted">No attempts yet.</p>`;
  const SPEECH = ["passed", "passed_tolerant", "failed", "unchecked"];
  const sp = Object.entries(s.speech_by_lang_channel || {});
  $("#speechTable").innerHTML = sp.length ? `<table><tr><th>Language / channel</th>${SPEECH.map((k) => `<th>${k.replace("_", " ")}</th>`).join("")}</tr>${sp.map(([k, v]) =>
    `<tr><td>${esc(k)}</td>${SPEECH.map((x) => `<td>${v[x] || 0}</td>`).join("")}</tr>`).join("")}</table>` : `<p class="muted">No attempts yet.</p>`;
  const KIND = { enrolment: "Enrolment", renewal: "2-yearly renewal", early_update: "Early update (staff)", staff_update: "Sample added at counter" };
  const VIA = { service_centre: "service centre", voice_pass: "after voice PASS", staff_in_person: "staff, in person" };
  $("#users").innerHTML = s.users.length ? `<table><tr><th>ID</th><th>Name</th><th>Lang</th><th>Samples</th><th>Recent similarity <small>(not a %)</small></th>
    <th>Voice updates <small>this year / total</small></th><th>Last update · next due</th><th></th></tr>${s.users.map((u) => { const v = u.voiceprint || {}; return `
    <tr><td>${esc(u.speaker_id)}</td><td>${esc(u.display_name)}</td><td>${esc(u.language)}</td><td>${u.samples}</td>
    <td class="mini">${(u.similarity_history || []).map((h) => `<span class="${h.decision === "match" ? "" : "bad"}">${h.similarity.toFixed(2)}</span>`).join(" → ") || "–"}
      ${u.drift_hint ? `<div class="msg info">Voice drifting: consider approving an early update.</div>` : ""}</td>
    <td><b class="vu">${v.updates_this_year ?? 0}</b> / ${v.updates_total ?? 0}
      <details class="vhist"><summary>History</summary><ol>${(v.history || []).map((h) => `<li><b>${esc(h.date)}</b> · ${esc(KIND[h.kind] || h.kind)}
        <span class="mini">${esc(VIA[h.via] || h.via || "")}${h.samples ? ` · ${h.samples} samples` : ""}${h.note ? ` · ${esc(h.note)}` : ""}</span></li>`).join("")}</ol>
        ${Object.keys(v.by_year || {}).length ? `<p class="mini">Per year: ${Object.entries(v.by_year).map(([y, n]) => `${y}: ${n}`).join(" · ")}</p>` : ""}</details></td>
    <td class="mini">${esc(v.last_update || "–")}<br>next: <b>${esc(v.next_due || "–")}</b>
      ${v.is_due ? `<div><span class="vs-pill due">Due</span></div>` : v.early_update_allowed ? `<div><span class="vs-pill early">Early update approved</span></div>` : ""}</td>
    <td><button class="secondary rowbtn" data-early="${esc(u.speaker_id)}" data-allow="${v.early_update_allowed ? 0 : 1}">${v.early_update_allowed ? "Cancel early update" : "Allow early update"}</button>
      <button class="secondary rowbtn" data-del="${esc(u.speaker_id)}">Delete voiceprint</button></td></tr>`; }).join("")}</table>` : `<p class="muted">Nobody enrolled yet.</p>`;
  clearTimeout(adminTimer);
  adminTimer = setTimeout(() => $("#admin").classList.contains("active") && loadAdmin(), 5000);
}
document.addEventListener("click", async (e) => {
  const rev = e.target.closest("[data-rev]"), del = e.target.closest("[data-del]");
  const early = e.target.closest("[data-early]"), exp = e.target.closest("[data-export]");
  try {
    if (early) {
      await api(`/api/admin/speakers/${encodeURIComponent(early.dataset.early)}/early-update`, { method: "POST",
        headers: { "Content-Type": "application/json", "X-Admin-Pin": adminPin }, body: JSON.stringify({ allow: early.dataset.allow === "1" }) });
      loadAdmin();
    }
    if (exp) {
      const r = await fetch(`/api/admin/export/${exp.dataset.export}.csv`, { headers: { "X-Admin-Pin": adminPin } });
      if (!r.ok) throw new Error("Export failed.");
      const a = document.createElement("a"); a.href = URL.createObjectURL(await r.blob());
      a.download = `byra-${exp.dataset.export}-${new Date().toISOString().slice(0, 10)}.csv`; a.click(); URL.revokeObjectURL(a.href);
    }
    if (rev) {
      await api("/api/admin/review", { method: "POST", headers: { "Content-Type": "application/json", "X-Admin-Pin": adminPin },
        body: JSON.stringify({ attempt_id: rev.dataset.id, action: rev.dataset.rev }) });
      loadAdmin();
    }
    if (del && confirm(`Delete the voiceprint for ${del.dataset.del} at DetectifAI and here? They will need to enrol again.`)) {
      await api(`/api/admin/speakers/${encodeURIComponent(del.dataset.del)}`, { method: "DELETE", headers: { "X-Admin-Pin": adminPin } });
      loadAdmin();
    }
  } catch (er) { alert(er.message); }
});

init();
