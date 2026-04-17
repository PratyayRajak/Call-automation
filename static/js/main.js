import { renderLayout } from "./components/layout.js";
import {
    clearCallLogs,
    evaluateCallRelevance,
    fetchCallLogs,
    getAutomationJobStatus,
    listAutomationJobs,
    startAutomationJob,
    stopAutomationJob
} from "./services/callService.js";
import {
    clearContacts,
    clearLogs,
    clearStopRequest,
    getState,
    requestStop,
    resetContactStatuses,
    setActiveSection,
    setAllowForceRetry,
    setCallDelaySeconds,
    setContacts,
    setIsCalling,
    setLogs,
    setSalesAgentDescription,
    setSidebarCollapsed,
    toggleSidebarCollapsed,
    updateContactById
} from "./state/store.js";
import { clamp } from "./utils/format.js";
import { parseContactsCsv } from "./utils/csvParser.js";

const appRoot = document.getElementById("app");

let feedbackMessage = {
    type: "",
    text: ""
};

let feedbackTimer = null;
let activeAutomationJobId = "";
let automationPollTimer = null;
const seenResultIds = new Set();
let selectedConversationCallSid = "";
let evaluatingConversationCallSid = "";
const analyticsView = {
    searchText: "",
    dateAfter: "",
    dateBefore: "",
    statusFilter: "all"
};

function mapFinalCategoryToStatus(finalCategory) {
    if (finalCategory === "Answered") {
        return "answered";
    }

    if (finalCategory === "Rejected") {
        return "rejected";
    }

    if (finalCategory === "Not Answered") {
        return "not-answered";
    }

    if (finalCategory === "Skipped") {
        return "skipped";
    }

    return "failed";
}

function mapBackendLogToUiLog(log) {
    const finalCategory = log.final_category || "Failed";
    const status = mapFinalCategoryToStatus(finalCategory);
    const rawStatus = log.raw_twilio_status || "unknown";
    const duration = log.duration ?? 0;

    return {
        id: `${Date.now()}-${Math.random().toString(16).slice(2, 10)}`,
        type: "call",
        status,
        message: `${finalCategory} | ${rawStatus} | ${duration}s`,
        timestamp: log.event_timestamp || new Date().toISOString(),
        name: log.name || "",
        description: "",
        phone: log.phone || "",
        sid: log.call_sid || "",
        finalCategory,
        rawStatus,
        duration,
        retryCount: log.retry_count || 0,
        startTime: log.start_time || "",
        endTime: log.end_time || "",
        agentName: log.agent_name || "Customer Support",
        conversationId: log.conversation_id || "",
        conversationSummary: log.conversation_summary || "Summary not available.",
        conversationTranscript: log.conversation_transcript || "",
        relevanceLabel: log.relevance_label || "",
        relevanceScore: log.relevance_score,
        relevanceReason: log.relevance_reason || "",
        relevanceGoal: log.relevance_goal || "",
        relevanceModel: log.relevance_model || "",
        relevanceEvaluatedAt: log.relevance_evaluated_at || ""
    };
}

function upsertLogFromBackend(updatedRawLog) {
    if (!updatedRawLog || typeof updatedRawLog !== "object") {
        return;
    }

    const mappedLog = mapBackendLogToUiLog(updatedRawLog);
    const currentLogs = getState().logs.slice();

    if (!mappedLog.sid) {
        setLogs([mappedLog, ...currentLogs].slice(0, 200));
        return;
    }

    const targetIndex = currentLogs.findIndex((entry) => entry.type === "call" && entry.sid === mappedLog.sid);
    if (targetIndex >= 0) {
        currentLogs[targetIndex] = {
            ...currentLogs[targetIndex],
            ...mappedLog
        };
        setLogs(currentLogs.slice(0, 200));
        return;
    }

    setLogs([mappedLog, ...currentLogs].slice(0, 200));
}

function showFeedback(type, text, duration = 6000) {
    feedbackMessage = { type, text };

    if (feedbackTimer) {
        clearTimeout(feedbackTimer);
        feedbackTimer = null;
    }

    if (duration > 0) {
        feedbackTimer = window.setTimeout(() => {
            feedbackMessage = { type: "", text: "" };
            render();
        }, duration);
    }
}

function clearAutomationPolling() {
    if (automationPollTimer) {
        clearInterval(automationPollTimer);
        automationPollTimer = null;
    }
}

function startAutomationPolling() {
    clearAutomationPolling();
    automationPollTimer = window.setInterval(() => {
        void pollAutomationStatus();
    }, 3000);
}

