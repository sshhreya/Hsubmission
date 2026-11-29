/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: { extend: {
    fontFamily: { sans: ['"DM Sans"', "ui-sans-serif", "system-ui", "sans-serif"], display: ['"Bricolage Grotesque"', '"DM Sans"', "system-ui", "sans-serif"] },
    colors: { ink: { DEFAULT: "#17123a", soft: "#6a6590" }, canvas: "#f6f3fb", coral: "#ff6f61", mint: "#2fd9b0", sun: "#ffc857",
      brand: { 50: "#f0ecff", 100: "#e2dbff", 500: "#7a5cff", 600: "#6d4aff", 700: "#5a38e6" } },
    boxShadow: { card: "0 18px 40px -22px rgba(23,18,58,.35), 0 1px 0 rgba(255,255,255,.8) inset" } } },
  plugins: [],
};
