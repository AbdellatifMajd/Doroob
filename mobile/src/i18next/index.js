
import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./landing/en.json";
import fr from "./landing/fr.json";
import esp from "./landing/esp.json";
import it from "./landing/it.json";
import vprEn from "./vpr/en.json";
import vprFr from "./vpr/fr.json";
import vprEsp from "./vpr/esp.json";
import vprIt from "./vpr/it.json";

i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en, vpr: vprEn },
    fr: { translation: fr, vpr: vprFr },
    es: { translation: esp, vpr: vprEsp },
    it: { translation: it, vpr: vprIt },
  },
  lng: "en",
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

export default i18n;