function applyAutomationResult(result) {
    const status = result.status || mapFinalCategoryToStatus(result.final_category || "Failed");
    const message = `${result.final_category || "Failed"} | ${result.raw_twilio_status || "unknown"} | ${result.duration ?? 0}s`;

    if (result.contact_id) {
        updateContactById(result.contact_id, {
            status,
            lastResult: message,
            sid: result.sid || ""
        });
    } else {
        const fallbackContact = getState().contacts.find(
            (contact) => contact.phone === result.phone && contact.name === result.name
        );
        if (fallbackContact) {
            updateContactById(fallbackContact.id, {
                status,
                lastResult: message,
                sid: result.sid || ""
            });
        }
    }

}

function applyAutomationSnapshot(snapshot) {
    const results = Array.isArray(snapshot.results) ? snapshot.results : [];
    let hasNewResults = false;

    for (const result of results) {
        const resultId = result.result_id || `${result.phone}-${result.timestamp}-${result.final_category}`;
        if (seenResultIds.has(resultId)) {
            continue;
        }

        seenResultIds.add(resultId);
        applyAutomationResult(result);
        hasNewResults = true;
    }

    if (snapshot.status === "running") {
        return {
            hasNewResults,
            isTerminal: false
        };
    }

    clearAutomationPolling();
    setIsCalling(false);
    clearStopRequest();

    if (snapshot.status === "stopped") {
        for (const contact of getState().contacts) {
            if (contact.status === "idle") {
                updateContactById(contact.id, {
                    status: "stopped",
                    lastResult: "Stopped by user",
                    sid: ""
                });
            }
        }
        showFeedback("warning", "Automation stopped by user.", 6000);
    } else if (snapshot.status === "failed") {
        showFeedback("error", snapshot.error_message || "Automation job failed.", 7000);
    } else {
        showFeedback("success", "Automation completed for all contacts.", 6000);
    }

    activeAutomationJobId = "";

    return {
        hasNewResults,
        isTerminal: true
    };
}

async function pollAutomationStatus() {
    if (!activeAutomationJobId) {
        return;
    }

    try {
        const snapshot = await getAutomationJobStatus(activeAutomationJobId);
        const outcome = applyAutomationSnapshot(snapshot);

        if (outcome.hasNewResults || outcome.isTerminal) {
            await hydrateLogsFromBackend();
            render();
        }
    } catch (error) {
        clearAutomationPolling();
        setIsCalling(false);
        const message = error instanceof Error ? error.message : "Automation status polling failed.";
        showFeedback("error", message, 7000);
        render();
    }
}

function bindEvents() {
    document.querySelectorAll(".nav-link").forEach((button) => {
        button.addEventListener("click", () => {
            setActiveSection(button.dataset.section);

            if (window.innerWidth <= 1080) {
                setSidebarCollapsed(true);
            }

            render();
        });
    });

    document.querySelectorAll("[data-action='toggle-sidebar']").forEach((button) => {
        button.addEventListener("click", handleToggleSidebar);
    });

    const csvInput = document.getElementById("csvFileInput");
    if (csvInput) {
        csvInput.addEventListener("change", handleCsvUpload);
    }

    const startButton = document.getElementById("startCallingBtn");
    if (startButton) {
        startButton.addEventListener("click", handleStartCalling);
    }

    const stopButton = document.getElementById("stopCallingBtn");
    if (stopButton) {
        stopButton.addEventListener("click", handleStopCalling);
    }

    const clearContactsButton = document.getElementById("clearContactsBtn");
    if (clearContactsButton) {
        clearContactsButton.addEventListener("click", handleClearContacts);
    }

    const clearAnalyticsButton = document.getElementById("clearAnalyticsBtn");
    if (clearAnalyticsButton) {
        clearAnalyticsButton.addEventListener("click", handleClearAnalytics);
    }

    const delayInput = document.getElementById("callDelayInput");
    if (delayInput) {
        delayInput.addEventListener("change", handleDelayChange);
    }

    const allowRetryCheckbox = document.getElementById("allowRetryCheckbox");
    if (allowRetryCheckbox) {
        allowRetryCheckbox.addEventListener("change", handleAllowRetryToggle);
    }

    const saveSalesAgentDescriptionButton = document.getElementById("saveSalesAgentDescriptionBtn");
    if (saveSalesAgentDescriptionButton) {
        saveSalesAgentDescriptionButton.addEventListener("click", handleSaveSalesAgentDescription);
    }

    const analyticsSearchInput = document.getElementById("analyticsSearchInput");
    if (analyticsSearchInput) {
        analyticsSearchInput.addEventListener("change", handleAnalyticsSearch);
    }

    const analyticsDateAfter = document.getElementById("analyticsDateAfter");
    if (analyticsDateAfter) {
        analyticsDateAfter.addEventListener("change", handleAnalyticsDateAfter);
    }

    const analyticsDateBefore = document.getElementById("analyticsDateBefore");
    if (analyticsDateBefore) {
        analyticsDateBefore.addEventListener("change", handleAnalyticsDateBefore);
    }

    const analyticsStatusFilter = document.getElementById("analyticsStatusFilter");
    if (analyticsStatusFilter) {
        analyticsStatusFilter.addEventListener("change", handleAnalyticsStatusFilter);
    }

    document.querySelectorAll("[data-action='open-conversation']").forEach((button) => {
        button.addEventListener("click", handleOpenConversation);
    });

    const closeConversationModalButton = document.getElementById("closeConversationModalBtn");
    if (closeConversationModalButton) {
        closeConversationModalButton.addEventListener("click", handleCloseConversation);
    }

    const conversationModalBackdrop = document.getElementById("conversationModalBackdrop");
    if (conversationModalBackdrop) {
        conversationModalBackdrop.addEventListener("click", (event) => {
            if (event.target?.id === "conversationModalBackdrop") {
                handleCloseConversation();
            }
        });
    }

    const evaluateRelevanceButton = document.getElementById("evaluateRelevanceBtn");
    if (evaluateRelevanceButton) {
        evaluateRelevanceButton.addEventListener("click", handleEvaluateRelevance);
    }
}

