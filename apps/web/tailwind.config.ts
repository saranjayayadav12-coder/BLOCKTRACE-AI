import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./src/**/*.{ts,tsx}",
    "../../packages/ui/src/**/*.{ts,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        bt: {
          bg: {
            primary: "var(--bt-bg-primary)",
            secondary: "var(--bt-bg-secondary)",
          },
          surface: {
            elevated: "var(--bt-surface-elevated)",
            overlay: "var(--bt-surface-overlay)",
            hover: "var(--bt-surface-hover)",
            muted: "var(--bt-surface-muted)",
          },
          border: {
            subtle: "var(--bt-border-subtle)",
            default: "var(--bt-border-default)",
            strong: "var(--bt-border-strong)",
          },
          text: {
            primary: "var(--bt-text-primary)",
            secondary: "var(--bt-text-secondary)",
            muted: "var(--bt-text-muted)",
          },
          accent: {
            primary: "var(--bt-accent-primary)",
            secondary: "var(--bt-accent-secondary)",
          },
        },
      },
      fontFamily: {
        sans: ["var(--bt-font-sans)"],
        mono: ["var(--bt-font-mono)"],
      },
      borderRadius: {
        "bt-sm": "var(--bt-radius-sm)",
        "bt-md": "var(--bt-radius-md)",
        "bt-lg": "var(--bt-radius-lg)",
        "bt-xl": "var(--bt-radius-xl)",
      },
      boxShadow: {
        "bt-sm": "var(--bt-shadow-sm)",
        "bt-md": "var(--bt-shadow-md)",
        "bt-lg": "var(--bt-shadow-lg)",
      },
    },
  },
  plugins: [],
};

export default config;
