import { statCard } from "./statCard.js";
import { escapeHtml, formatDateTime, formatPercent } from "../utils/format.js";

function normalizeText(value) {
    return String(value || "").toLowerCase().trim();
}

function parseDate(value) {
    const dateValue = new Date(value);
    if (Number.isNaN(dateValue.getTime())) {
        return null;
    }
    return dateValue;
}

function getFilteredLogs(callLogs, filters) {
    const searchText = normalizeText(filters.searchText);
    const statusFilter = String(filters.statusFilter || "all");

    const dateAfter = filters.dateAfter ? parseDate(`${filters.dateAfter}T00:00:00`) : null;
    const dateBefore = filters.dateBefore ? parseDate(`${filters.dateBefore}T23:59:59`) : null;

    return callLogs.filter((log) => {
        const timestampDate = parseDate(log.timestamp);

        if (statusFilter !== "all" && log.status !== statusFilter) {
            return false;
        }

        if (dateAfter && (!timestampDate || timestampDate < dateAfter)) {
            return false;
        }

        if (dateBefore && (!timestampDate || timestampDate > dateBefore)) {
            return false;
        }

        if (!searchText) {
            return true;
        }

        const searchable = normalizeText([
            log.name,
            log.phone,
            log.finalCategory,
            log.rawStatus,
            log.agentName,
            log.conversationSummary,
            log.conversationTranscript,
            log.relevanceLabel,
            log.relevanceReason,
            log.relevanceGoal
        ].join(" "));

        return searchable.includes(searchText);
    });
}

function statusCellClass(status) {
    if (status === "answered" || status === "success") {
        return "status-answered";
    }

    if (status === "rejected") {
        return "status-rejected";
    }

    if (status === "not-answered") {
        return "status-not-answered";
    }

    if (status === "skipped") {
        return "status-skipped";
    }

    return "status-failed";
}

function transcriptPreview(text) {
    const value = String(text || "").trim();
    if (!value) {
        return "Transcript not available.";
    }

    return value.length > 100 ? `${value.slice(0, 97)}...` : value;
}

function relevanceClass(label) {
    if (label === "Relevant") {
        return "relevance-pill is-relevant";
    }

    if (label === "Not Relevant") {
        return "relevance-pill is-not-relevant";
    }

    return "relevance-pill is-pending";
}

function renderRelevanceText(log) {
    const label = String(log.relevanceLabel || "").trim();
    const scoreValue = Number(log.relevanceScore);
    const scoreText = Number.isFinite(scoreValue) ? ` (${Math.round(scoreValue)}%)` : "";

    if (!label) {
        return '<span class="relevance-pill is-pending">Not Evaluated</span>';
    }

    return `<span class="${relevanceClass(label)}">${escapeHtml(label)}${escapeHtml(scoreText)}</span>`;
}

function renderConversationRows(logs, selectedCallSid = "") {
    if (!logs.length) {
        return `
            <tr>
                <td colspan="8">
                    <div class="empty-state">No matching conversations found for the selected filters.</div>
                </td>
            </tr>
        `;
    }

    return logs.map((log) => `
        <tr class="conversation-row ${log.sid && log.sid === selectedCallSid ? "is-selected" : ""}">
            <td>${escapeHtml(formatDateTime(log.timestamp))}</td>
            <td>${escapeHtml(log.agentName || "Customer Support")}</td>
            <td>
                <div>${escapeHtml(log.name || "-")}</div>
                <div class="muted-mini">${escapeHtml(log.phone || "-")}</div>
            </td>
            <td>
                <span class="status-pill ${statusCellClass(log.status)}">${escapeHtml(log.finalCategory || "Failed")}</span>
                <div class="muted-mini">${escapeHtml(log.rawStatus || "unknown")} | ${escapeHtml(String(log.duration ?? 0))}s</div>
            </td>
            <td>${escapeHtml(log.conversationSummary || "Summary not available.")}</td>
            <td>
                ${renderRelevanceText(log)}
                <div class="muted-mini">${escapeHtml(log.relevanceReason || "-")}</div>
            </td>
            <td>${escapeHtml(log.sid || "-")}</td>
            <td>
                <button
                    class="chat-open-btn"
                    data-action="open-conversation"
                    data-call-sid="${escapeHtml(log.sid || "")}"
                    ${log.sid ? "" : "disabled"}
                >
                    <i class="bi bi-chat-square-text" aria-hidden="true"></i> Chat
                </button>
                <div class="muted-mini">${escapeHtml(transcriptPreview(log.conversationTranscript))}</div>
            </td>
        </tr>
    `).join("");
}

