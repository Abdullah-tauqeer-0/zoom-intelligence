import { useState, useEffect } from "react";
import { useRouter } from "next/router";
import { getMeeting, approveMeeting, rerunMeeting, deleteMeeting, isAuthenticated } from "../../lib/api";

const STATUS_COLORS = {
    recording_pending: "bg-yellow-500/20 text-yellow-300 border-yellow-500/30",
    downloading: "bg-blue-500/20 text-blue-300 border-blue-500/30",
    transcribing: "bg-cyan-500/20 text-cyan-300 border-cyan-500/30",
    summarizing: "bg-purple-500/20 text-purple-300 border-purple-500/30",
    ready: "bg-green-500/20 text-green-300 border-green-500/30",
    approved: "bg-emerald-500/20 text-emerald-300 border-emerald-500/30",
    failed: "bg-red-500/20 text-red-300 border-red-500/30",
};

const PRIORITY_COLORS = {
    low: "bg-slate-500/20 text-slate-300",
    medium: "bg-amber-500/20 text-amber-300",
    high: "bg-red-500/20 text-red-300",
};

function CollapsibleSection({ title, icon, defaultOpen = true, children }) {
    const [open, setOpen] = useState(defaultOpen);
    return (
        <div className="glass-card overflow-hidden">
            <button
                onClick={() => setOpen(!open)}
                className="w-full flex items-center justify-between px-6 py-4 hover:bg-white/5 transition-colors"
            >
                <div className="flex items-center gap-3">
                    <span className="text-xl">{icon}</span>
                    <h3 className="font-semibold text-white">{title}</h3>
                </div>
                <svg
                    className={`w-5 h-5 text-white/40 transition-transform ${open ? "rotate-180" : ""}`}
                    fill="none" viewBox="0 0 24 24" stroke="currentColor"
                >
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
                </svg>
            </button>
            {open && <div className="px-6 pb-5 border-t border-white/5 pt-4">{children}</div>}
        </div>
    );
}

function TranscriptViewer({ transcript }) {
    if (!transcript) return null;
    const segments = transcript.segments || [];

    return (
        <div className="space-y-2 max-h-[500px] overflow-y-auto pr-2">
            {segments.map((seg, i) => (
                <div key={i} className="flex gap-3 group hover:bg-white/5 rounded-lg p-2 -mx-2 transition-colors">
                    <div className="flex-shrink-0 w-16 text-right">
                        <span className="text-xs font-mono text-white/30 group-hover:text-white/50">
                            {formatTime(seg.t0)}
                        </span>
                    </div>
                    <div className="flex-1">
                        {seg.speaker && (
                            <span className="text-primary-400 text-sm font-semibold mr-2">
                                {seg.speaker}:
                            </span>
                        )}
                        <span className="text-white/80 text-sm">{seg.text}</span>
                    </div>
                </div>
            ))}
        </div>
    );
}

function ActionItemRow({ item, index }) {
    return (
        <tr className="border-b border-white/5 hover:bg-white/5 transition-colors">
            <td className="py-3 px-4">
                <span className="text-sm text-white/80">{item.task}</span>
            </td>
            <td className="py-3 px-4">
                <span className="text-sm font-medium text-primary-300">
                    {item.owner || "Unassigned"}
                </span>
            </td>
            <td className="py-3 px-4">
                <span className="text-sm text-white/60">
                    {item.due_date || "—"}
                    {item.is_suggested_date && (
                        <span className="ml-1 text-xs text-amber-400">(suggested)</span>
                    )}
                </span>
            </td>
            <td className="py-3 px-4">
                <span className={`status-badge ${PRIORITY_COLORS[item.priority] || PRIORITY_COLORS.medium}`}>
                    {item.priority}
                </span>
            </td>
        </tr>
    );
}

