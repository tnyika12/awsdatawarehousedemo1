/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#0b1220",
        navy: "#101b31",
        mint: "#10b981",
        cloud: "#f5f7fb",
      },
      fontFamily: {
        sans: ["Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(16, 27, 49, 0.06), 0 8px 24px rgba(16, 27, 49, 0.06)",
      },
    },
  },
  plugins: [],
};