function renderConversationModal(selectedLog, salesAgentGoal, isEvaluating) {
    if (!selectedLog) {
        return "";
    }

    const hasGoal = Boolean(String(salesAgentGoal || "").trim());
    const hasSid = Boolean(String(selectedLog.sid || "").trim());
    const evaluateLabel = isEvaluating
        ? "Evaluating..."
        : selectedLog.relevanceLabel
            ? "Re-evaluate with Groq"
            : "Evaluate with Groq";

    return `
        <div class="conversation-modal-backdrop" id="conversationModalBackdrop">
            <article class="conversation-modal" role="dialog" aria-modal="true" aria-label="Conversation details">
                <header class="conversation-modal-header">
                    <h3>Conversation Details</h3>
                    <button id="closeConversationModalBtn" class="btn btn-secondary"><i class="bi bi-x-lg" aria-hidden="true"></i> Close</button>
                </header>

                <div class="conversation-modal-meta">
                    <div><span>Date:</span> ${escapeHtml(formatDateTime(selectedLog.timestamp))}</div>
                    <div><span>Agent:</span> ${escapeHtml(selectedLog.agentName || "Customer Support")}</div>
                    <div><span>Contact:</span> ${escapeHtml(selectedLog.name || "-")} (${escapeHtml(selectedLog.phone || "-")})</div>
                    <div><span>Status:</span> ${escapeHtml(selectedLog.finalCategory || "Failed")} (${escapeHtml(selectedLog.rawStatus || "unknown")})</div>
                    <div><span>Duration:</span> ${escapeHtml(String(selectedLog.duration ?? 0))} seconds</div>
                    <div><span>SID:</span> ${escapeHtml(selectedLog.sid || "-")}</div>
                </div>

                <div class="conversation-modal-actions">
                    <button
                        id="evaluateRelevanceBtn"
                        class="btn btn-primary"
                        data-call-sid="${escapeHtml(selectedLog.sid || "")}"
                        ${!hasGoal || !hasSid || isEvaluating ? "disabled" : ""}
                    >
                        <i class="bi bi-cpu" aria-hidden="true"></i> ${escapeHtml(evaluateLabel)}
                    </button>
                    <p class="contacts-meta">Groq compares transcript against Home sales goal on backend.</p>
                </div>

                ${!hasGoal ? '<p class="modal-warning">Save a sales agent goal in Home section before evaluating relevance.</p>' : ""}

                <div class="relevance-summary-card">
                    <p><strong>Relevance:</strong> ${renderRelevanceText(selectedLog)}</p>
                    <p><strong>Reason:</strong> ${escapeHtml(selectedLog.relevanceReason || "Not evaluated yet.")}</p>
                    <p><strong>Goal Used:</strong> ${escapeHtml(selectedLog.relevanceGoal || salesAgentGoal || "-")}</p>
                    <p><strong>Evaluated At:</strong> ${escapeHtml(formatDateTime(selectedLog.relevanceEvaluatedAt) || "-")}</p>
                </div>

                <div class="conversation-modal-grid">
                    <section class="transcript-panel">
                        <h4>Summary</h4>
                        <p>${escapeHtml(selectedLog.conversationSummary || "Summary not available.")}</p>
                    </section>
                    <section class="transcript-panel">
                        <h4>Transcript</h4>
                        <p>${escapeHtml(selectedLog.conversationTranscript || "Transcript not available.")}</p>
                    </section>
                </div>
            </article>
        </div>
    `;
}

function renderFilterBar(filters) {
    const selected = String(filters.statusFilter || "all");

    return `
        <article class="panel-card">
            <div class="conversation-toolbar">
                <input
                    id="analyticsSearchInput"
                    class="analytics-search"
                    type="search"
                    placeholder="Search by contact, status, summary, transcript"
                    value="${escapeHtml(filters.searchText || "")}"
                >
            </div>
            <div class="conversation-pill-row">
                <label class="analytics-pill analytics-pill-input">
                    <span>Date After</span>
                    <input id="analyticsDateAfter" type="date" value="${escapeHtml(filters.dateAfter || "")}">
                </label>
                <label class="analytics-pill analytics-pill-input">
                    <span>Date Before</span>
                    <input id="analyticsDateBefore" type="date" value="${escapeHtml(filters.dateBefore || "")}">
                </label>
                <label class="analytics-pill analytics-pill-select">
                    <span>Status</span>
                    <select id="analyticsStatusFilter">
                        <option value="all" ${selected === "all" ? "selected" : ""}>All</option>
                        <option value="answered" ${selected === "answered" ? "selected" : ""}>Answered</option>
                        <option value="rejected" ${selected === "rejected" ? "selected" : ""}>Rejected</option>
                        <option value="not-answered" ${selected === "not-answered" ? "selected" : ""}>Not Answered</option>
                        <option value="failed" ${selected === "failed" ? "selected" : ""}>Failed</option>
                        <option value="skipped" ${selected === "skipped" ? "selected" : ""}>Skipped</option>
                    </select>
                </label>
            </div>
        </article>
    `;
}

