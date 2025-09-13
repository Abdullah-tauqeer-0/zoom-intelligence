import { useState, useEffect, useCallback } from "react";
import { useRouter } from "next/router";
import { listMeetings, isAuthenticated, logout, getMe, connectZoom } from "../lib/api";

const STATUS_CONFIG = {
    recording_pending: { label: "Recording", color: "bg-yellow-500/20 text-yellow-300 border-yellow-500/30" },
    downloading: { label: "Downloading", color: "bg-blue-500/20 text-blue-300 border-blue-500/30" },
    transcribing: { label: "Transcribing", color: "bg-cyan-500/20 text-cyan-300 border-cyan-500/30" },
    summarizing: { label: "Analyzing", color: "bg-purple-500/20 text-purple-300 border-purple-500/30" },
    ready: { label: "Ready", color: "bg-green-500/20 text-green-300 border-green-500/30" },
    approved: { label: "Approved", color: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30" },
    failed: { label: "Failed", color: "bg-red-500/20 text-red-300 border-red-500/30" },
};

function StatusBadge({ status }) {
    const config = STATUS_CONFIG[status] || STATUS_CONFIG.recording_pending;
    return (
        <span className={`status-badge border ${config.color}`}>
            {(status === "downloading" || status === "transcribing" || status === "summarizing") && (
                <span className="w-2 h-2 rounded-full bg-current animate-pulse" />
            )}
            {status === "ready" && <span className="w-2 h-2 rounded-full bg-green-400" />}
            {config.label}
        </span>
    );
}

function MeetingCard({ meeting, onClick }) {
    const date = meeting.start_time
        ? new Date(meeting.start_time).toLocaleDateString("en-US", {
            month: "short", day: "numeric", year: "numeric",
            hour: "2-digit", minute: "2-digit",
        })
        : "Date unknown";

    return (
        <button
            onClick={onClick}
            className="glass-card-hover p-5 w-full text-left group"
        >
            <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                    <h3 className="font-semibold text-white group-hover:text-primary-300 transition-colors truncate">
                        {meeting.topic || "Untitled Meeting"}
                    </h3>
                    <div className="flex items-center gap-3 mt-2 text-sm text-white/50">
                        <span className="flex items-center gap-1.5">
                            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                                    d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
                            </svg>
                            {date}
                        </span>
                        {meeting.duration_minutes && (
                            <span className="flex items-center gap-1.5">
                                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                                        d="M12 8v4l3 3m6-3a9 9 0 11-18 0 9 9 0 0118 0z" />
                                </svg>
                                {meeting.duration_minutes} min
                            </span>
                        )}
                    </div>
                    {meeting.host_email && (
                        <p className="text-xs text-white/30 mt-1">{meeting.host_email}</p>
                    )}
                </div>
                <StatusBadge status={meeting.status} />
            </div>
        </button>
    );
}

export default function DashboardPage() {
    const router = useRouter();
    const [meetings, setMeetings] = useState([]);
    const [loading, setLoading] = useState(true);
    const [user, setUser] = useState(null);
    const [statusFilter, setStatusFilter] = useState(null);

    const fetchMeetings = useCallback(async () => {
        try {
            const data = await listMeetings(statusFilter);
            setMeetings(data || []);
        } catch (err) {
            if (err.status === 401) {
                router.push("/");
            }
        } finally {
            setLoading(false);
        }
    }, [statusFilter, router]);

    useEffect(() => {
        if (!isAuthenticated()) {
            router.push("/");
            return;
        }
        getMe().then(setUser).catch(() => router.push("/"));
        fetchMeetings();

        // Auto-refresh every 10 seconds
        const interval = setInterval(fetchMeetings, 10000);
        return () => clearInterval(interval);
    }, [fetchMeetings, router]);

    const handleConnectZoom = async () => {
        try {
            const data = await connectZoom();
            if (data.authorization_url) {
                window.location.href = data.authorization_url;
            }
        } catch (err) {
            alert("Failed to connect Zoom: " + err.message);
        }
    };

    const handleLogout = () => {
        logout();
        router.push("/");
    };

    const statusFilters = [
        { value: null, label: "All" },
        { value: "ready", label: "Ready" },
        { value: "approved", label: "Approved" },
        { value: "summarizing", label: "Processing" },
        { value: "failed", label: "Failed" },
    ];

    return (
        <div className="min-h-screen">
            {/* Header */}
            <header className="border-b border-white/5 bg-surface-900/80 backdrop-blur-xl sticky top-0 z-50">
                <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
                    <div className="flex items-center gap-3">
                        <div className="w-9 h-9 bg-gradient-to-br from-primary-400 to-primary-600 rounded-lg flex items-center justify-center">
                            <svg className="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                                    d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
                            </svg>
                        </div>
                        <h1 className="text-lg font-bold gradient-text">Zoom Intelligence</h1>
                    </div>
                    <div className="flex items-center gap-4">
                        <button onClick={handleConnectZoom} className="btn-secondary text-sm">
                            <span className="flex items-center gap-2">
                                <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                                        d="M13.828 10.172a4 4 0 00-5.656 0l-4 4a4 4 0 105.656 5.656l1.102-1.101m-.758-4.899a4 4 0 005.656 0l4-4a4 4 0 00-5.656-5.656l-1.1 1.1" />
                                </svg>
                                Connect Zoom
                            </span>
                        </button>
                        {user && (
                            <span className="text-sm text-white/50">{user.email}</span>
                        )}
                        <button onClick={handleLogout} className="text-sm text-white/40 hover:text-white/70 transition-colors">
                            Sign Out
                        </button>
                    </div>
                </div>
            </header>

            {/* Main */}
            <main className="max-w-7xl mx-auto px-6 py-8">
                {/* Stats */}
                <div className="grid grid-cols-1 md:grid-cols-4 gap-4 mb-8">
                    {[
                        { label: "Total Meetings", value: meetings.length, icon: "📋", gradient: "from-primary-500/20 to-primary-600/5" },
                        { label: "Ready", value: meetings.filter(m => m.status === "ready").length, icon: "✅", gradient: "from-green-500/20 to-green-600/5" },
                        { label: "Processing", value: meetings.filter(m => ["downloading", "transcribing", "summarizing"].includes(m.status)).length, icon: "⚙️", gradient: "from-purple-500/20 to-purple-600/5" },
                        { label: "Failed", value: meetings.filter(m => m.status === "failed").length, icon: "⚠️", gradient: "from-red-500/20 to-red-600/5" },
                    ].map((stat, i) => (
                        <div key={i} className={`glass-card p-5 bg-gradient-to-br ${stat.gradient}`}>
                            <div className="flex items-center justify-between">
                                <div>
                                    <p className="text-sm text-white/50">{stat.label}</p>
                                    <p className="text-3xl font-bold mt-1">{stat.value}</p>
                                </div>
                                <span className="text-3xl">{stat.icon}</span>
                            </div>
                        </div>
                    ))}
                </div>

                {/* Filters */}
                <div className="flex items-center gap-2 mb-6">
                    {statusFilters.map((f) => (
                        <button
                            key={f.label}
                            onClick={() => { setStatusFilter(f.value); setLoading(true); }}
                            className={`px-4 py-2 rounded-xl text-sm font-medium transition-all ${statusFilter === f.value
                                    ? "bg-primary-500/20 text-primary-300 border border-primary-500/30"
                                    : "bg-white/5 text-white/50 border border-white/5 hover:bg-white/10 hover:text-white/80"
                                }`}
                        >
                            {f.label}
                        </button>
                    ))}
                </div>

                {/* Meeting List */}
                {loading ? (
                    <div className="flex items-center justify-center py-20">
                        <svg className="animate-spin h-8 w-8 text-primary-400" viewBox="0 0 24 24">
                            <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                            <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                        </svg>
                    </div>
                ) : meetings.length === 0 ? (
                    <div className="glass-card p-16 text-center">
                        <div className="text-6xl mb-4">🎥</div>
                        <h3 className="text-xl font-semibold mb-2">No meetings yet</h3>
                        <p className="text-white/50 mb-6 max-w-md mx-auto">
                            Connect your Zoom account and enable cloud recording. Meetings will
                            appear here automatically after they end.
                        </p>
                        <button onClick={handleConnectZoom} className="btn-primary">
                            Connect Zoom Account
                        </button>
                    </div>
                ) : (
                    <div className="space-y-3">
                        {meetings.map((meeting) => (
                            <MeetingCard
                                key={meeting.id}
                                meeting={meeting}
                                onClick={() => router.push(`/meetings/${meeting.id}`)}
                            />
                        ))}
                    </div>
                )}
            </main>
        </div>
    );
}