function render() {
    appRoot.innerHTML = renderLayout(getState(), feedbackMessage, analyticsView, {
        selectedCallSid: selectedConversationCallSid,
        evaluatingCallSid: evaluatingConversationCallSid
    });
    bindEvents();
}

function handleToggleSidebar() {
    toggleSidebarCollapsed();
    render();
}

function initializeResponsiveSidebar() {
    if (window.innerWidth <= 1080 && !getState().settings.sidebarCollapsed) {
        setSidebarCollapsed(true);
    }
}

async function handleCsvUpload(event) {
    const file = event.target?.files?.[0];
    if (!file) {
        return;
    }

    try {
        const csvText = await file.text();
        const { contacts, rejectedRows, rejectedCount } = parseContactsCsv(csvText);

        setContacts(contacts);
        setActiveSection("calling");

        const importMessage = rejectedCount
            ? `Imported ${contacts.length} contacts. Skipped ${rejectedCount} invalid rows: ${rejectedRows.join(", ")}.`
            : `Imported ${contacts.length} contacts successfully.`;

        showFeedback("success", importMessage, 9000);
    } catch (error) {
        const message = error instanceof Error ? error.message : "CSV import failed.";
        showFeedback("error", message, 9000);
    } finally {
        event.target.value = "";
        render();
    }
}

async function handleStartCalling() {
    const state = getState();
    if (state.isCalling) {
        return;
    }

    if (!state.contacts.length) {
        showFeedback("error", "Upload a CSV campaign before starting automation.", 7000);
        render();
        return;
    }

    setIsCalling(true);
    clearStopRequest();
    resetContactStatuses();
    seenResultIds.clear();
    activeAutomationJobId = "";

    showFeedback("info", `Starting backend automation for ${state.contacts.length} contacts.`, 3500);
    render();

    try {
        const response = await startAutomationJob(getState().contacts, {
            salesAgentGoal: getState().settings.salesAgentDescription,
            callDelaySeconds: getState().settings.callDelaySeconds,
            forceRetry: getState().settings.allowForceRetry,
            maxWaitSeconds: 240
        });

        activeAutomationJobId = response.job_id;
        showFeedback("info", `Automation started. Job ID: ${response.job_id.slice(0, 8)}...`, 5000);

        applyAutomationSnapshot(response);
        await hydrateLogsFromBackend();
        startAutomationPolling();
        render();
    } catch (error) {
        clearAutomationPolling();
        setIsCalling(false);
        clearStopRequest();

        const message = error instanceof Error ? error.message : "Failed to start backend automation.";
        showFeedback("error", message, 7000);
        render();
    }
}

async function handleStopCalling() {
    if (!getState().isCalling) {
        return;
    }

    requestStop();
    showFeedback("warning", "Stop requested. Waiting for backend automation to pause safely.", 6000);
    render();

    if (!activeAutomationJobId) {
        return;
    }

    try {
        const snapshot = await stopAutomationJob(activeAutomationJobId);
        const outcome = applyAutomationSnapshot(snapshot);
        if (outcome.hasNewResults || outcome.isTerminal || snapshot.stop_requested) {
            await hydrateLogsFromBackend();
        }
        render();
    } catch (error) {
        const message = error instanceof Error ? error.message : "Failed to stop backend automation.";
        showFeedback("error", message, 7000);
        render();
    }
}

function handleClearContacts() {
    if (getState().isCalling) {
        return;
    }

    clearContacts();
    showFeedback("info", "Contact queue cleared from local storage.", 5000);
    render();
}