export function renderAnalyticsSection(state, analyticsView = {}, modalView = {}) {
    const filters = {
        searchText: analyticsView.searchText || "",
        dateAfter: analyticsView.dateAfter || "",
        dateBefore: analyticsView.dateBefore || "",
        statusFilter: analyticsView.statusFilter || "all"
    };

    const callLogs = state.logs.filter((log) => log.type === "call");
    const filteredLogs = getFilteredLogs(callLogs, filters);
    const selectedCallSid = String(modalView.selectedCallSid || "");
    const selectedLog = selectedCallSid
        ? callLogs.find((log) => log.sid === selectedCallSid) || null
        : null;
    const isEvaluating = selectedLog && selectedCallSid === String(modalView.evaluatingCallSid || "");

    const answeredCount = callLogs.filter((log) => ["answered", "success"].includes(log.status)).length;
    const rejectedCount = callLogs.filter((log) => log.status === "rejected").length;
    const notAnsweredCount = callLogs.filter((log) => log.status === "not-answered").length;
    const failedCount = callLogs.filter((log) => log.status === "failed").length;
    const skippedCount = callLogs.filter((log) => log.status === "skipped").length;
    const totalAttempts = callLogs.length;

    const answeredWidth = totalAttempts ? Math.round((answeredCount / totalAttempts) * 100) : 0;
    const rejectedWidth = totalAttempts ? Math.round((rejectedCount / totalAttempts) * 100) : 0;
    const notAnsweredWidth = totalAttempts ? Math.round((notAnsweredCount / totalAttempts) * 100) : 0;
    const failedWidth = totalAttempts ? Math.round((failedCount / totalAttempts) * 100) : 0;
    const skippedWidth = totalAttempts ? Math.round((skippedCount / totalAttempts) * 100) : 0;

    return `
        <div class="panel-stack fade-in">
            <div class="grid-cards">
                ${statCard({
                    label: "Attempts",
                    value: String(totalAttempts),
                    helper: "Total calls"
                })}
                ${statCard({
                    label: "Answered",
                    value: String(answeredCount),
                    helper: formatPercent(answeredCount, totalAttempts),
                    tone: "success"
                })}
                ${statCard({
                    label: "Not Answered",
                    value: String(notAnsweredCount),
                    helper: formatPercent(notAnsweredCount, totalAttempts),
                    tone: notAnsweredCount ? "warning" : ""
                })}
                ${statCard({
                    label: "Failed",
                    value: String(failedCount),
                    helper: formatPercent(failedCount, totalAttempts),
                    tone: failedCount ? "danger" : ""
                })}
            </div>

            ${renderFilterBar(filters)}

            <div class="analytics-grid">
                <article class="panel-card">
                    <h3 class="control-title">Outcome Distribution</h3>
                    <p class="control-subtitle">Business outcome split from final Twilio call status.</p>
                    <div class="bar-block">
                        <div class="bar-row">
                            <span>Answered</span>
                            <div class="bar-track">
                                <div class="bar-fill success" style="width: ${answeredWidth}%;"></div>
                            </div>
                            <span>${answeredWidth}%</span>
                        </div>
                        <div class="bar-row">
                            <span>Rejected</span>
                            <div class="bar-track">
                                <div class="bar-fill rejected" style="width: ${rejectedWidth}%;"></div>
                            </div>
                            <span>${rejectedWidth}%</span>
                        </div>
                        <div class="bar-row">
                            <span>Not Answered</span>
                            <div class="bar-track">
                                <div class="bar-fill pending" style="width: ${notAnsweredWidth}%;"></div>
                            </div>
                            <span>${notAnsweredWidth}%</span>
                        </div>
                        <div class="bar-row">
                            <span>Failed</span>
                            <div class="bar-track">
                                <div class="bar-fill failed" style="width: ${failedWidth}%;"></div>
                            </div>
                            <span>${failedWidth}%</span>
                        </div>
                        <div class="bar-row">
                            <span>Skipped</span>
                            <div class="bar-track">
                                <div class="bar-fill skipped" style="width: ${skippedWidth}%;"></div>
                            </div>
                            <span>${skippedWidth}%</span>
                        </div>
                    </div>
                </article>

                <article class="panel-card">
                    <h3 class="control-title">Controls</h3>
                    <p class="control-subtitle">Clear analytics logs while keeping the contact queue unchanged.</p>
                    <div class="btn-row">
                        <button id="clearAnalyticsBtn" class="btn btn-secondary">
                            <i class="bi bi-eraser" aria-hidden="true"></i> Clear Logs
                        </button>
                    </div>
                    <p class="contacts-meta">Conversation summary and transcript come from backend call logs.</p>
                </article>
            </div>

            <article class="panel-card">
                <h3 class="control-title">Conversation Records</h3>
                <p class="contacts-meta">Date, agent, status, summary, relevance, and transcript preview.</p>
                <div class="table-scroll">
                    <table class="data-table conversation-table">
                        <thead>
                            <tr>
                                <th>Date</th>
                                <th>Agent</th>
                                <th>Contact</th>
                                <th>Call Status</th>
                                <th>Summary</th>
                                <th>Relevance</th>
                                <th>SID</th>
                                <th>Chat</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${renderConversationRows(filteredLogs.slice(0, 50), selectedCallSid)}
                        </tbody>
                    </table>
                </div>
            </article>

            ${renderConversationModal(selectedLog, state.settings.salesAgentDescription || "", Boolean(isEvaluating))}
        </div>
    `;
}
