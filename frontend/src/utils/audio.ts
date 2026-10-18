// Tactical Audio Synthesizer utilizing Web Audio API

class SoundEffects {
  private ctx: AudioContext | null = null;
  private isMuted: boolean = false;
  private audioUnlocked: boolean = false;
  private pendingRadioTransmission: string | null = null;

  private getContext(): AudioContext | null {
    if (typeof window === "undefined") return null;
    if (!this.ctx) {
      const AudioCtx =
        window.AudioContext ||
        (window as unknown as { webkitAudioContext: typeof AudioContext })
          .webkitAudioContext;
      if (AudioCtx) {
        this.ctx = new AudioCtx();
      }
    }
    if (this.ctx && this.ctx.state === "suspended") {
      this.ctx.resume();
    }
    return this.ctx;
  }

  public setMuted(muted: boolean) {
    this.isMuted = muted;
  }

  public getMuted(): boolean {
    return this.isMuted;
  }

  /** Unlock browser audio during a user gesture and play any queued dispatch. */
  public unlockFromUserGesture() {
    this.audioUnlocked = true;
    this.getContext();
    const pending = this.pendingRadioTransmission;
    this.pendingRadioTransmission = null;
    if (pending) this.speakRadioTransmission(pending);
  }

  /**
   * P0 Critical Intrusion Strobe Siren
   */
  public playCriticalAlarm() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = "sawtooth";
      osc.frequency.setValueAtTime(880, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(440, ctx.currentTime + 0.25);
      osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.5);

