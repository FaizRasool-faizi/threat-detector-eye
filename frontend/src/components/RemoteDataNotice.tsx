import React from "react";
import type { RemoteDataState } from "../utils/remoteData";

interface RemoteDataNoticeProps {
  state: RemoteDataState<unknown>;
  emptyMessage: string;
  onRetry?: () => void;
  className?: string;
}

export const RemoteDataNotice: React.FC<RemoteDataNoticeProps> = ({
  state,
  emptyMessage,
  onRetry,
  className = "",
}) => {
  if (state.status === "success") return null;

  const tone = state.status === "error"
    ? "border-rose-500/40 bg-rose-950/40 text-rose-200"
    : state.status === "stale"
    ? "border-amber-500/40 bg-amber-950/40 text-amber-200"
    : "border-slate-700 bg-ink-900/70 text-slate-300";

  const message = state.status === "loading"
    ? "Loading data…"
    : state.status === "empty"
    ? emptyMessage
    : state.status === "error"
    ? `Data unavailable: ${state.error}`
    : `Refresh failed. Showing the last successful data from ${new Date(state.updatedAt).toLocaleTimeString()}. ${state.error}`;

  return (
    <div
      role={state.status === "error" ? "alert" : "status"}
      className={`rounded-md border px-3 py-2 text-[10px] font-mono ${tone} ${className}`}
    >
      <span>{message}</span>
      {onRetry && state.status !== "loading" && (
        <button onClick={onRetry} className="ml-2 underline underline-offset-2">
          Retry
        </button>
      )}
    </div>
  );
};
