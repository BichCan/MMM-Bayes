export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      colors: {
        surface: { page: "#eef2f1", card: "#ffffff", sunken: "#e4eae8" },
        line: { DEFAULT: "#d3dcd9", strong: "#869490" },
        ink: { DEFAULT: "#142422", secondary: "#43524f", muted: "#5f6d6a" },
        brand: { DEFAULT: "#0e5e5a", hover: "#0a4744", tint: "#dcecea", on: "#ffffff" },
        good: { text: "#006300", dot: "#0ca30c", bg: "#eef6ee" },
        warning: { text: "#8a5a00", dot: "#fab219", bg: "#fff8e8" },
        serious: { dot: "#ec835a" },
        critical: { text: "#b42318", dot: "#d03b3b", bg: "#fdf0ee" },
        series: {
          1: "#2a78d6", 2: "#eb6834", 3: "#1baf7a", 4: "#eda100",
          5: "#e87ba4", 6: "#008300", 7: "#6250d6", 8: "#e34948", base: "#a9b5b1",
        },
        chart: { axis: "#b4c0bc", band: "#cde2fb" },
        mmm: { ink: "#202B36", green: "#356859", paper: "#F5F5F1" },
      },
      fontFamily: {
        sans: ['"Be Vietnam Pro"', "system-ui", "-apple-system", '"Segoe UI"', "sans-serif"],
        mono: ['"Be Vietnam Pro"', "system-ui", "-apple-system", '"Segoe UI"', "sans-serif"],
      },
      fontSize: {
        "page-title": ["24px", { lineHeight: "32px", fontWeight: "600", letterSpacing: "-0.01em" }],
        "section-title": ["16px", { lineHeight: "24px", fontWeight: "600" }],
        body: ["14px", { lineHeight: "22px" }],
        label: ["13px", { lineHeight: "18px", fontWeight: "500" }],
        caption: ["12px", { lineHeight: "16px" }],
        tiny: ["11px", { lineHeight: "14px" }],
        metric: ["30px", { lineHeight: "36px", fontWeight: "600", letterSpacing: "-0.02em" }],
        data: ["13px", { lineHeight: "20px" }],
      },
      borderRadius: { sm: "4px", md: "6px", panel: "10px", lg: "12px" },
      boxShadow: {
        card: "0 1px 2px rgba(20,36,34,0.06)",
        pop: "0 8px 24px rgba(20,36,34,0.12)",
      },
    },
  },
  plugins: [],
};
