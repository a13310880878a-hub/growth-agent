/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./app/**/*.{js,jsx,ts,tsx}", "./components/**/*.{js,jsx,ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#17211f",
        muted: "#74817d",
        line: "#e7ece9",
        canvas: "#f6f8f6",
        brand: { DEFAULT: "#138a72", soft: "#e4f4ef", dark: "#0a6554" },
        amber: { soft: "#fff4dd", text: "#a86b09" },
        rose: { soft: "#fff0ed", text: "#b84c3d" },
      },
      boxShadow: { card: "0 2px 10px rgba(22, 42, 35, 0.035)" },
      fontFamily: { sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
