import { useRef } from "react";
import { X } from "lucide-react";
export function SafetyGuide() {
  const dialog = useRef<HTMLDialogElement>(null);
  return (
    <>
      <button
        type="button"
        className="guide-link"
        onClick={() => dialog.current?.showModal()}
      >
        Privacy & community rules
      </button>
      <dialog
        ref={dialog}
        aria-labelledby="guide-title"
        className="panel guide"
      >
        <div className="row">
          <h2 id="guide-title">Before you talk</h2>
          <button
            type="button"
            aria-label="Close rules"
            onClick={() => dialog.current?.close()}
          >
            <X />
          </button>
        </div>
        <h3>Be respectful</h3>
        <p>
          VibeTalk is for adults 18 and over. Use your real birthday. Ages and
          countries are self-reported. No harassment, sexual content,
          impersonation, recording, or requests for money.
        </p>
        <h3>Stay in control</h3>
        <p>
          Use a nickname. Keep contact details, passwords and your address
          private. Both people must accept before voice starts. Leave whenever
          you like. Block or report someone during a match or after a connected
          call to prevent another pairing.
        </p>
        <h3>How your data is used</h3>
        <p>
          We store your profile, search preferences, match history and safety
          actions. Others may see your nickname, shared interests and shared
          language. Your country can be used to filter matches. A browser cookie
          keeps your guest identity and search count.
        </p>
        <p>
          LiveKit carries call audio. VibeTalk doesn’t record or analyze it.
          Change AI and feedback permissions in About you. Reports are separate
          from optional feedback and can be reviewed by the operator.
        </p>
        <button
          type="button"
          className="primary"
          onClick={() => dialog.current?.close()}
        >
          Got it
        </button>
      </dialog>
    </>
  );
}

export function VoiceArt() {
  return (
    <svg viewBox="0 0 420 208" className="voice-art" aria-hidden="true">
      <defs>
        <linearGradient id="flow">
          <stop stopColor="#827dff" />
          <stop offset=".52" stopColor="#b7a1ff" />
          <stop offset="1" stopColor="#68e4d4" />
        </linearGradient>
        <radialGradient id="glow">
          <stop stopColor="#8875ff" stopOpacity=".32" />
          <stop offset="1" stopColor="#8875ff" stopOpacity="0" />
        </radialGradient>
      </defs>
      <ellipse cx="210" cy="104" rx="200" ry="104" fill="url(#glow)" />
      <g fill="none" stroke="url(#flow)" strokeWidth="1.2">
        {Array.from({ length: 24 }, (_, i) => (
          <path
            key={i}
            opacity={0.2 + (0.5 * Math.abs(i - 12)) / 12}
            d={`M0 104 C88 ${104 + (i - 11.5) * 1.6},108 ${104 + (i - 11.5) * 16},210 104 S332 ${104 - (i - 11.5) * 1.6},420 104`}
          />
        ))}
      </g>
      <circle
        cx="210"
        cy="104"
        r="49"
        fill="none"
        stroke="#a69fff"
        opacity=".35"
      />
      <circle
        cx="210"
        cy="104"
        r="39"
        fill="#5146c8"
        stroke="#c3bfff"
        strokeWidth="1.5"
      />
      <g stroke="white" strokeLinecap="round" strokeWidth="4">
        {[5, 12, 19, 9, 15, 7, 3].map((h, i) => (
          <path key={i} d={`M${189 + i * 7} ${104 - h} v${2 * h}`} />
        ))}
      </g>
    </svg>
  );
}
