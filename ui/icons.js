/* PegaStack — Temalara Uyumlu Gömülü Duotone SVG Simge Kütüphanesi */

(function (global) {
  function svgWrap(inner, cls = "svg-icon", viewBox = "0 0 32 32") {
    return `<svg class="${cls}" viewBox="${viewBox}" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">${inner}</svg>`;
  }

  function docShell(stroke, fillTint, innerMark, tagText = "", tagBg = "") {
    const fontSize = tagText.length >= 4 ? "5.0" : "5.9";
    const tagSvg = tagText
      ? `<rect x="3" y="19" width="20" height="8.5" rx="2.4" fill="${tagBg || stroke}"/>
         <text x="13" y="25.0" text-anchor="middle" fill="#0b0f13" font-family="Segoe UI, system-ui, sans-serif" font-size="${fontSize}" font-weight="800" letter-spacing="0.1">${tagText}</text>`
      : "";
    return `
      <path d="M8 3.5H19.2L26 10.3V26.5C26 27.6 25.1 28.5 24 28.5H8C6.9 28.5 6 27.6 6 26.5V5.5C6 4.4 6.9 3.5 8 3.5Z" fill="${fillTint}" stroke="${stroke}" stroke-width="1.6" stroke-linejoin="round"/>
      <path d="M19 3.5V10.5H26" stroke="${stroke}" stroke-width="1.6" stroke-linejoin="round"/>
      ${innerMark}
      ${tagSvg}
    `;
  }

  function getFolderIconSvg(cls = "svg-icon") {
    return svgWrap(
      `
      <path d="M3.5 8.5C3.5 7.1 4.6 6 6 6H12.2L14.8 8.8H26C27.4 8.8 28.5 9.9 28.5 11.3V24C28.5 25.4 27.4 26.5 26 26.5H6C4.6 26.5 3.5 25.4 3.5 24V8.5Z" fill="rgba(230, 184, 92, 0.18)" stroke="#d9a441" stroke-width="1.65" stroke-linejoin="round"/>
      <path d="M3.5 12.2H28.5" stroke="#d9a441" stroke-opacity="0.45" stroke-width="1.3"/>
      `,
      cls
    );
  }

  function getAnchorIconSvg(iconType, cls = "svg-icon nav-svg") {
    switch (iconType) {
      case "downloads":
        return svgWrap(
          `
          <circle cx="16" cy="16" r="11.5" fill="var(--accent-dim)" stroke="var(--accent-text)" stroke-width="1.7"/>
          <path d="M16 10V20M16 20L11.8 15.8M16 20L20.2 15.8M11 22.5H21" stroke="var(--accent-text)" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>
          `,
          cls
        );
      case "desktop":
        return svgWrap(
          `
          <rect x="4" y="6" width="24" height="16" rx="2.5" fill="rgba(107, 176, 240, 0.14)" stroke="#5b9ee0" stroke-width="1.7"/>
          <path d="M12 26H20M16 22V26" stroke="#5b9ee0" stroke-width="1.7" stroke-linecap="round"/>
          `,
          cls
        );
      case "documents":
        return svgWrap(
          docShell("#6e9be8", "rgba(110, 155, 232, 0.14)", `<path d="M10.5 15H21.5M10.5 19H21.5M10.5 23H17" stroke="#6e9be8" stroke-width="1.7" stroke-linecap="round"/>`),
          cls
        );
      case "pictures":
        return svgWrap(
          `
          <rect x="4.5" y="6" width="23" height="20" rx="3" fill="var(--secondary-dim)" stroke="var(--secondary)" stroke-width="1.7"/>
          <circle cx="11.2" cy="12" r="2.1" fill="var(--secondary)"/>
          <path d="M6.5 23L12.8 16.5L17.2 20.6L20.5 17.5L25.5 23" stroke="var(--secondary)" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>
          `,
          cls
        );
      case "drive":
        return svgWrap(
          `
          <rect x="4" y="10" width="24" height="12" rx="3" fill="rgba(139, 153, 168, 0.15)" stroke="var(--muted)" stroke-width="1.7"/>
          <circle cx="22.5" cy="16" r="1.5" fill="var(--accent-text)"/>
          <path d="M8.5 16H16.5" stroke="var(--muted)" stroke-width="1.7" stroke-linecap="round"/>
          `,
          cls
        );
      default:
        return getFolderIconSvg(cls);
    }
  }

  function getFileIconSvg(file, cls = "svg-icon") {
    const ext = String(file?.ext || "").toLowerCase();
    const cat = String(file?.category || "Other");

    if (cat === "Archives" || [".zip", ".rar", ".7z", ".tar", ".gz", ".iso"].includes(ext)) {
      const label = (ext.replace(".", "") || "ZIP").slice(0, 3).toUpperCase();
      return svgWrap(
        `
        <rect x="5" y="4.5" width="22" height="23" rx="3" fill="rgba(229, 173, 98, 0.16)" stroke="#d99a44" stroke-width="1.65"/>
        <path d="M16 4.5V16.5" stroke="#d99a44" stroke-width="1.8" stroke-dasharray="2.2 2"/>
        <rect x="13.5" y="14.5" width="5" height="4.2" rx="1.2" fill="#d99a44"/>
        <rect x="7" y="20" width="18" height="6.2" rx="2" fill="#d99a44"/>
        <text x="16" y="24.8" text-anchor="middle" fill="#0b0f13" font-family="Segoe UI, system-ui, sans-serif" font-size="5.6" font-weight="800">${label}</text>
        `,
        cls
      );
    }

    if (cat === "Images") {
      return svgWrap(
        `
        <rect x="4.5" y="5.5" width="23" height="21" rx="3.2" fill="var(--accent-dim)" stroke="var(--accent-text)" stroke-width="1.65"/>
        <circle cx="11.2" cy="11.8" r="2.2" fill="var(--accent-text)"/>
        <path d="M6.5 23.5L13 16.5L17.4 20.8L20.8 17.4L25.5 23.5" stroke="var(--accent-text)" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/>
        `,
        cls
      );
    }

    if (cat === "Audio") {
      return svgWrap(
        `
        <rect x="5" y="4.5" width="22" height="23" rx="3.2" fill="rgba(180, 142, 232, 0.16)" stroke="#9d74d6" stroke-width="1.65"/>
        <path d="M10 18.5V13.5M13.5 21.5V10.5M17 19.5V12.5M20.5 22V10M23.5 17.5V14.5" stroke="#a67de0" stroke-width="1.9" stroke-linecap="round"/>
        `,
        cls
      );
    }

    if (cat === "Videos") {
      return svgWrap(
        `
        <rect x="4" y="6" width="24" height="20" rx="3.2" fill="rgba(235, 118, 134, 0.16)" stroke="#df6172" stroke-width="1.65"/>
        <path d="M13.5 11.8L21 16L13.5 20.2V11.8Z" fill="#df6172"/>
        <path d="M4.5 10.5H8M4.5 16H8M4.5 21.5H8M24 10.5H27.5M24 16H27.5M24 21.5H27.5" stroke="#df6172" stroke-opacity="0.55" stroke-width="1.4" stroke-linecap="round"/>
        `,
        cls
      );
    }

    if (cat === "Installers") {
      return svgWrap(
        `
        <path d="M16 4.5L26 9.8V22.2L16 27.5L6 22.2V9.8L16 4.5Z" fill="rgba(104, 174, 245, 0.16)" stroke="#559be0" stroke-width="1.65" stroke-linejoin="round"/>
        <path d="M6.5 10L16 15.2L25.5 10M16 15.2V27" stroke="#559be0" stroke-width="1.5" stroke-linejoin="round"/>
        `,
        cls
      );
    }

    if (cat === "Downloading") {
      return svgWrap(
        `
        <circle cx="16" cy="16" r="11" fill="var(--accent-dim)" stroke="var(--accent-text)" stroke-width="1.6" stroke-dasharray="3.2 2.4"/>
        <path d="M16 10.5V19.5M16 19.5L12.2 15.8M16 19.5L19.8 15.8M11.5 22H20.5" stroke="var(--accent-text)" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>
        `,
        cls
      );
    }

    if (ext === ".pdf") {
      return svgWrap(
        docShell("#df626c", "rgba(223, 98, 108, 0.14)", `<path d="M10.5 13.5H21.5M10.5 16.8H18" stroke="#df626c" stroke-width="1.5" stroke-linecap="round"/>`, "PDF", "#df626c"),
        cls
      );
    }
    if ([".doc", ".docx", ".rtf", ".odt"].includes(ext)) {
      return svgWrap(
        docShell("#5c98e8", "rgba(92, 152, 232, 0.14)", `<path d="M10.5 13.5H21.5M10.5 16.8H21.5" stroke="#5c98e8" stroke-width="1.5" stroke-linecap="round"/>`, "DOC", "#5c98e8"),
        cls
      );
    }
    if ([".xls", ".xlsx", ".csv"].includes(ext)) {
      return svgWrap(
        docShell("#4db87e", "rgba(77, 184, 126, 0.14)", `<path d="M10.5 12.8H21.5M10.5 16.2H21.5M15.5 11.2V17.6" stroke="#4db87e" stroke-width="1.4" stroke-linecap="round"/>`, ext === ".csv" ? "CSV" : "XLS", "#4db87e"),
        cls
      );
    }
    if ([".ppt", ".pptx"].includes(ext)) {
      return svgWrap(
        docShell("#e6854d", "rgba(230, 133, 77, 0.14)", `<rect x="10.5" y="11.8" width="11" height="5.5" rx="1.2" stroke="#e6854d" stroke-width="1.4"/>`, "PPT", "#e6854d"),
        cls
      );
    }
    if (ext === ".md") {
      return svgWrap(
        docShell("#4eb59d", "rgba(78, 181, 157, 0.14)", `<path d="M10 16.5V11.8L12.8 14.8L15.6 11.8V16.5M20 11.8V16.5M18.3 14.8L20 16.5L21.7 14.8" stroke="#4eb59d" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"/>`, "MD", "#4eb59d"),
        cls
      );
    }

    if (cat === "Code") {
      const codePalette = {
        ".py": { color: "#4eb59d", tag: "PY" },
        ".js": { color: "#d9b94e", tag: "JS" },
        ".jsx": { color: "#4ebcd4", tag: "JSX" },
        ".ts": { color: "#5c98e8", tag: "TS" },
        ".tsx": { color: "#5c98e8", tag: "TSX" },
        ".json": { color: "#d99a44", tag: "JSON" },
        ".html": { color: "#e67c4d", tag: "HTML" },
        ".css": { color: "#68a3e8", tag: "CSS" },
        ".c": { color: "#6898de", tag: "C" },
        ".cpp": { color: "#6898de", tag: "C++" },
        ".h": { color: "#8ba3bd", tag: "H" },
        ".hpp": { color: "#8ba3bd", tag: "HPP" },
        ".java": { color: "#e07b55", tag: "JAVA" },
        ".cs": { color: "#9678de", tag: "C#" },
        ".rs": { color: "#e08455", tag: "RS" },
        ".go": { color: "#4ebcd4", tag: "GO" },
        ".sql": { color: "#4eb59d", tag: "SQL" },
      };
      const meta = codePalette[ext] || { color: "#4eb59d", tag: (ext.replace(".", "") || "CODE").slice(0, 4).toUpperCase() };
      const brackets = `<path d="M12.6 12.2L9.8 14.8L12.6 17.4M19.4 12.2L22.2 14.8L19.4 17.4M17 11.4L15 18.2" stroke="${meta.color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>`;
      return svgWrap(docShell(meta.color, "rgba(103, 197, 175, 0.1)", brackets, meta.tag, meta.color), cls);
    }

    if (cat === "Documents") {
      const label = (ext.replace(".", "") || "TXT").slice(0, 3).toUpperCase();
      return svgWrap(
        docShell("#8ea2b8", "rgba(142, 162, 184, 0.14)", `<path d="M10.5 13H21.5M10.5 16.5H19" stroke="#8ea2b8" stroke-width="1.5" stroke-linecap="round"/>`, label, "#8ea2b8"),
        cls
      );
    }

    const fallbackTag = (ext.replace(".", "") || "FILE").slice(0, 4).toUpperCase();
    return svgWrap(
      docShell("#7f90a2", "rgba(127, 144, 162, 0.12)", "", fallbackTag, "#7f90a2"),
      cls
    );
  }

  global.PegaIcons = {
    folder: getFolderIconSvg,
    anchor: getAnchorIconSvg,
    file: getFileIconSvg,
  };
})(window);