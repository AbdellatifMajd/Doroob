
/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: "class",
  content: [
    "./App.{js,jsx,ts,tsx}",
    "./src/**/*.{js,jsx,ts,tsx}",
  ],
  presets: [require("nativewind/preset")],
  
theme: {
  extend: {
    colors: {
      primary: "#9A5B2B",
      dark: "#6D3C28",
      secondary: "#A67A5A",
      muted: "#7D5A4A",
      background: "#FAF8F4",
    },
  },
},

  plugins: [],
};