async function handleClearAnalytics() {
    try {
        await clearCallLogs();
        clearLogs();
        selectedConversationCallSid = "";
        showFeedback("info", "Analytics logs cleared.", 5000);
    } catch (error) {
        const message = error instanceof Error ? error.message : "Failed to clear analytics logs.";
        showFeedback("error", message, 7000);
    }

    render();
}

function handleDelayChange(event) {
    const rawValue = Number(event.target.value);
    const validValue = clamp(Number.isFinite(rawValue) ? rawValue : 15, 3, 120);

    setCallDelaySeconds(validValue);
    event.target.value = String(validValue);
    showFeedback("info", `Call interval set to ${validValue} seconds.`, 2800);
    render();
}

function handleAllowRetryToggle(event) {
    setAllowForceRetry(Boolean(event.target.checked));
    showFeedback(
        "info",
        event.target.checked
            ? "Manual retry override enabled for already-answered contacts."
            : "Already-answered contacts will be skipped.",
        2800
    );
    render();
}

function handleSaveSalesAgentDescription() {
    const input = document.getElementById("salesAgentDescriptionInput");
    if (!input) {
        return;
    }

    setSalesAgentDescription(input.value);
    showFeedback("success", "Sales agent description saved in local storage.", 3000);
    render();
}

function handleAnalyticsSearch(event) {
    analyticsView.searchText = event.target.value;
    render();
}

function handleAnalyticsDateAfter(event) {
    analyticsView.dateAfter = event.target.value;
    render();
}

function handleAnalyticsDateBefore(event) {
    analyticsView.dateBefore = event.target.value;
    render();
}

function handleAnalyticsStatusFilter(event) {
    analyticsView.statusFilter = event.target.value || "all";
    render();
}

function handleOpenConversation(event) {
    const callSid = String(event.currentTarget?.dataset?.callSid || "").trim();
    if (!callSid) {
        showFeedback("error", "Conversation SID is missing for this row.", 5000);
        render();
        return;
    }

    selectedConversationCallSid = callSid;
    render();
}

function handleCloseConversation() {
    selectedConversationCallSid = "";
    render();
}

async function handleEvaluateRelevance(event) {
    const callSid = String(event.currentTarget?.dataset?.callSid || selectedConversationCallSid || "").trim();
    if (!callSid) {
        showFeedback("error", "call_sid is missing for relevance evaluation.", 6000);
        render();
        return;
    }

    const agentGoal = String(getState().settings.salesAgentDescription || "").trim();
    if (!agentGoal) {
        showFeedback("error", "Save the sales agent goal in Home before evaluating relevance.", 7000);
        render();
        return;
    }

    const existingLog = getState().logs.find((entry) => entry.type === "call" && entry.sid === callSid);
    const forceRefresh = Boolean(existingLog?.relevanceLabel);

    evaluatingConversationCallSid = callSid;
    render();

    try {
        const payload = await evaluateCallRelevance(callSid, agentGoal, forceRefresh);

        if (payload.call_log) {
            upsertLogFromBackend(payload.call_log);
        } else {
            await hydrateLogsFromBackend();
        }

        selectedConversationCallSid = callSid;
        showFeedback(
            payload.cached ? "info" : "success",
            payload.cached
                ? "Using cached relevance result for current goal."
                : "Groq relevance evaluation completed.",
            5000
        );
    } catch (error) {
        const message = error instanceof Error ? error.message : "Failed to evaluate relevance.";
        showFeedback("error", message, 8000);
    } finally {
        evaluatingConversationCallSid = "";
        render();
    }
}

async function hydrateLogsFromBackend() {
    try {
        const response = await fetchCallLogs(200);
        const logs = Array.isArray(response.logs) ? response.logs.map(mapBackendLogToUiLog) : [];
        setLogs(logs);

        if (selectedConversationCallSid && !logs.some((log) => log.sid === selectedConversationCallSid)) {
            selectedConversationCallSid = "";
        }
    } catch (error) {
        console.warn("Failed to hydrate logs from backend", error);
    }
}

async function resumeRunningJobIfAvailable() {
    try {
        const payload = await listAutomationJobs(10);
        const runningJob = (payload.jobs || []).find((job) => job.status === "running" && !job.stop_requested);
        if (!runningJob) {
            return;
        }

        activeAutomationJobId = runningJob.job_id;
        setIsCalling(true);
        showFeedback("info", "Resumed active backend automation job.", 5000);
        applyAutomationSnapshot(runningJob);
        startAutomationPolling();
        await hydrateLogsFromBackend();
        render();
    } catch (error) {
        console.warn("Failed to resume automation job", error);
    }
}

async function initializeApp() {
    initializeResponsiveSidebar();
    await hydrateLogsFromBackend();
    render();
    await resumeRunningJobIfAvailable();
    render();
}

void initializeApp();
