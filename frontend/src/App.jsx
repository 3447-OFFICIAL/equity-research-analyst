import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle,
  Download,
  FileText,
  Loader2,
  LogOut,
  PlayCircle,
  RefreshCw,
} from "lucide-react";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "http://localhost:8000").replace(
  /\/+$/,
  "",
);

function buildWsUrl(taskId, ticket) {
  const wsBase = API_BASE.replace(/^http/i, "ws");
  return `${wsBase}/ws/reports/stream/${encodeURIComponent(taskId)}?ticket=${encodeURIComponent(ticket)}`;
}

const REC_STYLES = {
  BUY: "bg-emerald-900/50 text-emerald-200 border-emerald-700",
  SELL: "bg-rose-900/50 text-rose-200 border-rose-700",
  HOLD: "bg-amber-900/50 text-amber-200 border-amber-700",
};

const SECTIONS = [
  ["bull_case", "Bull Case"],
  ["bear_case", "Bear Case"],
  ["risk_factors", "Risk Factors"],
  ["valuation", "Valuation"],
];

export default function App() {
  const [token, setToken] = useState(() => sessionStorage.getItem("era_token") || "");
  const [user, setUser] = useState(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);

  const [ticker, setTicker] = useState("AAPL");
  const [cik, setCik] = useState("0000320193");
  const [formError, setFormError] = useState("");
  const [taskId, setTaskId] = useState(null);
  const [progress, setProgress] = useState(0);
  const [status, setStatus] = useState("idle");
  const [stage, setStage] = useState("");
  const [report, setReport] = useState(null);
  const [taskError, setTaskError] = useState("");

  const [history, setHistory] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const pollRef = useRef(null);
  const wsRef = useRef(null);

  const clearStreams = useCallback(() => {
    if (wsRef.current) {
      wsRef.current.close();
      wsRef.current = null;
    }
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const logout = useCallback(() => {
    clearStreams();
    sessionStorage.removeItem("era_token");
    setToken("");
    setUser(null);
    setReport(null);
    setHistory([]);
    setStatus("idle");
    setTaskId(null);
    setProgress(0);
    setStage("");
    setTaskError("");
  }, [clearStreams]);

  const apiFetch = useCallback(
    async (path, options = {}) => {
      const headers = { ...(options.headers || {}) };
      if (token) {
        headers.Authorization = `Bearer ${token}`;
      }
      const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
      if (res.status === 401 && token) {
        logout();
        throw new Error("Session expired. Please sign in again.");
      }
      return res;
    },
    [token, logout],
  );

  const loadHistory = useCallback(async () => {
    if (!token) return;
    setHistoryLoading(true);
    setHistoryError("");
    try {
      const res = await apiFetch("/reports?limit=20&offset=0");
      if (!res.ok) {
        throw new Error("Could not load recent reports.");
      }
      const data = await res.json();
      setHistory(data.items || []);
    } catch (err) {
      setHistoryError(err.message);
    } finally {
      setHistoryLoading(false);
    }
  }, [token, apiFetch]);

  useEffect(() => {
    if (!token) return;
    let active = true;
    (async () => {
      try {
        const res = await apiFetch("/v1/auth/me");
        if (!res.ok) {
          logout();
          return;
        }
        const data = await res.json();
        if (active) setUser(data);
        await loadHistory();
      } catch {
        if (active) setAuthError("Unable to reach the API server.");
      }
    })();
    return () => {
      active = false;
      clearStreams();
    };
  }, [token, apiFetch, logout, loadHistory, clearStreams]);

  const fetchTaskReport = useCallback(
    async (id) => {
      const res = await apiFetch(`/reports/task/${encodeURIComponent(id)}`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "Failed to fetch report status.");
      }
      const data = await res.json();
      if (data.report_status === "SUCCESS" && data.report) {
        clearStreams();
        setReport(data.report);
        setStatus("completed");
        setProgress(100);
        setStage("Report ready");
        setTaskError("");
        loadHistory();
        return true;
      }
      if (data.report_status === "FAILURE") {
        clearStreams();
        setStatus("failed");
        setProgress(100);
        setStage("Failed");
        setTaskError(data.error || "Report generation failed.");
        loadHistory();
        return true;
      }
      return false;
    },
    [apiFetch, clearStreams, loadHistory],
  );

  const startPollingFallback = useCallback(
    (id) => {
      if (pollRef.current) return;
      pollRef.current = setInterval(() => {
        fetchTaskReport(id).catch((err) => {
          clearStreams();
          setStatus("failed");
          setTaskError(err.message);
        });
      }, 2500);
    },
    [fetchTaskReport, clearStreams],
  );

  const streamProgress = useCallback(
    async (id) => {
      clearStreams();
      try {
        const ticketRes = await apiFetch("/v1/auth/ws-ticket", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ task_id: id }),
        });
        if (!ticketRes.ok) {
          startPollingFallback(id);
          return;
        }
        const { ticket } = await ticketRes.json();
        const ws = new WebSocket(buildWsUrl(id, ticket));
        wsRef.current = ws;

        ws.onmessage = (event) => {
          try {
            const data = JSON.parse(event.data);
            if (data.status === "heartbeat") return;
            if (typeof data.progress === "number") setProgress(data.progress);
            if (data.current_agent) setStage(data.current_agent);
            if (data.status === "completed" || data.status === "failed") {
              ws.close();
              fetchTaskReport(id).catch((err) => {
                setStatus("failed");
                setTaskError(err.message);
              });
            }
          } catch {
            // Ignore malformed frame and rely on polling fallback.
          }
        };
        ws.onerror = () => {
          ws.close();
          startPollingFallback(id);
        };
        ws.onclose = () => {
          wsRef.current = null;
        };
      } catch {
        startPollingFallback(id);
      }
    },
    [apiFetch, clearStreams, fetchTaskReport, startPollingFallback],
  );

  const handleLogin = async (e) => {
    e.preventDefault();
    setAuthError("");
    setAuthLoading(true);
    try {
      const form = new URLSearchParams();
      form.set("username", email.trim());
      form.set("password", password);
      const res = await fetch(`${API_BASE}/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body: form.toString(),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "Invalid email or password.");
      }
      sessionStorage.setItem("era_token", data.access_token);
      setToken(data.access_token);
      setUser(data.user || null);
      setPassword("");
    } catch (err) {
      setAuthError(err.message || "Unable to sign in.");
    } finally {
      setAuthLoading(false);
    }
  };

  const handleGenerate = async (e) => {
    e.preventDefault();
    setFormError("");
    setTaskError("");
    setReport(null);

    const cleanTicker = ticker.trim().toUpperCase();
    const cleanCik = cik.trim();
    if (!/^[A-Z]{1,5}(\.[A-Z])?$/.test(cleanTicker)) {
      setFormError("Enter a valid stock ticker (1–5 letters, optional .A share class).");
      return;
    }
    if (!/^\d{1,10}$/.test(cleanCik)) {
      setFormError("Enter a valid numeric SEC CIK (1–10 digits).");
      return;
    }

    setStatus("processing");
    setProgress(5);
    setStage("Queuing report task...");
    try {
      const res = await apiFetch(
        `/reports/${encodeURIComponent(cleanTicker)}?cik=${encodeURIComponent(cleanCik)}`,
        { method: "POST" },
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "Could not queue research report.");
      }
      setTaskId(data.task_id);
      await loadHistory();
      await streamProgress(data.task_id);
    } catch (err) {
      setStatus("failed");
      setStage("Error");
      setTaskError(err.message || "Could not queue research report.");
    }
  };

  const handleDownloadPdf = async () => {
    if (!taskId) return;
    setTaskError("");
    try {
      const res = await apiFetch(`/reports/task/${encodeURIComponent(taskId)}/pdf`);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || "PDF download failed.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${(report?.ticker || ticker || "report").toUpperCase()}-research-report.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setTaskError(err.message);
    }
  };

  const handleOpenHistoryItem = async (item) => {
    clearStreams();
    setTaskId(item.task_id);
    setReport(null);
    setTaskError("");
    setStatus("processing");
    setStage("Loading report...");
    setProgress(50);
    try {
      const done = await fetchTaskReport(item.task_id);
      if (!done) {
        await streamProgress(item.task_id);
      }
    } catch (err) {
      setStatus("failed");
      setTaskError(err.message);
    }
  };

  if (!token) {
    return (
      <main className="min-h-screen bg-gray-950 text-gray-100 flex items-center justify-center p-4">
        <div className="w-full max-w-md bg-gray-900 border border-gray-800 rounded-xl p-6 shadow-xl">
          <h1 className="text-2xl font-bold mb-2">AI Equity Research Analyst</h1>
          <p className="text-sm text-gray-400 mb-6">
            Sign in to generate source-cited SEC 10-K research reports.
          </p>

          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label htmlFor="email" className="block text-sm font-medium text-gray-300 mb-1">
                Email
              </label>
              <input
                id="email"
                type="email"
                required
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 text-white px-3 py-2 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                placeholder="analyst@example.com"
              />
            </div>
            <div>
              <label htmlFor="password" className="block text-sm font-medium text-gray-300 mb-1">
                Password
              </label>
              <input
                id="password"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full bg-gray-800 border border-gray-700 text-white px-3 py-2 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
            </div>

            {authError && (
              <div
                role="alert"
                className="p-3 rounded-lg bg-rose-950/60 border border-rose-800 text-rose-200 text-sm flex items-center gap-2"
              >
                <AlertCircle size={16} />
                <span>{authError}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={authLoading}
              className="w-full bg-teal-600 hover:bg-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-400 px-4 py-2.5 rounded-lg font-medium flex items-center justify-center gap-2 disabled:opacity-50"
            >
              {authLoading && <Loader2 className="animate-spin" size={18} />}
              Sign In
            </button>
          </form>
        </div>
      </main>
    );
  }

  return (
    <div className="min-h-screen bg-gray-950 text-gray-100 p-4 sm:p-8">
      <div className="max-w-4xl mx-auto space-y-6">
        <header className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 border-b border-gray-800 pb-4">
          <div>
            <h1 className="text-2xl sm:text-3xl font-bold">AI Equity Research Analyst</h1>
            <p className="text-sm text-gray-400">
              Source-cited SEC 10-K debate with verified quotes and computed confidence.
            </p>
          </div>
          <div className="flex items-center gap-3">
            {user && (
              <span className="text-xs sm:text-sm text-gray-300 truncate max-w-[200px]">
                {user.email} ({user.role})
              </span>
            )}
            <button
              type="button"
              onClick={logout}
              className="bg-gray-800 hover:bg-gray-700 focus:outline-none focus:ring-2 focus:ring-gray-500 px-3 py-1.5 rounded-lg text-sm flex items-center gap-1.5"
            >
              <LogOut size={15} />
              Sign out
            </button>
          </div>
        </header>

        <section className="bg-gray-900 border border-gray-800 p-5 sm:p-6 rounded-xl shadow-lg">
          <h2 className="text-lg font-semibold mb-4">Generate 10-K Research Report</h2>
          <form onSubmit={handleGenerate} className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-end">
            <div className="flex-1">
              <label htmlFor="ticker" className="block text-sm text-gray-300 mb-1">
                Ticker
              </label>
              <input
                id="ticker"
                type="text"
                value={ticker}
                onChange={(e) => setTicker(e.target.value)}
                maxLength={7}
                className="w-full bg-gray-800 border border-gray-700 text-white px-3 py-2 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500 uppercase"
                placeholder="AAPL"
              />
            </div>
            <div className="flex-1">
              <label htmlFor="cik" className="block text-sm text-gray-300 mb-1">
                SEC CIK
              </label>
              <input
                id="cik"
                type="text"
                value={cik}
                onChange={(e) => setCik(e.target.value)}
                maxLength={10}
                inputMode="numeric"
                className="w-full bg-gray-800 border border-gray-700 text-white px-3 py-2 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500"
                placeholder="0000320193"
              />
            </div>
            <button
              type="submit"
              disabled={status === "processing"}
              className="bg-teal-600 hover:bg-teal-500 focus:outline-none focus:ring-2 focus:ring-teal-400 px-5 py-2 rounded-lg flex items-center justify-center gap-2 font-medium transition disabled:opacity-50"
            >
              {status === "processing" ? (
                <Loader2 className="animate-spin" size={18} />
              ) : (
                <PlayCircle size={18} />
              )}
              Generate Report
            </button>
          </form>

          {formError && (
            <div role="alert" className="mt-3 text-sm text-rose-300 flex items-center gap-1.5">
              <AlertCircle size={15} />
              <span>{formError}</span>
            </div>
          )}

          {status !== "idle" && (
            <div className="mt-6" aria-live="polite">
              <div className="flex justify-between text-sm mb-2">
                <span className="text-gray-300 truncate pr-2">Status: {stage}</span>
                <span className="font-medium tabular-nums">{progress}%</span>
              </div>
              <div
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={progress}
                className="w-full bg-gray-800 rounded-full h-2.5 overflow-hidden"
              >
                <div
                  className={`h-2.5 rounded-full transition-all duration-300 ${
                    status === "failed" ? "bg-rose-500" : "bg-teal-500"
                  }`}
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          {taskError && (
            <div
              role="alert"
              className="mt-4 p-3 rounded-lg bg-rose-950/60 border border-rose-800 text-rose-200 text-sm flex items-center gap-2"
            >
              <AlertCircle size={16} className="shrink-0" />
              <span>{taskError}</span>
            </div>
          )}
        </section>

        {report && (
          <section className="bg-gray-900 border border-gray-800 p-5 sm:p-6 rounded-xl space-y-5">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
              <div className="flex items-center gap-3 flex-wrap">
                <CheckCircle className="text-emerald-400" size={22} />
                <h2 className="text-xl font-bold">{report.ticker} Report</h2>
                <span
                  className={`text-xs font-semibold px-2.5 py-1 rounded border ${
                    REC_STYLES[report.recommendation] || REC_STYLES.HOLD
                  }`}
                >
                  {report.recommendation}
                </span>
                <span className="text-sm text-gray-300">
                  Confidence: <strong>{Number(report.confidence ?? 0).toFixed(2)}</strong>
                </span>
              </div>
              <button
                type="button"
                onClick={handleDownloadPdf}
                className="bg-gray-800 hover:bg-gray-700 focus:outline-none focus:ring-2 focus:ring-teal-500 px-3.5 py-2 rounded-lg text-sm flex items-center justify-center gap-2"
              >
                <Download size={16} />
                Download PDF
              </button>
            </div>

            {report.committee_feedback && (
              <p className="text-sm text-gray-300 bg-gray-800/60 border border-gray-800 rounded-lg p-3">
                {report.committee_feedback}
              </p>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {SECTIONS.map(([key, label]) => {
                const claims = report[key] || [];
                return (
                  <div key={key} className="bg-gray-950/60 border border-gray-800 rounded-lg p-4">
                    <h3 className="font-semibold mb-2 text-teal-300">{label}</h3>
                    {claims.length === 0 ? (
                      <p className="text-sm text-gray-500">No verified claims.</p>
                    ) : (
                      <ul className="space-y-3 text-sm">
                        {claims.map((c, idx) => (
                          <li key={`${c.chunk_id}-${idx}`} className="border-l-2 border-gray-700 pl-3">
                            <p className="text-gray-100">{c.claim}</p>
                            <p className="text-xs text-gray-400 italic mt-1">
                              &ldquo;{c.quote}&rdquo; — {c.source_document}, {c.section}
                            </p>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                );
              })}
            </div>

            <p className="text-xs text-gray-500 border-t border-gray-800 pt-3">
              Disclaimer: Quotes are verified to appear verbatim in the retrieved SEC 10-K text;
              logical entailment is not guaranteed. Not investment advice.
            </p>
          </section>
        )}

        <section className="bg-gray-900 border border-gray-800 p-5 sm:p-6 rounded-xl">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-semibold flex items-center gap-2">
              <FileText size={18} />
              Recent Reports
            </h2>
            <button
              type="button"
              onClick={loadHistory}
              disabled={historyLoading}
              className="text-xs bg-gray-800 hover:bg-gray-700 px-2.5 py-1 rounded flex items-center gap-1"
            >
              <RefreshCw size={13} className={historyLoading ? "animate-spin" : ""} />
              Refresh
            </button>
          </div>

          {historyError && <p className="text-sm text-rose-300 mb-2">{historyError}</p>}

          {historyLoading && history.length === 0 ? (
            <p className="text-sm text-gray-400">Loading reports...</p>
          ) : history.length === 0 ? (
            <p className="text-sm text-gray-500">
              No reports yet. Submit a ticker and CIK above to generate your first report.
            </p>
          ) : (
            <ul className="divide-y divide-gray-800">
              {history.map((item) => (
                <li
                  key={item.task_id}
                  className="py-2.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
                >
                  <div className="text-sm">
                    <span className="font-semibold">{item.ticker}</span>{" "}
                    <span className="text-gray-400">({item.cik})</span>
                    <span className="ml-2 text-xs px-2 py-0.5 rounded bg-gray-800 text-gray-300">
                      {item.report_status}
                    </span>
                    {item.recommendation && (
                      <span className="ml-2 text-xs text-teal-300">{item.recommendation}</span>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => handleOpenHistoryItem(item)}
                    className="text-xs bg-gray-800 hover:bg-gray-700 px-3 py-1 rounded self-start sm:self-auto"
                  >
                    Open
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}
