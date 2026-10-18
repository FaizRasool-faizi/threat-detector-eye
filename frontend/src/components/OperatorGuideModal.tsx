import React from "react";
import {
  X,
  ShieldAlert,
  ShieldCheck,
  Video,
  Eye,
  Sliders,
  BellRing,
  HelpCircle,
  Smartphone,
  Layers,
  Activity,
  CheckCircle2,
} from "lucide-react";

interface OperatorGuideModalProps {
  isOpen: boolean;
  onClose: () => void;
  onOpenSourceConfig: () => void;
  onTriggerDemoBreach: () => void;
}

export const OperatorGuideModal: React.FC<OperatorGuideModalProps> = ({
  isOpen,
  onClose,
  onOpenSourceConfig,
  onTriggerDemoBreach,
}) => {
  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-in fade-in duration-200">
      <div className="relative w-full max-w-4xl max-h-[92vh] overflow-y-auto bg-ink-900 border border-cyan-500/30 rounded-2xl shadow-[0_0_50px_rgba(6,182,212,0.15)] text-slate-100 flex flex-col">
        {/* Modal Header */}
        <div className="sticky top-0 z-10 flex items-center justify-between p-5 bg-ink-900/95 border-b border-ink-700/80 backdrop-blur">
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-cyan-500/10 border border-cyan-500/30 text-cyan-400 shadow-[0_0_15px_rgba(6,182,212,0.2)]">
              <HelpCircle className="w-6 h-6" />
            </div>
            <div>
              <h2 className="text-lg font-black tracking-wide font-mono text-slate-100 flex items-center gap-2">
                PERIMETER AWARENESS <span className="text-cyan-400 font-sans text-xs px-2 py-0.5 rounded bg-cyan-950/60 border border-cyan-500/30">OPERATOR MANUAL</span>
              </h2>
              <p className="text-xs text-slate-400">
                System Guide: What is this dashboard, what do the colors mean, and how to use it?
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-2 text-slate-400 hover:text-white rounded-lg bg-ink-800 hover:bg-ink-700 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Modal Body */}
        <div className="p-6 space-y-6 text-sm">
          {/* Section 1: Core Purpose */}
          <div className="p-4 rounded-xl bg-gradient-to-r from-cyan-950/40 via-ink-800/60 to-ink-800/40 border border-cyan-500/20">
            <h3 className="text-base font-bold text-cyan-300 flex items-center gap-2 mb-2">
              <ShieldAlert className="w-5 h-5 text-cyan-400" />
              1. Yeh Dashboard Kya Hai? (What is Perimeter Awareness?)
            </h3>
            <p className="text-slate-300 leading-relaxed">
              Yeh aik <strong className="text-cyan-300">Automated AI Security SOC (Security Operations Center)</strong> hai jo facility ke boundaries, deewaron aur gates ki 24/7 hifazat karta hai.
              CCTV aur Mobile IP Cameras ke live feed par Computer Vision AI har insan aur gaari ko track karta hai. Agar koi forbidden area mein daakhil ho ya boundary wall cross kare, toh system foran <strong className="text-red-400">Siren Alarm</strong> bajata hai aur us camera ko auto-zoom kar deta hai.
            </p>
          </div>

          {/* Section 2: Color Code & Visual Legend */}
          <div>
            <h3 className="text-base font-bold text-slate-100 flex items-center gap-2 mb-3">
              <Eye className="w-5 h-5 text-amber-400" />
              2. Screen Par Mojood Rang aur Boxes Ka Kya Matlab Hai? (Visual Legend)
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {/* Red Zone */}
              <div className="p-4 rounded-xl bg-red-950/20 border border-red-500/40 space-y-1.5">
                <div className="flex items-center gap-2 text-red-400 font-bold font-mono text-sm">
                  <span className="w-3.5 h-3.5 rounded bg-red-500 inline-block shadow-[0_0_8px_#ef4444]"></span>
                  ZONE A: RESTRICTED BOUNDARY (Surkh Daira)
                </div>
                <p className="text-xs text-slate-300">
                  <strong className="text-red-300">Mamnooa Ilaqa:</strong> Yeh boundary wall ya sensitive equipment ka area hai. Yahan kisi shakhs ka daakhil hona <strong className="text-red-400 font-semibold">strictly forbidden</strong> hai. Is mein qadam rakhtay hi P0 Critical Alarm bajta hai.
                </p>
              </div>

              {/* Green Zone */}
              <div className="p-4 rounded-xl bg-emerald-950/20 border border-emerald-500/40 space-y-1.5">
                <div className="flex items-center gap-2 text-emerald-400 font-bold font-mono text-sm">
                  <span className="w-3.5 h-3.5 rounded bg-emerald-500 inline-block shadow-[0_0_8px_#10b981]"></span>
                  ZONE B: TRANSIT CORRIDOR (Sabz Rasta)
                </div>
                <p className="text-xs text-slate-300">
                  <strong className="text-emerald-300">Ijazat Shuda Rasta:</strong> Yeh authorized walkway ya corridor hai jahan staff aur aam afrad normal chal phir saktay hain. Yahan alarm trigger nahi hota.
                </p>
              </div>

              {/* Yellow Tripwire */}
              <div className="p-4 rounded-xl bg-amber-950/20 border border-amber-500/40 space-y-1.5">
                <div className="flex items-center gap-2 text-amber-400 font-bold font-mono text-sm">
                  <span className="w-6 border-b-2 border-dashed border-amber-400 inline-block"></span>
                  TRIPWIRE #1: VIRTUAL LASER FENCE (Zard Line)
                </div>
                <p className="text-xs text-slate-300">
                  <strong className="text-amber-300">Laser Boundary Line:</strong> Yeh fence line ke barabar ek invisible digital tripwire hai. Agar koi insan is line ko bahir se andar ki taraf cross karega toh foran Security Breach alert aata hai.
                </p>
              </div>

              {/* Blue Track Box */}
              <div className="p-4 rounded-xl bg-cyan-950/20 border border-cyan-500/40 space-y-1.5">
                <div className="flex items-center gap-2 text-cyan-400 font-bold font-mono text-sm">
                  <span className="w-3.5 h-3.5 border-2 border-cyan-400 rounded inline-block"></span>
                  PERSON #12 TRACKING BOX (Neela Dabba)
                </div>
                <p className="text-xs text-slate-300">
                  <strong className="text-cyan-300">AI Target Tracker:</strong> Real-time computer vision detection box jo insan ki position aur uski movement direction (speed & vector line) ko track karta hai.
                </p>
              </div>
            </div>
          </div>

          {/* Section 3: How to Use Controls */}
          <div>
            <h3 className="text-base font-bold text-slate-100 flex items-center gap-2 mb-3">
              <Sliders className="w-5 h-5 text-indigo-400" />
              3. Dashboard Ko Use Karne Ka Asan Tareeqa (How to Control)
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {/* Action 1 */}
              <div className="p-3.5 rounded-xl bg-ink-800/80 border border-ink-700 space-y-2">
                <div className="flex items-center gap-2 text-red-400 font-bold text-xs uppercase tracking-wider">
                  <BellRing className="w-4 h-4" />
                  1. Test Alarm / Breach
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Header mein <strong className="text-red-400">"SIMULATE P0 BREACH"</strong> dabayein. Dashboard foran alarm bajayega aur jis camera mein ghuspetiya hoga usay spotlight par lay aayega.
                </p>
                <button
                  onClick={() => {
                    onClose();
                    onTriggerDemoBreach();
                  }}
                  className="w-full py-1.5 px-2.5 rounded bg-red-600/30 hover:bg-red-600/50 border border-red-500/40 text-red-300 text-xs font-bold transition flex items-center justify-center gap-1.5"
                >
                  <BellRing className="w-3.5 h-3.5" />
                  Try Simulate Breach Now
                </button>
              </div>

              {/* Action 2 */}
              <div className="p-3.5 rounded-xl bg-ink-800/80 border border-ink-700 space-y-2">
                <div className="flex items-center gap-2 text-cyan-400 font-bold text-xs uppercase tracking-wider">
                  <Smartphone className="w-4 h-4" />
                  2. Connect Mobile Phone
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Top right par <strong className="text-cyan-400">"SOURCES & AREAS"</strong> dabayein. Apna Android/iPhone IP Camera (RTSP ya HTTP) kisi bhi camera slot mein connect karein.
                </p>
                <button
                  onClick={() => {
                    onClose();
                    onOpenSourceConfig();
                  }}
                  className="w-full py-1.5 px-2.5 rounded bg-cyan-600/30 hover:bg-cyan-600/50 border border-cyan-500/40 text-cyan-300 text-xs font-bold transition flex items-center justify-center gap-1.5"
                >
                  <Smartphone className="w-3.5 h-3.5" />
                  Open Camera Setup
                </button>
              </div>

              {/* Action 3 */}
              <div className="p-3.5 rounded-xl bg-ink-800/80 border border-ink-700 space-y-2">
                <div className="flex items-center gap-2 text-violet-400 font-bold text-xs uppercase tracking-wider">
                  <Layers className="w-4 h-4" />
                  3. Layout & Overlays
                </div>
                <p className="text-xs text-slate-300 leading-relaxed">
                  Top bar se <strong>Single Focus (1-Up)</strong>, <strong>Quad Wall (2x2)</strong>, ya <strong>3x3 Grid</strong> chunein. Screen ke neechay se boxes ya lines ko on/off karein.
                </p>
                <div className="text-[11px] text-slate-400 bg-ink-900/60 p-2 rounded border border-ink-700/60 flex items-center gap-1.5">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                  Click any camera card to zoom in!
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Modal Footer */}
        <div className="sticky bottom-0 flex items-center justify-between p-4 bg-ink-900/95 border-t border-ink-700/80 backdrop-blur">
          <span className="text-xs text-slate-400 font-mono">
            TACTICAL SOC COMMAND • PERIMETER AWARENESS v2.0
          </span>
          <button
            onClick={onClose}
            className="px-5 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-ink-950 font-bold text-xs tracking-wider transition shadow-[0_0_15px_rgba(6,182,212,0.3)]"
          >
            GOT IT, CLOSE GUIDE
          </button>
        </div>
      </div>
    </div>
  );
};
