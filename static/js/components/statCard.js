import { escapeHtml } from "../utils/format.js";

export function statCard({ label, value, helper = "", tone = "" }) {
    const toneClass = tone ? ` ${tone}` : "";

    return `
        <article class="stat-card${toneClass}">
            <p class="stat-label">${escapeHtml(label)}</p>
            <p class="stat-value">${escapeHtml(value)}</p>
            <p class="stat-helper">${escapeHtml(helper)}</p>
        </article>
    `;
}
