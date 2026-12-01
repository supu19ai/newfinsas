import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  theme: {
    extend: {
      colors: {
        canvas: "#121216",
        surface: "#181820",
        border: "#262632",
        primary: "#1B365D",
        accent: "#3D6A9E",
        pnlPos: "#2E7D32",
        pnlNeg: "#C62828",
        pnlFlat: "#9E9E9E",
      },
      fontFamily: {
        ui: ["Inter", "sans-serif"],
        data: ["Roboto Mono", "monospace"],
      },
    },
  },
  plugins: [],
};
export default config;
