export function escapeHtml(value) {
    return String(value ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/\"/g, "&quot;")
        .replace(/'/g, "&#039;");
}

export function formatDateTime(isoText) {
    if (!isoText) {
        return "-";
    }

    const date = new Date(isoText);
    if (Number.isNaN(date.getTime())) {
        return "-";
    }

    return date.toLocaleString();
}

export function formatPercent(value, total) {
    if (!total) {
        return "0%";
    }

    return `${Math.round((value / total) * 100)}%`;
}

export function clamp(value, min, max) {
    return Math.min(Math.max(value, min), max);
}
