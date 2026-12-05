/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{ts,tsx}",
    "../shared/src/**/*.{ts,tsx}",
    "../legal-widgets/src/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        ink: "#111827",
        muted: "#4B5563",
        paper: "#F8F9FA",
        line: "#D1D5DB",
        navy: "#1E3A5F",
      },
    },
  },
  plugins: [],
};
