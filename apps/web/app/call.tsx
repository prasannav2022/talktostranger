import { useEffect, useRef, useState } from "react";
import { Mic, MicOff, Volume2 } from "lucide-react";
import { message, request } from "./api";
import type { Room } from "livekit-client";

export function Voice({
  id,
  onConnected,
}: {
  id: string;
  onConnected: () => void;
}) {
  const active = useRef<Room | null>(null);
  const audio = useRef<HTMLAudioElement>(null);
  const [status, set] = useState("Joining voice…");
  const [seconds, time] = useState(0);
  const [muted, mute] = useState(false);
  const [attempt, retry] = useState(0);
  const [error, note] = useState("");
  const [devices, outputs] = useState<MediaDeviceInfo[]>([]);
  useEffect(() => {
    let stopped = false,
      confirmed = false;
    let timer: ReturnType<typeof setInterval> | undefined;
    let check: ReturnType<typeof setInterval> | undefined;
    let room: Room | undefined;
    async function join() {
      note("");
      const [lk, creds] = await Promise.all([
        import("livekit-client"),
        request<{ url: string; token: string }>(
          "/calls/" + id + "/token",
          "POST",
        ),
      ]);
      if (stopped) return;
      room = new lk.Room();
      const r = room;
      active.current = r;
      r.on(lk.RoomEvent.TrackSubscribed, (track) => {
        if (!stopped && track.kind === lk.Track.Kind.Audio && audio.current) {
          track.attach(audio.current);
          audio.current
            .play()
            .catch(() => set("Tap Enable sound to hear your partner."));
        }
      });
      r.on(lk.RoomEvent.Disconnected, () => {
        if (!stopped) note("Voice disconnected.");
      });
      await r.connect(creds.url, creds.token);
      if (stopped) return void r.disconnect();
      await r.localParticipant.setMicrophoneEnabled(true);
      if (stopped) return void r.disconnect();
      set("Waiting for your partner…");
      if (audio.current && "setSinkId" in audio.current)
        outputs(
          (await navigator.mediaDevices.enumerateDevices()).filter(
            (x) => x.kind === "audiooutput",
          ),
        );
      if (stopped) return;
      async function verify() {
        if (stopped || confirmed || r.remoteParticipants.size === 0) return;
        const data = await request<{ confirmed: boolean }>(
          "/calls/" + id + "/connected",
          "POST",
        );
        if (!stopped && data.confirmed && !confirmed) {
          confirmed = true;
          onConnected();
          set("Connected");
          const start = Date.now();
          timer = setInterval(
            () => time(Math.floor((Date.now() - start) / 1000)),
            1000,
          );
        }
      }
      check = setInterval(
        () => void verify().catch((e) => note(message(e))),
        1700,
      );
    }
    join().catch((e) => {
      if (!stopped) {
        note(message(e));
        void room?.disconnect();
      }
    });
    return () => {
      stopped = true;
      clearInterval(timer);
      clearInterval(check);
      active.current = null;
      void room?.disconnect();
    };
  }, [attempt, id, onConnected]);
  return (
    <div className="voice">
      <audio playsInline autoPlay ref={audio} />
      <p role="status">
        {status} · {Math.floor(seconds / 60)}:
        {String(seconds % 60).padStart(2, "0")}
      </p>
      <div className="actions">
        <button
          onClick={async () => {
            try {
              if (active.current) {
                await active.current.localParticipant.setMicrophoneEnabled(
                  muted,
                );
                mute(!muted);
              }
            } catch (e) {
              note(message(e));
            }
          }}
        >
          {muted ? <MicOff /> : <Mic />}
          {muted ? "Unmute" : "Mute"}
        </button>
        <button
          onClick={() =>
            void active.current
              ?.startAudio()
              .then(() => audio.current?.play())
              .catch((e) => note(message(e)))
          }
        >
          <Volume2 />
          Enable sound
        </button>
      </div>
      {devices.length > 0 && (
        <label>
          Audio output
          <select
            onChange={(e) =>
              void audio.current
                ?.setSinkId(e.target.value)
                .catch((e) => note(message(e)))
            }
          >
            {devices.map((d, i) => (
              <option key={d.deviceId} value={d.deviceId}>
                {d.label || "Speaker " + (i + 1)}
              </option>
            ))}
          </select>
        </label>
      )}
      {error && (
        <p role="alert">
          {error}{" "}
          <button
            onClick={() => {
              mute(false);
              retry(attempt + 1);
            }}
          >
            Retry voice
          </button>
        </p>
      )}
    </div>
  );
}
