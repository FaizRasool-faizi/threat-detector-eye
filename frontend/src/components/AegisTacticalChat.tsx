import React, { useState } from "react";
import {
  MessageSquare,
  ExternalLink,
  Paperclip,
  Send,
  Radio,
  CheckCircle2,
} from "lucide-react";
import { soundManager } from "../utils/audio";
import { triggerManualDispatch } from "../services/api";

interface AegisTacticalChatProps {
  onOpenRadioDrawer: () => void;
  onDispatchCreated?: () => void;
}

export const AegisTacticalChat: React.FC<AegisTacticalChatProps> = ({
  onOpenRadioDrawer,
  onDispatchCreated,
}) => {
  const [message, setMessage] = useState("");
  const [isSending, setIsSending] = useState(false);
  const [lastSentTime, setLastSentTime] = useState<string | null>(null);

  const handleSend = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!message.trim() || isSending) return;

    soundManager.playAck();
    setIsSending(true);

    try {
      await triggerManualDispatch({
        camera_id: "cam-01",
        threat_class: "TACTICAL_COMMS",
        severity: "P2",
        message: message.trim(),
      });
      setMessage("");
      setLastSentTime(new Date().toLocaleTimeString());
      onDispatchCreated?.();
    } catch {
      // ignore
    } finally {
      setIsSending(false);
    }
  };

  return (
    <div className="flex flex-col h-full bg-[#0D1525] border border-[#162238] rounded-2xl overflow-hidden shadow-[0_4px_24px_rgba(0,0,0,0.5)]">
      {/* Header */}
      <div className="px-4 py-3 border-b border-[#162238] flex items-center justify-between bg-[#0B101B]/60">
        <div className="flex items-center gap-2">
          <MessageSquare className="w-4 h-4 text-teal-400" />
          <h2 className="text-sm font-semibold text-slate-100">
            Tactical Communications
          </h2>
        </div>

        <button
          onClick={() => {
            soundManager.playAck();
            onOpenRadioDrawer();
          }}
          className="text-xs text-teal-400 hover:text-teal-300 flex items-center gap-1 font-medium transition"
        >
          <span>Open</span>
          <ExternalLink className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Chat Body & Input Form */}
      <form onSubmit={handleSend} className="p-3 flex-1 flex flex-col justify-between gap-3">
        <div className="relative flex-1">
          <textarea
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                void handleSend();
              }
            }}
            placeholder="Send a message to the team..."
            className="w-full h-full min-h-[90px] p-3 rounded-xl bg-[#070B13] border border-[#162238] text-xs text-slate-200 placeholder-slate-500 focus:border-teal-500/60 focus:shadow-[0_0_12px_rgba(13,148,136,0.2)] outline-none resize-none transition"
          />

          {lastSentTime && (
            <span className="absolute bottom-2 left-3 text-[10px] text-emerald-400 flex items-center gap-1">
              <CheckCircle2 className="w-3 h-3" />
              <span>Transmitted at {lastSentTime}</span>
            </span>
          )}
        </div>

        {/* Bottom Actions */}
        <div className="flex items-center justify-between">
          <button
            type="button"
            disabled
            className="p-2 rounded-xl text-slate-500 opacity-50 cursor-not-allowed"
            title="Attachments are not available"
            aria-label="Attachments are not available"
          >
            <Paperclip className="w-4 h-4" />
          </button>

          <button
            type="submit"
            disabled={!message.trim() || isSending}
            className="flex items-center gap-2 px-4 py-2 rounded-xl bg-[#0D9488] hover:bg-[#14B8A6] text-white font-semibold text-xs transition shadow-[0_0_15px_rgba(13,148,136,0.3)] disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Send className="w-3.5 h-3.5" />
            <span>{isSending ? "Transmitting..." : "Send"}</span>
          </button>
        </div>
      </form>
    </div>
  );
};
