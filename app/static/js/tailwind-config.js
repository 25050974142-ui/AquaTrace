window.tailwind = window.tailwind || {};
window.tailwind.config = {
  theme: {
    extend: {
      colors: {
        aqua: {
          canvas: "#F5F8FA",
          surface: "#FFFFFF",
          "surface-soft": "#EDF3F6",
          "ink-deep": "#172b3a",
          ink: "#263d4d",
          charcoal: "#0b3b60",
          slate: "#647789",
          steel: "#879aa8",
          stone: "#cbd5e1",
          hairline: "#dce6ec",
          "hairline-soft": "#edf3f6",
          "disabled-text": "#879aa8",
          "ink-button": "#0b3b60",
          primary: "#1597bb",
          "primary-deep": "#0b3b60",
          "primary-soft": "#38c6d9",
          "fb-blue": "#1597bb",
          "selected-border": "#0b3b60",
          "oculus-purple": "#38c6d9",
          success: "#16a37a",
          "success-soft": "#d1fae5",
          warning: "#e9a23b",
          "warning-soft": "#fef3c7",
          attention: "#9a5d00",
          critical: "#dc5b62",
          "critical-strong": "#ad333b",
          "critical-soft": "#ffe4e6",
          "telemetry-soft": "#ccfbf1"
        }
      },
      fontFamily: {
        sans: ["Plus Jakarta Sans", "Inter", "Helvetica", "Arial", "sans-serif"],
        mono: ["JetBrains Mono", "Consolas", "monospace"]
      },
      fontWeight: {
        light: "300",
        normal: "400",
        medium: "500",
        bold: "700"
      },
      fontSize: {
        hero: ["64px", { lineHeight: "1.16", fontWeight: "500" }],
        display: ["48px", { lineHeight: "1.17", fontWeight: "500" }],
        "heading-lg": ["36px", { lineHeight: "1.28", fontWeight: "500" }],
        "heading-md": ["28px", { lineHeight: "1.21", fontWeight: "300" }],
        "heading-sm": ["24px", { lineHeight: "1.25", fontWeight: "500" }],
        sub: ["18px", { lineHeight: "1.44" }],
        body: ["16px", { lineHeight: "1.5" }],
        "body-sm": ["14px", { lineHeight: "1.43" }],
        caption: ["12px", { lineHeight: "1.33" }]
      },
      letterSpacing: {
        body: "-0.16px",
        "body-sm": "-0.14px"
      },
      lineHeight: {
        body: "1.5",
        "body-sm": "1.43"
      },
      borderRadius: {
        xs: "2px",
        sm: "4px",
        md: "6px",
        lg: "8px",
        xl: "16px",
        xxl: "24px",
        xxxl: "32px",
        feature: "40px",
        full: "100px",
        circle: "50%"
      },
      spacing: {
        1: "4px",
        2: "8px",
        2.5: "10px",
        3: "12px",
        4: "16px",
        5: "20px",
        6: "24px",
        8: "32px",
        10: "40px",
        12: "48px",
        16: "64px",
        20: "80px",
        30: "120px"
      },
      screens: {
        xs: "480px",
        sm: "768px",
        md: "1024px",
        lg: "1360px"
      },
      boxShadow: {
        sticky: "0 8px 26px rgba(15, 23, 42, .08)"
      }
    }
  }
};
