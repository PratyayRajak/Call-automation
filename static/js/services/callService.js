async function readJson(response) {
    try {
        return await response.json();
    } catch {
        return {};
    }
}

export async function startAutomationJob(contacts, options = {}) {
    const response = await fetch("/automation/start", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            contacts,
            sales_agent_goal: String(options.salesAgentGoal || ""),
            call_delay_seconds: Number(options.callDelaySeconds) || 15,
            force_retry: Boolean(options.forceRetry),
            max_wait_seconds: Number(options.maxWaitSeconds) || 240
        })
    });

    const payload = await readJson(response);
    if (!response.ok || payload.status === "error") {
        throw new Error(payload.message || "Failed to start backend automation.");
    }

    return payload;
}

export async function getAutomationJobStatus(jobId) {
    const response = await fetch(`/automation/${encodeURIComponent(jobId)}`);
    const payload = await readJson(response);

    if (!response.ok || payload.status === "error") {
        throw new Error(payload.message || "Failed to get automation status.");
    }

    return payload;
}

export async function stopAutomationJob(jobId) {
    const response = await fetch(`/automation/${encodeURIComponent(jobId)}/stop`, {
        method: "POST"
    });

    const payload = await readJson(response);
    if (!response.ok || payload.status === "error") {
        throw new Error(payload.message || "Failed to stop automation job.");
    }

    return payload;
}

export async function listAutomationJobs(limit = 20) {
    const response = await fetch(`/automation?limit=${encodeURIComponent(limit)}`);
    const payload = await readJson(response);

    if (!response.ok) {
        throw new Error(payload.message || "Failed to fetch automation jobs.");
    }

    return payload;
}

export async function fetchCallLogs(limit = 200) {
    const response = await fetch(`/call-logs?limit=${encodeURIComponent(limit)}`);
    const payload = await readJson(response);

    if (!response.ok) {
        throw new Error(payload.message || "Failed to fetch call logs.");
    }

    return payload;
}

export async function clearCallLogs() {
    const response = await fetch("/call-logs", {
        method: "DELETE"
    });
    const payload = await readJson(response);

    if (!response.ok || payload.status === "error") {
        throw new Error(payload.message || "Failed to clear call logs.");
    }

    return payload;
}

export async function evaluateCallRelevance(callSid, agentGoal, forceRefresh = false) {
    const response = await fetch("/call-logs/evaluate-relevance", {
        method: "POST",
        headers: {
            "Content-Type": "application/json"
        },
        body: JSON.stringify({
            call_sid: String(callSid || ""),
            agent_goal: String(agentGoal || ""),
            force_refresh: Boolean(forceRefresh)
        })
    });

    const payload = await readJson(response);
    if (!response.ok || payload.status === "error") {
        throw new Error(payload.detail || payload.message || "Failed to evaluate relevance.");
    }

    return payload;
}
