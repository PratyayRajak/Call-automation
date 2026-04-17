import { clamp } from "../utils/format.js";

const STORAGE_KEYS = {
    contacts: "aiCaller.contacts.v1",
    logs: "aiCaller.logs.v1",
    settings: "aiCaller.settings.v1"
};

const DEFAULT_SETTINGS = {
    callDelaySeconds: 15,
    sidebarCollapsed: false,
    allowForceRetry: false,
    salesAgentDescription: ""
};

function readJson(key, fallbackValue) {
    try {
        const rawValue = localStorage.getItem(key);
        if (!rawValue) {
            return fallbackValue;
        }

        return JSON.parse(rawValue);
    } catch {
        return fallbackValue;
    }
}

function writeJson(key, value) {
    localStorage.setItem(key, JSON.stringify(value));
}

function normalizeContact(contact) {
    return {
        id: String(contact?.id ?? `${Date.now()}-${Math.random().toString(16).slice(2, 10)}`),
        name: String(contact?.name ?? "").trim(),
        description: String(contact?.description ?? "").trim(),
        phone: String(contact?.phone ?? "").trim(),
        status: String(contact?.status ?? "idle"),
        lastResult: String(contact?.lastResult ?? "Not called yet"),
        sid: String(contact?.sid ?? "")
    };
}

const persistedSettings = readJson(STORAGE_KEYS.settings, DEFAULT_SETTINGS);

const state = {
    activeSection: "home",
    contacts: readJson(STORAGE_KEYS.contacts, []).map(normalizeContact),
    logs: readJson(STORAGE_KEYS.logs, []),
    settings: {
        ...DEFAULT_SETTINGS,
        ...persistedSettings,
        callDelaySeconds: clamp(Number(persistedSettings?.callDelaySeconds ?? DEFAULT_SETTINGS.callDelaySeconds), 3, 120),
        sidebarCollapsed: Boolean(persistedSettings?.sidebarCollapsed ?? DEFAULT_SETTINGS.sidebarCollapsed),
        allowForceRetry: Boolean(persistedSettings?.allowForceRetry ?? DEFAULT_SETTINGS.allowForceRetry),
        salesAgentDescription: String(persistedSettings?.salesAgentDescription ?? DEFAULT_SETTINGS.salesAgentDescription)
    },
    isCalling: false,
    stopRequested: false
};

export function getState() {
    return state;
}

export function setActiveSection(section) {
    state.activeSection = section;
}

export function setContacts(contacts) {
    state.contacts = contacts.map(normalizeContact);
    writeJson(STORAGE_KEYS.contacts, state.contacts);
}

export function clearContacts() {
    state.contacts = [];
    writeJson(STORAGE_KEYS.contacts, state.contacts);
}

export function updateContactById(contactId, patch) {
    state.contacts = state.contacts.map((contact) => {
        if (contact.id !== contactId) {
            return contact;
        }

        return {
            ...contact,
            ...patch
        };
    });

    writeJson(STORAGE_KEYS.contacts, state.contacts);
}

export function resetContactStatuses() {
    state.contacts = state.contacts.map((contact) => ({
        ...contact,
        status: "idle",
        lastResult: "Not called yet",
        sid: ""
    }));

    writeJson(STORAGE_KEYS.contacts, state.contacts);
}

export function setIsCalling(value) {
    state.isCalling = Boolean(value);
}

export function requestStop() {
    state.stopRequested = true;
}

export function clearStopRequest() {
    state.stopRequested = false;
}

export function setLogs(entries) {
    state.logs = Array.isArray(entries) ? entries.slice(0, 200) : [];
    writeJson(STORAGE_KEYS.logs, state.logs);
}

export function clearLogs() {
    state.logs = [];
    writeJson(STORAGE_KEYS.logs, state.logs);
}

export function setCallDelaySeconds(seconds) {
    state.settings.callDelaySeconds = clamp(Number(seconds) || DEFAULT_SETTINGS.callDelaySeconds, 3, 120);
    writeJson(STORAGE_KEYS.settings, state.settings);
}

export function setSidebarCollapsed(value) {
    state.settings.sidebarCollapsed = Boolean(value);
    writeJson(STORAGE_KEYS.settings, state.settings);
}

export function toggleSidebarCollapsed() {
    state.settings.sidebarCollapsed = !state.settings.sidebarCollapsed;
    writeJson(STORAGE_KEYS.settings, state.settings);
}

export function setAllowForceRetry(value) {
    state.settings.allowForceRetry = Boolean(value);
    writeJson(STORAGE_KEYS.settings, state.settings);
}

export function setSalesAgentDescription(value) {
    state.settings.salesAgentDescription = String(value ?? "").slice(0, 5000);
    writeJson(STORAGE_KEYS.settings, state.settings);
}
