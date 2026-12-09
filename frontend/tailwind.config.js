/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        pastel: "#DCE9D5",
        sage: "#A7BE9A",
        forest: "#344B36",
        "forest-dark": "#273A29",
        earth: "#795B45",
        peach: "#F5D8C9",
        cream: "#F7F5EC",
        muted: "#77796F",
      },
      fontFamily: {
        sans: ["Plus Jakarta Sans", "Inter", "system-ui", "sans-serif"],
        display: ["Fraunces", "Georgia", "serif"],
      },
      boxShadow: {
        soft: "0 14px 34px -14px rgba(52, 75, 54, 0.14)",
        card: "0 6px 24px -6px rgba(52, 75, 54, 0.08), 0 1px 3px rgba(52, 75, 54, 0.04)",
        elevated: "0 24px 48px -18px rgba(52, 75, 54, 0.2)",
      },
    },
  },
  plugins: [],
}
