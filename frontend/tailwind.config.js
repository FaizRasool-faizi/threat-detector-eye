/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: {
          950: "#060A12",
          900: "#0B101B",
          850: "#0D1525",
          800: "#131E33",
          700: "#182640",
          600: "#223554",
          500: "#384E74",
        },
        aegis: {
          bg: "#060A12",
          surface: "#0B101B",
          card: "#0D1525",
          hover: "#121C30",
          border: "#162238",
          teal: "#0D9488",
          tealLight: "#14B8A6",
          cyan: "#06B6D4",
          emerald: "#10B981",
        },
        tactical: {
          red: "#ef4444",
          amber: "#f59e0b",
          green: "#10b981",
          cyan: "#06b6d4",
          blue: "#3b82f6",
        },
        threat: {
          p0: "#dc2626", // Critical
          p1: "#ea580c", // High
          p2: "#d97706", // Medium
          p3: "#2563eb", // Low
          p4: "#10b981", // Info
        }
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "monospace"],
      },
      animation: {
        "pulse-fast": "pulse 1s cubic-bezier(0.4, 0, 0.6, 1) infinite",
        "strobe": "strobe 0.8s ease-in-out infinite",
        "radar-sweep": "radarSweep 4s linear infinite",
      },
      keyframes: {
        strobe: {
          "0%, 100%": { opacity: "1", boxShadow: "0 0 25px rgba(239, 68, 68, 0.85)" },
          "50%": { opacity: "0.4", boxShadow: "0 0 5px rgba(239, 68, 68, 0.2)" },
        },
        radarSweep: {
          "0%": { transform: "rotate(0deg)" },
          "100%": { transform: "rotate(360deg)" },
        },
      },
    },
  },
  plugins: [],
};
