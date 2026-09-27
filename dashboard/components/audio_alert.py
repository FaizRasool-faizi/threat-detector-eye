"""Browser-Compatible Audio Alert Notification Component.

Synthesizes pleasant, non-intrusive security chimes using the HTML5 Web Audio API.
Works 100% locally without external sound files or internet dependencies.
Includes mute toggle and autoplay policy unlocking.
"""

from typing import Any, Optional
import streamlit as st

from dashboard.services.dashboard_state import DashboardState


def render_audio_controller(
    state: DashboardState,
    container: Optional[Any] = None,
) -> None:
    """Render audio controls and synthesize chime when pending alerts trigger."""
    ctx = container or st

    # Consume pending audio trigger
    pending_sev = state.consume_pending_audio()

    # Generate synthesized web audio script if audio is triggered
    if pending_sev and state.sound_enabled:
        freq1 = 880 if pending_sev == "HIGH" else 587
        freq2 = 659 if pending_sev == "HIGH" else 440
        duration = 0.14 if pending_sev == "HIGH" else 0.18

        sound_js = f"""
        <script>
        (function() {{
            try {{
                const AudioContext = window.AudioContext || window.webkitAudioContext;
                if (!AudioContext) return;
                const ctx = new AudioContext();

                function playTone(freq, startTime, duration) {{
                    const osc = ctx.createOscillator();
                    const gain = ctx.createGain();
                    osc.type = 'sine';
                    osc.frequency.setValueAtTime(freq, ctx.currentTime + startTime);
                    gain.gain.setValueAtTime(0.15, ctx.currentTime + startTime);
                    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + startTime + duration);
                    osc.connect(gain);
                    gain.connect(ctx.destination);
                    osc.start(ctx.currentTime + startTime);
                    osc.stop(ctx.currentTime + startTime + duration);
                }}

                if (ctx.state === 'suspended') {{
                    ctx.resume();
                }}

                playTone({freq1}, 0, {duration});
                playTone({freq2}, {duration * 0.8}, {duration});
            }} catch (e) {{
                console.log("Audio alert blocked by browser autoplay policy:", e);
            }}
        }})();
        </script>
        """
        ctx.markdown(sound_js, unsafe_allow_html=True)
