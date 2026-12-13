import { Platform } from "react-native";
import * as Print from "expo-print";
import * as Sharing from "expo-sharing";

import { getRecommendationServiceUrl } from "../../services/recommendationApi";
import { categoryOf } from "../Recommendations/placeLabels";

// Format A4 à 72 PPI (1 px CSS = 1 point)
const A4 = { width: 595, height: 842 };

const PHOTO_TIMEOUT_MS = 10 * 1000;
const PHOTO_CONCURRENCY = 6;

const WEEKDAYS = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
  "September", "October", "November", "December"];
const MEAL_LABELS = { lunch: "Lunch", dinner: "Dinner" };

const escape = (value) =>
  String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

const parseIso = (iso) => {
  const [year, month, day] = iso.split("-").map(Number);
  return new Date(year, month - 1, day);
};

const longDate = (iso) => {
  const date = parseIso(iso);
  return `${WEEKDAYS[date.getDay()]} ${date.getDate()} ${MONTHS[date.getMonth()]}`;
};

// ----------------------------------------------------------------------
// Photos : intégrées dans le PDF (data URI), pour qu'elles s'affichent à coup sûr, même hors ligne
// ----------------------------------------------------------------------

// Wikimedia refuse les requêtes non identifiées de l'application : ses photos passent par le service
const WIKIMEDIA_HOSTS = /^https:\/\/(upload|thumb)\.wikimedia\.org\//;

async function toDataUri(url) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), PHOTO_TIMEOUT_MS);
  const source = WIKIMEDIA_HOSTS.test(url)
    ? `${getRecommendationServiceUrl()}/photo?url=${encodeURIComponent(url)}`
    : url;
  try {
    const response = await fetch(source, { signal: controller.signal });
    if (!response.ok) return null;
    const blob = await response.blob();
    return await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(typeof reader.result === "string" ? reader.result : null);
      reader.onerror = () => resolve(null);
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  } finally {
    clearTimeout(timeout);
  }
}

/** { url de la photo: data URI } pour tous les lieux du plan qui ont une photo. */
async function loadPhotos(plan) {
  const urls = [...new Set(
    plan.days.flatMap((day) => day.items.map((item) => item.place?.photo?.thumb_url).filter(Boolean))
  )];
  const photos = {};
  for (let i = 0; i < urls.length; i += PHOTO_CONCURRENCY) {
    const batch = urls.slice(i, i + PHOTO_CONCURRENCY);
    const results = await Promise.all(batch.map(toDataUri));
    batch.forEach((url, index) => {
      if (results[index]) photos[url] = results[index];
    });
  }
  return photos;
}

// ----------------------------------------------------------------------
// Mise en page
// ----------------------------------------------------------------------

const STYLE = `
  @page { size: A4; margin: 0; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, Roboto, "Helvetica Neue", Arial, sans-serif;
         color: #4b2e1e; font-size: 14px; line-height: 1.4; }
  /* Une page A4 par jour (595 × 842) : les cartes se partagent toute la hauteur sous le bandeau */
  .page { height: 840px; padding: 30px 36px; display: flex; flex-direction: column; overflow: hidden; }
  .page + .page { page-break-before: always; }
  .list { flex: 1; display: flex; flex-direction: column; min-height: 0; }

  .day-band { background: #4b2e1e; color: #fff; border-radius: 18px; padding: 16px 22px; margin-bottom: 12px; }
  .day-num { font-size: 13px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; color: #E8C9A8; }
  .day-title { font-size: 26px; font-weight: 900; margin: 4px 0 2px; line-height: 1.15; }
  .day-from { font-size: 13px; color: #E8C9A8; }
  .trip-badge { display: inline-block; background: #e6f4ea; color: #2e7d32; border-radius: 10px;
                padding: 2px 10px; font-size: 12px; font-weight: 700; margin-left: 8px; letter-spacing: 0; }


  /* Même image pour toutes les cartes d'une journée, avec ou sans photo ; taille adaptée à la journée */
  .card { display: flex; flex: 1 1 0; min-height: 0; max-height: 230px; background: #fff; border: 1px solid #E7DDD3;
          border-radius: 16px; overflow: hidden; margin: 0 0 9px; }
  .card:last-child { margin-bottom: 0; }
  .card img, .card .ph { width: var(--w); height: 100%; object-fit: cover; flex-shrink: 0; display: block; }
  .card .ph { background: #EFE7DD; display: flex; align-items: center; justify-content: center;
              color: #A67A5A; font-size: 15px; font-weight: 800; text-transform: uppercase; letter-spacing: 2px; }
  .card .body { padding: 9px 16px; flex: 1; overflow: hidden; display: flex; flex-direction: column;
                justify-content: center; }
  .time { font-size: 13px; font-weight: 800; color: #9A5B2B; }
  .label { font-size: 12px; font-weight: 800; letter-spacing: 1.2px; text-transform: uppercase; color: #9A5B2B; }
  .name { font-size: var(--name); font-weight: 800; margin: 2px 0 1px; line-height: 1.2; overflow: hidden;
          display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: var(--lines); }
  .meta { font-size: 12.5px; color: #6B7280; }
  .incl { color: #2e7d32; }
  .travel { font-size: 12px; color: #9a8b80; margin-top: 2px; }
  .pick { display: inline-block; background: #EFE7DD; color: #9A5B2B; border-radius: 9px; padding: 1px 8px;
          font-size: 10.5px; font-weight: 800; margin-left: 6px; vertical-align: 1px; letter-spacing: 0; }
`;

