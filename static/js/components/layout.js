import { escapeHtml } from "../utils/format.js";
import { renderAnalyticsSection } from "./analyticsSection.js";
import { renderCallingSection } from "./callingSection.js";
import { renderHomeSection } from "./homeSection.js";

function renderNavLink(target, label, iconClass, activeSection) {
    const activeClass = activeSection === target ? "is-active" : "";
    return `
        <button class="nav-link ${activeClass}" data-section="${target}">
            <span class="nav-icon" aria-hidden="true"><i class="${iconClass}"></i></span>
            <span class="nav-label">${escapeHtml(label)}</span>
        </button>
    `;
}

export function renderLayout(state, feedbackMessage, analyticsView = {}, analyticsModalView = {}) {
    const completedCount = state.contacts.filter((contact) => [
        "queued",
        "answered",
        "rejected",
        "not-answered",
        "failed",
        "skipped",
        "stopped"
    ].includes(contact.status)).length;
    const shellClass = state.settings.sidebarCollapsed ? "dashboard-shell sidebar-collapsed" : "dashboard-shell";
    const runtimeStatus = state.isCalling
        ? `Automation running | ${completedCount}/${state.contacts.length} done`
        : "Campaign idle";

    return `
        <div class="${shellClass}">
            <aside class="sidebar">
                <div class="brand-block">
                    <h2 class="brand-title">AI Caller</h2>
                    <p class="brand-subtitle">Outbound operations</p>
                </div>

                <nav class="nav-menu">
                    ${renderNavLink("home", "Home", "bi bi-grid-1x2", state.activeSection)}
                    ${renderNavLink("calling", "Calling", "bi bi-telephone-forward", state.activeSection)}
                    ${renderNavLink("analytics", "Analytics", "bi bi-graph-up-arrow", state.activeSection)}
                </nav>
            </aside>

            <button class="sidebar-backdrop" data-action="toggle-sidebar" aria-label="Close sidebar"></button>

            <main class="main-area">
                <header class="topbar">
                    <div class="topbar-left">
                        <button class="sidebar-toggle" data-action="toggle-sidebar" aria-label="Toggle sidebar">
                            ${state.settings.sidebarCollapsed ? "Open" : "Close"}
                        </button>
                        <div class="topbar-copy">
                            <p class="eyebrow">Voice Operations</p>
                            <h1 class="page-title">Campaign Console</h1>
                        </div>
                    </div>
                    <div class="status-chip">
                        <i class="bi bi-activity status-chip-icon" aria-hidden="true"></i>
                        ${escapeHtml(runtimeStatus)}
                    </div>
                </header>

                <section class="section-panel ${state.activeSection === "home" ? "is-active" : ""}" id="section-home">
                    ${renderHomeSection(state)}
                </section>

                <section class="section-panel ${state.activeSection === "calling" ? "is-active" : ""}" id="section-calling">
                    ${renderCallingSection(state, feedbackMessage)}
                </section>

                <section class="section-panel ${state.activeSection === "analytics" ? "is-active" : ""}" id="section-analytics">
                    ${renderAnalyticsSection(state, analyticsView, analyticsModalView)}
                </section>
            </main>
        </div>
    `;
}