      gain.gain.setValueAtTime(0.18, ctx.currentTime);
      gain.gain.linearRampToValueAtTime(0.01, ctx.currentTime + 0.55);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start();
      osc.stop(ctx.currentTime + 0.55);
    } catch {
      // Audio context might require initial user gesture
    }
  }

  /**
   * P1 High Alert Chime
   */
  public playHighAlertChime() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = "sine";
      osc.frequency.setValueAtTime(659.25, ctx.currentTime); // E5
      osc.frequency.setValueAtTime(880, ctx.currentTime + 0.12); // A5

      gain.gain.setValueAtTime(0.15, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.4);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start();
      osc.stop(ctx.currentTime + 0.4);
    } catch {
      // Audio context error ignore
    }
  }

  private playAlarmPattern(
    notes: Array<{ frequency: number; start: number; duration: number }>,
    waveform: OscillatorType,
    volume: number
  ) {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;
    try {
      for (const note of notes) {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        const startAt = ctx.currentTime + note.start;
        osc.type = waveform;
        osc.frequency.setValueAtTime(note.frequency, startAt);
        gain.gain.setValueAtTime(0.001, startAt);
        gain.gain.linearRampToValueAtTime(volume, startAt + 0.025);
        gain.gain.exponentialRampToValueAtTime(0.001, startAt + note.duration);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(startAt);
        osc.stop(startAt + note.duration + 0.02);
      }
    } catch {
      // Audio context may still require a user gesture.
    }
  }

  /** Distinct two-pulse mid tone for a person entering a restricted area. */
  public playPersonAlarm() {
    this.playAlarmPattern([
      { frequency: 620, start: 0, duration: 0.18 },
      { frequency: 740, start: 0.24, duration: 0.22 },
    ], "triangle", 0.16);
  }

  /** Lower double-honk tone for an unauthorized vehicle. */
  public playVehicleAlarm() {
    this.playAlarmPattern([
      { frequency: 330, start: 0, duration: 0.28 },
      { frequency: 440, start: 0.32, duration: 0.28 },
    ], "square", 0.13);
  }

  /** Short high-priority triple tone for a detected weapon. */
  public playWeaponAlarm() {
    this.playAlarmPattern([
      { frequency: 1046, start: 0, duration: 0.16 },
      { frequency: 784, start: 0.2, duration: 0.16 },
      { frequency: 1046, start: 0.4, duration: 0.24 },
    ], "sawtooth", 0.14);
  }

  public playCategoryAlarm(category?: string) {
    switch ((category || "").toUpperCase()) {
      case "PERSON":
        this.playPersonAlarm();
        break;
      case "VEHICLE":
        this.playVehicleAlarm();
        break;
      case "WEAPON":
        this.playWeaponAlarm();
        break;
      default:
        this.playCriticalAlarm();
    }
  }

  /**
   * Tactical Mechanical Click / Acknowledge sound
   */
  public playAck() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = "triangle";
      osc.frequency.setValueAtTime(1400, ctx.currentTime);
      osc.frequency.exponentialRampToValueAtTime(900, ctx.currentTime + 0.05);

      gain.gain.setValueAtTime(0.09, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.06);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start();
      osc.stop(ctx.currentTime + 0.06);
    } catch {
      // Ignore
    }
  }

  /**
   * Soft Sci-Fi Hover / Tick
   */
  public playHover() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = "sine";
      osc.frequency.setValueAtTime(2200, ctx.currentTime);

      gain.gain.setValueAtTime(0.02, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.03);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start();
      osc.stop(ctx.currentTime + 0.03);
    } catch {
      // Ignore
    }
  }

  /**
   * Target Acquisition Lock-On Chirp (Game-like 2-tone lock)
   */
  public playTargetLock() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = "square";
      osc.frequency.setValueAtTime(1760, now); // A6
      osc.frequency.setValueAtTime(2637, now + 0.07); // E7

      gain.gain.setValueAtTime(0.12, now);
      gain.gain.setValueAtTime(0.12, now + 0.07);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.16);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start();
      osc.stop(now + 0.16);
    } catch {
      // Ignore
    }
  }

  /**
   * Sonar Radar Ping (Subtle deep reverberating ping)
   */
  public playSonarPing() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = "sine";
      osc.frequency.setValueAtTime(1250, now);
      osc.frequency.exponentialRampToValueAtTime(1100, now + 0.4);

      gain.gain.setValueAtTime(0.08, now);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 0.6);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start();
      osc.stop(now + 0.6);
    } catch {
      // Ignore
    }
  }

  /**
   * Camera Shutter Snap
   */
  public playCameraShutter() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = "triangle";
      osc.frequency.setValueAtTime(300, now);
      osc.frequency.exponentialRampToValueAtTime(100, now + 0.08);

      gain.gain.setValueAtTime(0.15, now);
      gain.gain.exponentialRampToValueAtTime(0.01, now + 0.09);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start();
      osc.stop(now + 0.09);
    } catch {
      // Ignore
    }
  }

  /**
   * Drone Scramble / Jet Spool Chime
   */
  public playDroneScramble() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const now = ctx.currentTime;
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();

      osc.type = "sawtooth";
      osc.frequency.setValueAtTime(300, now);
      osc.frequency.exponentialRampToValueAtTime(1800, now + 0.5);

      gain.gain.setValueAtTime(0.1, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.55);

      osc.connect(gain);
      gain.connect(ctx.destination);

      osc.start();
      osc.stop(now + 0.55);
    } catch {
      // Ignore
    }
  }

  /**
   * Authentic Motorola/Mil-Std Tactical PTT Walkie-Talkie Mic Key Chirp
   */
  public playRadioChirp() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const now = ctx.currentTime;
      const osc1 = ctx.createOscillator();
      const osc2 = ctx.createOscillator();
      const gain = ctx.createGain();

      // Dual tone squelch chirp
      osc1.type = "sine";
      osc1.frequency.setValueAtTime(1440, now);
      osc1.frequency.setValueAtTime(1860, now + 0.04);

      osc2.type = "triangle";
      osc2.frequency.setValueAtTime(920, now);
      osc2.frequency.setValueAtTime(1240, now + 0.04);

      gain.gain.setValueAtTime(0.14, now);
      gain.gain.linearRampToValueAtTime(0.01, now + 0.09);

      osc1.connect(gain);
      osc2.connect(gain);
      gain.connect(ctx.destination);

      osc1.start(now);
      osc2.start(now);
      osc1.stop(now + 0.09);
      osc2.stop(now + 0.09);
    } catch {
      // Ignore
    }
  }

  /**
   * Tactical Radio Transmission End Squelch Burst
   */
  public playRadioStaticBurst() {
    if (this.isMuted) return;
    const ctx = this.getContext();
    if (!ctx) return;

    try {
      const bufferSize = ctx.sampleRate * 0.06;
      const buffer = ctx.createBuffer(1, bufferSize, ctx.sampleRate);
      const output = buffer.getChannelData(0);
      for (let i = 0; i < bufferSize; i++) {
        output[i] = Math.random() * 2 - 1;
      }

      const whiteNoise = ctx.createBufferSource();
      whiteNoise.buffer = buffer;

      const filter = ctx.createBiquadFilter();
      filter.type = "bandpass";
      filter.frequency.value = 2200;

      const gain = ctx.createGain();
      gain.gain.setValueAtTime(0.08, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.06);

      whiteNoise.connect(filter);
      filter.connect(gain);
      gain.connect(ctx.destination);

      whiteNoise.start();
    } catch {
      // Ignore
    }
  }

  /**
   * Autonomous AI Tactical Speech Synthesizer (TTS) with Radio PTT Chirps
   */
  public speakRadioTransmission(
    fullText: string,
    onStart?: () => void,
    onEnd?: () => void
  ) {
    if (this.isMuted || typeof window === "undefined" || !("speechSynthesis" in window)) {
      onEnd?.();
      return;
    }

    // Browsers block speech until the operator interacts with the page. Keep the
    // latest callout so the first gesture can release it instead of dropping it.
    if (!this.audioUnlocked) {
      this.pendingRadioTransmission = fullText;
      return;
    }

    try {
      window.speechSynthesis.cancel();

      // Play mic key chirp
      this.playRadioChirp();

      // Clean transmission text for natural speech: extract spoken core
      let cleanText = fullText.replace(/\[TACTICAL WIRELESS DISPATCH.*?\]/gi, "");
      cleanText = cleanText.replace(/ALL STATIONS BREAK-BREAK\./gi, "All stations, break, break.");
      cleanText = cleanText.replace(/TIME HACK.*?\./gi, "Time hack recorded.");
      cleanText = cleanText.replace(/VHF CH-(\d+)/gi, "VHF Channel $1");
      cleanText = cleanText.replace(/UHF CH-(\d+)/gi, "UHF Channel $1");

      const utterance = new SpeechSynthesisUtterance(cleanText);
      utterance.rate = 1.05;
      utterance.pitch = 0.96;
      utterance.volume = 0.95;

      // Select natural English voice if available
      const voices = window.speechSynthesis.getVoices();
      const tacticalVoice = voices.find(
        (v) =>
          v.lang.startsWith("en") &&
          (v.name.includes("Natural") ||
            v.name.includes("David") ||
            v.name.includes("Google") ||
            v.name.includes("Guy") ||
            v.name.includes("US"))
      );
      if (tacticalVoice) {
        utterance.voice = tacticalVoice;
      }

      utterance.onstart = () => {
        onStart?.();
      };

      utterance.onend = () => {
        this.playRadioStaticBurst();
        onEnd?.();
      };

      utterance.onerror = () => {
        onEnd?.();
      };

      // Speak synchronously so browser user-activation policy can allow audio.
      window.speechSynthesis.speak(utterance);
    } catch {
      onEnd?.();
    }
  }
}

export const soundManager = new SoundEffects();
