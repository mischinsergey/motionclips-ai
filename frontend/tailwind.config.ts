import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "#0B0C10",
        surface: "#14161C",
        elevated: "#1B1E26",
        line: "#262A34",
        ink: "#E9EBEF",
        muted: "#9CA3AF",
        accent: "#8B5CF6",
        "accent-soft": "#C4B5FD",
        glow: "#22D3EE",
        positive: "#34D399",
        danger: "#F87171",
      },
      borderRadius: {
        xl: "0.875rem",
      },
      fontFamily: {
        sans: [
          "Inter",
          "Segoe UI",
          "system-ui",
          "-apple-system",
          "Segoe UI Emoji",
          "Arial",
          "sans-serif",
        ],
      },
      keyframes: {
        "fade-up": {
          from: { opacity: "0", transform: "translateY(6px)" },
          to: { opacity: "1", transform: "translateY(0)" },
        },
        shimmer: {
          "0%": { backgroundPosition: "-200% 0" },
          "100%": { backgroundPosition: "200% 0" },
        },
      },
      animation: {
        "fade-up": "fade-up 0.35s ease-out both",
        shimmer: "shimmer 1.6s linear infinite",
      },
    },
  },
  plugins: [],
};

export default config;
