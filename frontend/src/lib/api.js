/**
 * API client for communicating with the FastAPI backend.
 */

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

class ApiError extends Error {
    constructor(message, status, data) {
        super(message);
        this.status = status;
        this.data = data;
    }
}

function getToken() {
    if (typeof window !== "undefined") {
        return localStorage.getItem("zoom_intel_token");
    }
    return null;
}

async function request(path, options = {}) {
    const token = getToken();
    const headers = {
        "Content-Type": "application/json",
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
        ...options.headers,
    };

    const res = await fetch(`${API_BASE}${path}`, {
        ...options,
        headers,
    });

    if (!res.ok) {
        let data;
        try {
            data = await res.json();
        } catch {
            data = { detail: res.statusText };
        }
        throw new ApiError(data.detail || "Request failed", res.status, data);
    }

    if (res.status === 204) return null;
    return res.json();
}

// ── Auth ──
export async function register(email, password, fullName) {
    const data = await request("/auth/register", {
        method: "POST",
        body: JSON.stringify({ email, password, full_name: fullName }),
    });
    if (data?.access_token) {
        localStorage.setItem("zoom_intel_token", data.access_token);
    }
    return data;
}

export async function login(email, password) {
    const data = await request("/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
    });
    if (data?.access_token) {
        localStorage.setItem("zoom_intel_token", data.access_token);
    }
    return data;
}

export function logout() {
    localStorage.removeItem("zoom_intel_token");
}

export function isAuthenticated() {
    return !!getToken();
}

export async function getMe() {
    return request("/auth/me");
}

// ── Zoom ──
export async function connectZoom() {
    return request("/auth/zoom/connect", { method: "POST" });
}

// ── Meetings ──
export async function listMeetings(status = null, limit = 50, offset = 0) {
    let path = `/meetings?limit=${limit}&offset=${offset}`;
    if (status) path += `&status=${status}`;
    return request(path);
}

export async function getMeeting(meetingId) {
    return request(`/meetings/${meetingId}`);
}

export async function approveMeeting(meetingId) {
    return request(`/meetings/${meetingId}/approve`, { method: "POST" });
}

export async function rerunMeeting(meetingId) {
    return request(`/meetings/${meetingId}/rerun`, { method: "POST" });
}

export async function deleteMeeting(meetingId) {
    return request(`/meetings/${meetingId}`, { method: "DELETE" });
}

// ── Dev Test ──
export async function triggerTestWebhook(topic = "Test Meeting") {
    return request(`/webhooks/zoom/test?topic=${encodeURIComponent(topic)}`, {
        method: "POST",
    });
}