function photoTag(place, photos, label) {
  const src = photos[place?.photo?.thumb_url];
  return src ? `<img src="${src}">` : `<div class="ph">${escape(label)}</div>`;
}

function travelLine(travel) {
  if (!travel) return "";
  const how = travel.mode === "walk" ? "on foot" : "by taxi";
  return `<div class="travel">Getting there: ${travel.minutes} min ${how} · ${travel.km} km</div>`;
}

const pickBadge = (item) => (item.selected ? '<span class="pick">Your pick</span>' : "");

function visitCard(item, photos) {
  const { place } = item;
  const category = categoryOf(place).label;
  const includes = place.includes?.length
    ? ` · <span class="incl">Includes: ${escape(place.includes.join(", "))}</span>` : "";
  return `
    <div class="card">
      ${photoTag(place, photos, category)}
      <div class="body">
        <div class="time">${escape(item.start)} – ${escape(item.end)}${pickBadge(item)}</div>
        <div class="name">${escape(place.name)}</div>
        <div class="meta">${escape(category)} · ${item.duration_min} min${includes}</div>
        ${travelLine(item.travel)}
      </div>
    </div>`;
}

function mealCard(item, photos) {
  const { place } = item;
  const label = MEAL_LABELS[item.meal];
  return `
    <div class="card">
      ${photoTag(place, photos, label)}
      <div class="body">
        <div class="label">${label} · ${escape(item.start)}${pickBadge(item)}</div>
        <div class="name">${place ? escape(place.name) : "Local restaurant near the site"}</div>
        <div class="meta">${place ? escape(categoryOf(place).label) : "Restaurant of your choice"}</div>
        ${travelLine(item.travel)}
      </div>
    </div>`;
}

function plainCard(item) {
  const label = item.type === "return" ? "Back" : "Free time";
  const meta = item.type === "return" ? `${item.duration_min} min by taxi` : `${item.duration_min} min`;
  return `
    <div class="card">
      <div class="ph">${label}</div>
      <div class="body">
        <div class="time">${escape(item.start)} – ${escape(item.end)}</div>
        <div class="name">${escape(item.label)}</div>
        <div class="meta">${escape(meta)}</div>
      </div>
    </div>`;
}

// Une journée par page : les cartes remplissent la hauteur ; largeur d'image et taille du nom en découlent
const PAGE_HEIGHT = 840;
const PAGE_PADDING = 60;
const BAND_ONE_LINE = 112;     // bandeau du jour, marge comprise
const BAND_TWO_LINES = 145;
const TITLE_CHARS_PER_LINE = 34;
const CARD_GAP = 9;
const MAX_CARD_HEIGHT = 230;
const IMAGE_RATIO = 1.4;       // largeur / hauteur des images
const MAX_IMAGE_WIDTH = 270;

function cardLayout(day) {
  const band = day.title.length > TITLE_CHARS_PER_LINE ? BAND_TWO_LINES : BAND_ONE_LINE;
  const count = Math.max(1, day.items.length);
  const height = Math.min(MAX_CARD_HEIGHT, (PAGE_HEIGHT - PAGE_PADDING - band - CARD_GAP * (count - 1)) / count);
  return {
    imageWidth: Math.round(Math.min(MAX_IMAGE_WIDTH, height * IMAGE_RATIO)),
    nameSize: Math.round(Math.min(24, Math.max(18, height / 6))),
    nameLines: height >= 130 ? 2 : 1,   // les grandes cartes ont la place pour un nom sur 2 lignes
  };
}

function dayPage(day, photos) {
  const layout = cardLayout(day);
  const items = day.items.map((item) => {
    if (item.type === "visit") return visitCard(item, photos);
    if (item.type === "meal") return mealCard(item, photos);
    return plainCard(item);
  }).join("");

  return `
    <div class="page" style="--w: ${layout.imageWidth}px; --name: ${layout.nameSize}px; --lines: ${layout.nameLines}">
      <div class="day-band">
        <div class="day-num">Day ${day.day}${day.date ? ` · ${escape(longDate(day.date))}` : ""}${
          day.excursion ? '<span class="trip-badge">Day trip</span>' : ""}</div>
        <div class="day-title">${escape(day.title)}</div>
        <div class="day-from">Starting from ${escape(day.start_from)}</div>
      </div>
      <div class="list">${items}</div>
    </div>`;
}

/** Plan → document HTML (mise en page du PDF). */
export function planToHtml(plan, photos = {}) {
  return `<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><meta name="viewport" content="width=595, initial-scale=1"><style>${STYLE}</style></head>
<body>
  ${plan.days.map((day) => dayPage(day, photos)).join("")}
</body>
</html>`;
}

/**
 * Télécharge le plan en PDF : sur le téléphone, le PDF est créé puis proposé à l'enregistrement
 * ou au partage (Fichiers, Drive, WhatsApp...). Sur le web, la fenêtre d'impression permet
 * « Enregistrer en PDF ».
 */
export async function downloadPlanPdf(plan) {
  const photos = await loadPhotos(plan);
  const html = planToHtml(plan, photos);

  if (Platform.OS === "web") {
    await Print.printAsync({ html });
    return;
  }

  const { uri } = await Print.printToFileAsync({ html, ...A4 });
  if (!(await Sharing.isAvailableAsync())) {
    throw new Error("Sharing is not available on this device.");
  }
  await Sharing.shareAsync(uri, {
    mimeType: "application/pdf",
    UTI: "com.adobe.pdf",
    dialogTitle: "Save or share my plan",
  });
}
