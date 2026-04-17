import { escapeHtml } from "../utils/format.js";

function statusLabel(status) {
    if (status === "calling") {
        return "Calling";
    }

    if (status === "answered") {
        return "Answered";
    }

    if (status === "queued") {
        return "Queued";
    }

    if (status === "rejected") {
        return "Rejected";
    }

    if (status === "not-answered") {
        return "Not Answered";
    }

    if (status === "failed") {
        return "Failed";
    }

    if (status === "skipped") {
        return "Skipped";
    }

    if (status === "stopped") {
        return "Stopped";
    }

    return "Idle";
}

function statusClass(status) {
    if (status === "calling") {
        return "status-calling";
    }

    if (status === "answered") {
        return "status-answered";
    }

    if (status === "queued") {
        return "status-queued";
    }

    if (status === "rejected") {
        return "status-rejected";
    }

    if (status === "not-answered") {
        return "status-not-answered";
    }

    if (status === "failed") {
        return "status-failed";
    }

    if (status === "skipped") {
        return "status-skipped";
    }

    if (status === "stopped") {
        return "status-stopped";
    }

    return "status-idle";
}

function renderRows(contacts) {
    if (!contacts.length) {
        return `
            <tr>
                <td colspan="6">
                    <div class="empty-state">
                        Upload a CSV with name, description, and phone number to build your call queue.
                    </div>
                </td>
            </tr>
        `;
    }

    return contacts.map((contact, index) => `
        <tr>
            <td>${index + 1}</td>
            <td>${escapeHtml(contact.name)}</td>
            <td>${escapeHtml(contact.description || "-")}</td>
            <td>${escapeHtml(contact.phone)}</td>
            <td>
                <span class="status-pill ${statusClass(contact.status)}">${statusLabel(contact.status)}</span>
            </td>
            <td>${escapeHtml(contact.lastResult || "-")}</td>
        </tr>
    `).join("");
}

export function renderCallingSection(state, feedbackMessage) {
    const total = state.contacts.length;
    const completed = state.contacts.filter((contact) => [
        "queued",
        "answered",
        "rejected",
        "not-answered",
        "failed",
        "skipped",
        "stopped"
    ].includes(contact.status)).length;
    const calling = state.contacts.filter((contact) => contact.status === "calling").length;
    const answered = state.contacts.filter((contact) => contact.status === "answered").length;
    const rejected = state.contacts.filter((contact) => contact.status === "rejected").length;
    const notAnswered = state.contacts.filter((contact) => contact.status === "not-answered").length;
    const failed = state.contacts.filter((contact) => contact.status === "failed").length;
    const skipped = state.contacts.filter((contact) => contact.status === "skipped").length;

    const alertHtml = feedbackMessage?.text
        ? `<div class="alert ${escapeHtml(feedbackMessage.type || "info")}">${escapeHtml(feedbackMessage.text)}</div>`
        : "";

    return `
        <div class="panel-stack fade-in">
            <div class="control-grid">
                <article class="control-card">
                    <h3 class="control-title">Campaign Upload</h3>
                    <p class="control-subtitle">
                        Upload a CSV with headers: name, description, phone.
                    </p>
                    <div class="inline-field">
                        <div class="field-item">
                            <input id="csvFileInput" type="file" accept=".csv,text/csv">
                        </div>
                    </div>
                    <p class="contacts-meta">Example: Rahul Sharma, Product inquiry, +919876543210</p>
                </article>

                <article class="control-card">
                    <h3 class="control-title">Automation Controls</h3>
                    <p class="control-subtitle">
                        Calls run one by one and wait for final Twilio status before moving to the next contact.
                    </p>
                    <div class="inline-field">
                        <div class="field-item">
                            <label for="callDelayInput">Delay between calls (seconds)</label>
                            <input id="callDelayInput" type="number" min="3" max="120" value="${state.settings.callDelaySeconds}">
                        </div>
                    </div>
                    <div class="retry-toggle">
                        <label class="toggle-line" for="allowRetryCheckbox">
                            <input id="allowRetryCheckbox" type="checkbox" ${state.settings.allowForceRetry ? "checked" : ""}>
                            <span>Allow retry even if answered today</span>
                        </label>
                    </div>
                    <div class="btn-row">
                        <button id="startCallingBtn" class="btn btn-primary" ${!total || state.isCalling ? "disabled" : ""}>
                            <i class="bi bi-play-fill" aria-hidden="true"></i> Start
                        </button>
                        <button id="stopCallingBtn" class="btn btn-warning" ${state.isCalling ? "" : "disabled"}>
                            <i class="bi bi-stop-fill" aria-hidden="true"></i> Stop
                        </button>
                        <button id="clearContactsBtn" class="btn btn-danger" ${state.isCalling ? "disabled" : ""}>
                            <i class="bi bi-trash3" aria-hidden="true"></i> Clear
                        </button>
                    </div>
                    <p class="contacts-meta">
                        Queue: ${total} contacts | Completed: ${completed} | In progress: ${calling}
                    </p>
                    <p class="contacts-meta">Answered: ${answered} | Rejected: ${rejected} | Not Answered: ${notAnswered} | Failed: ${failed} | Skipped: ${skipped}</p>
                </article>
            </div>

            ${alertHtml}

            <article class="panel-card">
                <h3 class="control-title">Current Contact Queue</h3>
                <p class="contacts-meta">Current queued contacts and latest result.</p>
                <div class="table-scroll">
                    <table class="data-table">
                        <thead>
                            <tr>
                                <th>#</th>
                                <th>Name</th>
                                <th>Description</th>
                                <th>Phone Number</th>
                                <th>Status</th>
                                <th>Last Result</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${renderRows(state.contacts)}
                        </tbody>
                    </table>
                </div>
            </article>
        </div>
    `;
}
