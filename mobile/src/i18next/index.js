
import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./landing/en.json";
import fr from "./landing/fr.json";
import esp from "./landing/esp.json";
import it from "./landing/it.json";

i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en },
    fr: { translation: fr },
    es: { translation: esp },
    it: { translation: it },
  },
  lng: "en",
  fallbackLng: "en",
  interpolation: { escapeValue: false },
});

export default i18n;