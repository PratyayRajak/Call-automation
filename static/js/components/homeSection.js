import { escapeHtml } from "../utils/format.js";
import { statCard } from "./statCard.js";

export function renderHomeSection(state) {
    const totalContacts = state.contacts.length;
    const answeredContacts = state.contacts.filter((contact) => contact.status === "answered").length;
    const failedContacts = state.contacts.filter((contact) => contact.status === "failed").length;
    const callingNow = state.contacts.filter((contact) => contact.status === "calling").length;

    const callLogs = state.logs.filter((log) => log.type === "call");
    const totalAttempts = callLogs.length;
    const savedDescription = state.settings.salesAgentDescription || "";

    return `
        <div class="panel-stack fade-in">
            <article class="hero-card">
                <h2 class="hero-title">Campaign Overview</h2>
                <p class="hero-text">Track queue health, monitor outcomes, and keep one clear sales goal for every run.</p>
            </article>

            <div class="grid-cards">
                ${statCard({
                    label: "Contacts",
                    value: String(totalContacts),
                    helper: "Loaded queue"
                })}
                ${statCard({
                    label: "Answered",
                    value: String(answeredContacts),
                    helper: "Connected calls",
                    tone: "success"
                })}
                ${statCard({
                    label: "In Progress",
                    value: String(callingNow),
                    helper: state.isCalling ? "Dialing active" : "Idle",
                    tone: state.isCalling ? "warning" : ""
                })}
                ${statCard({
                    label: "Attempts",
                    value: String(totalAttempts),
                    helper: `Failed: ${failedContacts}`,
                    tone: failedContacts ? "danger" : ""
                })}
            </div>

            <article class="panel-card">
                <h3 class="control-title">Sales Goal</h3>
                <p class="control-subtitle">
                    Define one concise goal for the calling agent. This is saved locally and used for relevance evaluation.
                </p>
                <div class="agent-description-wrap">
                    <textarea
                        id="salesAgentDescriptionInput"
                        class="agent-description-input"
                        rows="6"
                        maxlength="5000"
                        placeholder="Example: Introduce the AI calling platform, identify pain points, and try to secure a follow-up demo."
                    >${escapeHtml(savedDescription)}</textarea>
                </div>
                <div class="agent-description-actions">
                    <button id="saveSalesAgentDescriptionBtn" class="btn btn-secondary" type="button">
                        Save Goal
                    </button>
                </div>
            </article>
        </div>
    `;
}
