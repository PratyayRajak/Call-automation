const E164_PATTERN = /^\+[1-9]\d{7,14}$/;

export function normalizePhone(rawValue) {
    const value = String(rawValue ?? "").trim();
    if (!value) {
        return "";
    }

    const startsWithPlus = value.startsWith("+");
    const digits = value.replace(/\D/g, "");
    return startsWithPlus ? `+${digits}` : `+${digits}`;
}

export function isValidE164(value) {
    return E164_PATTERN.test(String(value ?? "").trim());
}

export function normalizeName(rawValue) {
    return String(rawValue ?? "").replace(/\s+/g, " ").trim().slice(0, 50);
}

export function normalizeDescription(rawValue) {
    return String(rawValue ?? "").replace(/\s+/g, " ").trim().slice(0, 240);
}