function formatTime(seconds) {
    if (seconds == null) return "0:00";
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export default function MeetingDetailPage() {
    const router = useRouter();
    const { id } = router.query;
    const [meeting, setMeeting] = useState(null);
    const [loading, setLoading] = useState(true);
    const [actionLoading, setActionLoading] = useState("");

    useEffect(() => {
        if (!isAuthenticated()) {
            router.push("/");
            return;
        }
        if (id) {
            fetchMeeting();
            // Auto-refresh if still processing
            const interval = setInterval(() => {
                if (["downloading", "transcribing", "summarizing", "recording_pending"].includes(meeting?.status)) {
                    fetchMeeting();
                }
            }, 5000);
            return () => clearInterval(interval);
        }
    }, [id]);

    const fetchMeeting = async () => {
        try {
            const data = await getMeeting(id);
            setMeeting(data);
        } catch (err) {
            if (err.status === 404) router.push("/dashboard");
        } finally {
            setLoading(false);
        }
    };

    const handleApprove = async () => {
        setActionLoading("approve");
        try {
            await approveMeeting(id);
            await fetchMeeting();
        } catch (err) {
            alert("Error: " + err.message);
        } finally {
            setActionLoading("");
        }
    };

    const handleRerun = async () => {
        setActionLoading("rerun");
        try {
            await rerunMeeting(id);
            await fetchMeeting();
        } catch (err) {
            alert("Error: " + err.message);
        } finally {
            setActionLoading("");
        }
    };

    const handleDelete = async () => {
        if (!confirm("Are you sure? This will permanently delete all meeting data.")) return;
        setActionLoading("delete");
        try {
            await deleteMeeting(id);
            router.push("/dashboard");
        } catch (err) {
            alert("Error: " + err.message);
        } finally {
            setActionLoading("");
        }
    };

    const handleCopyMarkdown = () => {
        if (!analysis) return;
        const md = [
            `# ${meeting.topic || "Meeting Summary"}`,
            "",
            `## Summary`,
            analysis.summary_long || analysis.summary_short || "",
            "",
            analysis.decisions?.length ? `## Decisions\n${analysis.decisions.map(d => `- **${d.decision}**${d.context ? ` — ${d.context}` : ""}`).join("\n")}` : "",
            "",
            analysis.action_items?.length ? `## Action Items\n${analysis.action_items.map(a => `- [ ] ${a.task} — *${a.owner || "Unassigned"}*${a.due_date ? ` (due: ${a.due_date})` : ""}`).join("\n")}` : "",
            "",
            analysis.risks?.length ? `## Risks\n${analysis.risks.map(r => `- ⚠️ ${r.risk}${r.mitigation ? ` → ${r.mitigation}` : ""}`).join("\n")}` : "",
        ].filter(Boolean).join("\n");

        navigator.clipboard.writeText(md);
        alert("Copied to clipboard!");
    };

    if (loading) {
        return (
            <div className="min-h-screen flex items-center justify-center">
                <svg className="animate-spin h-10 w-10 text-primary-400" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
            </div>
        );
    }

    if (!meeting) return null;

    const latestOutput = meeting.llm_outputs?.length
        ? meeting.llm_outputs.reduce((a, b) => (a.version > b.version ? a : b))
        : null;
    const analysis = latestOutput?.output || null;
    const transcript = meeting.transcripts?.[0] || null;

    return (
        <div className="min-h-screen">
            {/* Header */}
            <header className="border-b border-white/5 bg-surface-900/80 backdrop-blur-xl sticky top-0 z-50">
                <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
                    <div className="flex items-center gap-4">
                        <button
                            onClick={() => router.push("/dashboard")}
                            className="text-white/40 hover:text-white transition-colors"
                        >
                            <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M10 19l-7-7m0 0l7-7m-7 7h18" />
                            </svg>
                        </button>
                        <div>
                            <h1 className="font-bold text-lg">{meeting.topic || "Untitled Meeting"}</h1>
                            <div className="flex items-center gap-3 text-sm text-white/40">
                                {meeting.start_time && (
                                    <span>
                                        {new Date(meeting.start_time).toLocaleDateString("en-US", {
                                            month: "long", day: "numeric", year: "numeric",
                                            hour: "2-digit", minute: "2-digit",
                                        })}
                                    </span>
                                )}
                                {meeting.duration_minutes && <span>• {meeting.duration_minutes} min</span>}
                                {meeting.host_email && <span>• {meeting.host_email}</span>}
                            </div>
                        </div>
                    </div>
                    <div className="flex items-center gap-3">
                        <span className={`status-badge border ${STATUS_COLORS[meeting.status] || ""}`}>
                            {meeting.status}
                        </span>
                        {analysis && (
                            <button onClick={handleCopyMarkdown} className="btn-secondary text-sm">
                                📋 Copy as Markdown
                            </button>
                        )}
                        {meeting.status === "ready" && (
                            <button
                                onClick={handleApprove}
                                disabled={actionLoading === "approve"}
                                className="btn-primary text-sm"
                            >
                                {actionLoading === "approve" ? "Approving..." : "✅ Approve"}
                            </button>
                        )}
                    </div>
                </div>
            </header>

            {/* Main content */}
            <main className="max-w-7xl mx-auto px-6 py-8 space-y-6">

                {/* Error message */}
                {meeting.status === "failed" && meeting.error_message && (
                    <div className="bg-red-500/10 border border-red-500/20 rounded-2xl p-5 animate-slide-up">
                        <div className="flex items-center gap-3 mb-2">
                            <span className="text-red-400 text-lg">⚠️</span>
                            <h3 className="font-semibold text-red-300">Processing Failed</h3>
                        </div>
                        <p className="text-sm text-red-300/70 ml-8">{meeting.error_message}</p>
                        <button onClick={handleRerun} className="btn-secondary text-sm mt-3 ml-8">
                            🔄 Retry Pipeline
                        </button>
                    </div>
                )}

                {/* Processing status */}
                {["downloading", "transcribing", "summarizing"].includes(meeting.status) && (
                    <div className="glass-card p-8 text-center animate-fade-in">
                        <div className="inline-flex items-center justify-center w-16 h-16 bg-primary-500/10 rounded-2xl mb-4">
                            <svg className="animate-spin h-8 w-8 text-primary-400" viewBox="0 0 24 24">
                                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                            </svg>
                        </div>
                        <h3 className="text-lg font-semibold mb-1">
                            {meeting.status === "downloading" && "Downloading recording..."}
                            {meeting.status === "transcribing" && "Transcribing audio..."}
                            {meeting.status === "summarizing" && "AI is analyzing the conversation..."}
                        </h3>
                        <p className="text-sm text-white/50">This usually takes 1-3 minutes</p>
                    </div>
                )}

                {/* Analysis sections */}
                {analysis && (
                    <div className="space-y-4 animate-slide-up">
                        {/* Short Summary */}
                        <CollapsibleSection title="Executive Summary" icon="📌">
                            <p className="text-white/80 text-sm leading-relaxed">
                                {analysis.summary_short}
                            </p>
                        </CollapsibleSection>

                        {/* Detailed Summary */}
                        <CollapsibleSection title="Detailed Summary" icon="📝" defaultOpen={false}>
                            <div className="text-white/70 text-sm leading-relaxed whitespace-pre-line">
                                {analysis.summary_long}
                            </div>
                        </CollapsibleSection>

                        {/* Decisions */}
                        {analysis.decisions?.length > 0 && (
                            <CollapsibleSection title={`Decisions (${analysis.decisions.length})`} icon="⚖️">
                                <div className="space-y-3">
                                    {analysis.decisions.map((d, i) => (
                                        <div key={i} className="bg-white/5 rounded-xl p-4">
                                            <p className="text-white/90 font-medium text-sm">{d.decision}</p>
                                            {d.context && (
                                                <p className="text-white/50 text-xs mt-1">{d.context}</p>
                                            )}
                                        </div>
                                    ))}
                                </div>
                            </CollapsibleSection>
                        )}

                        {/* Action Items */}
                        {analysis.action_items?.length > 0 && (
                            <CollapsibleSection title={`Action Items (${analysis.action_items.length})`} icon="✅">
                                <div className="overflow-x-auto">
                                    <table className="w-full">
                                        <thead>
                                            <tr className="border-b border-white/10">
                                                <th className="text-left text-xs font-semibold text-white/50 uppercase tracking-wider py-3 px-4">Task</th>
                                                <th className="text-left text-xs font-semibold text-white/50 uppercase tracking-wider py-3 px-4">Owner</th>
                                                <th className="text-left text-xs font-semibold text-white/50 uppercase tracking-wider py-3 px-4">Due Date</th>
                                                <th className="text-left text-xs font-semibold text-white/50 uppercase tracking-wider py-3 px-4">Priority</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {analysis.action_items.map((item, i) => (
                                                <ActionItemRow key={i} item={item} index={i} />
                                            ))}
                                        </tbody>
                                    </table>
                                </div>
                            </CollapsibleSection>
                        )}

                        {/* Risks */}
                        {analysis.risks?.length > 0 && (
                            <CollapsibleSection title={`Risks & Blockers (${analysis.risks.length})`} icon="⚠️" defaultOpen={false}>
                                <div className="space-y-3">
                                    {analysis.risks.map((r, i) => (
                                        <div key={i} className="bg-red-500/5 border border-red-500/10 rounded-xl p-4">
                                            <p className="text-red-300/90 text-sm font-medium">{r.risk}</p>
                                            {r.mitigation && (
                                                <p className="text-white/50 text-xs mt-1">
                                                    <span className="text-green-400">Mitigation:</span> {r.mitigation}
                                                </p>
                                            )}
                                        </div>
                                    ))}
                                </div>
                            </CollapsibleSection>
                        )}

                        {/* Open Questions */}
                        {analysis.open_questions?.length > 0 && (
                            <CollapsibleSection title={`Open Questions (${analysis.open_questions.length})`} icon="❓" defaultOpen={false}>
                                <ul className="space-y-2">
                                    {analysis.open_questions.map((q, i) => (
                                        <li key={i} className="flex items-start gap-2 text-sm text-white/70">
                                            <span className="text-primary-400 mt-0.5">•</span>
                                            {q}
                                        </li>
                                    ))}
                                </ul>
                            </CollapsibleSection>
                        )}

                        {/* Follow-up Email */}
                        {analysis.follow_up_email && (
                            <CollapsibleSection title="Follow-up Email Draft" icon="✉️" defaultOpen={false}>
                                <div className="bg-white/5 rounded-xl p-4 text-sm text-white/70 whitespace-pre-line font-mono">
                                    {analysis.follow_up_email}
                                </div>
                                <button
                                    onClick={() => {
                                        navigator.clipboard.writeText(analysis.follow_up_email);
                                        alert("Email copied!");
                                    }}
                                    className="btn-secondary text-sm mt-3"
                                >
                                    📋 Copy Email
                                </button>
                            </CollapsibleSection>
                        )}
                    </div>
                )}

                {/* Transcript */}
                {transcript && (
                    <CollapsibleSection title="Transcript" icon="📜" defaultOpen={!analysis}>
                        <div className="flex items-center gap-4 mb-4 text-xs text-white/40">
                            <span>Source: {transcript.source}</span>
                            <span>Language: {transcript.language}</span>
                            <span>Segments: {transcript.segments?.length || 0}</span>
                        </div>
                        <TranscriptViewer transcript={transcript} />
                    </CollapsibleSection>
                )}

                {/* Actions bar */}
                <div className="flex items-center justify-between pt-4 border-t border-white/5">
                    <div className="flex items-center gap-3">
                        <button onClick={handleRerun} disabled={!!actionLoading} className="btn-secondary text-sm">
                            🔄 Re-run Analysis
                        </button>
                    </div>
                    <button onClick={handleDelete} disabled={!!actionLoading} className="text-sm text-red-400/60 hover:text-red-400 transition-colors">
                        🗑️ Delete Meeting
                    </button>
                </div>
            </main>
        </div>
    );
}
