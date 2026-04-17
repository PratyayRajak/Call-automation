import {
    isValidE164,
    normalizeDescription,
    normalizeName,
    normalizePhone
} from "./validators.js";

function normalizeHeader(value) {
    return String(value ?? "")
        .trim()
        .toLowerCase()
        .replace(/[_-]+/g, " ")
        .replace(/\s+/g, " ");
}

function parseCsvRows(csvText) {
    const rows = [];
    let currentRow = [];
    let currentValue = "";
    let inQuotes = false;

    for (let i = 0; i < csvText.length; i += 1) {
        const character = csvText[i];

        if (character === '"') {
            const escapedQuote = inQuotes && csvText[i + 1] === '"';
            if (escapedQuote) {
                currentValue += '"';
                i += 1;
            } else {
                inQuotes = !inQuotes;
            }
            continue;
        }

        if (!inQuotes && character === ",") {
            currentRow.push(currentValue.trim());
            currentValue = "";
            continue;
        }

        if (!inQuotes && (character === "\n" || character === "\r")) {
            if (character === "\r" && csvText[i + 1] === "\n") {
                i += 1;
            }

            currentRow.push(currentValue.trim());
            rows.push(currentRow);
            currentRow = [];
            currentValue = "";
            continue;
        }

        currentValue += character;
    }

    if (currentValue.length || currentRow.length) {
        currentRow.push(currentValue.trim());
        rows.push(currentRow);
    }

    return rows.filter((row) => row.some((cell) => String(cell).trim() !== ""));
}

function findHeaderIndex(headers, aliases) {
    const normalizedAliases = aliases.map((alias) => normalizeHeader(alias));
    return headers.findIndex((header) => normalizedAliases.includes(header));
}

function buildContact(name, description, phone) {
    return {
        id: `${Date.now()}-${Math.random().toString(16).slice(2, 10)}`,
        name,
        description,
        phone,
        status: "idle",
        lastResult: "Not called yet",
        sid: ""
    };
}

export function parseContactsCsv(csvText) {
    const rows = parseCsvRows(csvText);
    if (rows.length < 2) {
        throw new Error("CSV must include a header row and at least one contact row.");
    }

    const headers = rows[0].map((header) => normalizeHeader(header));

    const nameIndex = findHeaderIndex(headers, ["name", "customer name", "full name"]);
    const descriptionIndex = findHeaderIndex(headers, ["description", "notes", "details"]);
    const phoneIndex = findHeaderIndex(headers, ["phone", "phone number", "number", "mobile", "phone no"]);

    if (nameIndex === -1 || descriptionIndex === -1 || phoneIndex === -1) {
        throw new Error("CSV headers must include name, description, and phone number columns.");
    }

    const contacts = [];
    const rejectedRows = [];

    rows.slice(1).forEach((row, index) => {
        const rowNumber = index + 2;
        const name = normalizeName(row[nameIndex]);
        const description = normalizeDescription(row[descriptionIndex]);
        const phone = normalizePhone(row[phoneIndex]);

        if (!name && !description && !phone) {
            return;
        }

        if (!name || !isValidE164(phone)) {
            rejectedRows.push(rowNumber);
            return;
        }

        contacts.push(buildContact(name, description, phone));
    });

    if (!contacts.length) {
        throw new Error("No valid contacts found. Ensure phone numbers are in E.164 format (example: +919876543210).");
    }

    return {
        contacts,
        rejectedRows,
        rejectedCount: rejectedRows.length
    };
}
