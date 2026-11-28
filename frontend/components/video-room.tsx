"use client";

import { useEffect, useRef, useState } from "react";

import { Button, Notice } from "./ui";

/**
 * A two-person 100ms call. The SDK loads only when someone joins.
 * The name sent to 100ms is a role ("Doctor" or "Client"), never a real name.
 * Recording is off in the 100ms template; nothing here can start one.
 */

type Peer = { id: string; isLocal: boolean; videoTrack?: string; name: string };
type Sdk = typeof import("@100mslive/hms-video-store");

export function VideoRoom({
  authToken,
  displayName,
  onLeft,
}: {
  authToken: string;
  displayName: string;
  onLeft: () => void;
}) {
  const [peers, setPeers] = useState<Peer[]>([]);
  const [connected, setConnected] = useState(false);
  const [audio, setAudio] = useState(true);
  const [videoOn, setVideoOn] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const actions = useRef<ReturnType<InstanceType<Sdk["HMSReactiveStore"]>["getActions"]> | null>(
    null,
  );

  useEffect(() => {
    let cancelled = false;
    const unsubscribes: (() => void)[] = [];
    (async () => {
      try {
        const sdk = await import("@100mslive/hms-video-store");
        const hms = new sdk.HMSReactiveStore();
        hms.triggerOnSubscribe();
        const store = hms.getStore();
        const act = hms.getActions();
        actions.current = act;
        unsubscribes.push(
          store.subscribe((value) => setConnected(Boolean(value)), sdk.selectIsConnectedToRoom),
          store.subscribe(
            (list) =>
              setPeers(
                list.map((p) => ({
                  id: p.id,
                  isLocal: p.isLocal,
                  videoTrack: p.videoTrack,
                  name: p.name,
                })),
              ),
            sdk.selectPeers,
          ),
          store.subscribe((on) => setAudio(on), sdk.selectIsLocalAudioEnabled),
          store.subscribe((on) => setVideoOn(on), sdk.selectIsLocalVideoEnabled),
        );
        if (cancelled) return;
        await act.join({ userName: displayName, authToken });
      } catch {
        if (!cancelled) {
          setError(
            "We couldn't connect the video. Check your camera and microphone permissions and your connection, then try again.",
          );
        }
      }
    })();
    return () => {
      cancelled = true;
      unsubscribes.forEach((u) => u());
      void actions.current?.leave();
    };
  }, [authToken, displayName]);

  async function leave() {
    await actions.current?.leave();
    onLeft();
  }

  if (error) return <Notice tone="error">{error}</Notice>;

  return (
    <div className="space-y-3">
      {!connected && <p className="text-navy-600">Connecting…</p>}
      <div className="grid gap-3 sm:grid-cols-2">
        {peers.map((p) => (
          <Tile key={p.id} peer={p} actions={actions} />
        ))}
      </div>
      {connected && peers.length < 2 && (
        <p className="text-sm text-navy-600">Waiting for the other person to join.</p>
      )}
      <div className="flex flex-wrap gap-3">
        <Button
          variant="secondary"
          aria-pressed={!audio}
          onClick={() => actions.current?.setLocalAudioEnabled(!audio)}
        >
          {audio ? "Mute microphone" : "Unmute microphone"}
        </Button>
        <Button
          variant="secondary"
          aria-pressed={!videoOn}
          onClick={() => actions.current?.setLocalVideoEnabled(!videoOn)}
        >
          {videoOn ? "Turn camera off" : "Turn camera on"}
        </Button>
        <Button variant="danger" onClick={leave}>
          Leave call
        </Button>
      </div>
    </div>
  );
}

function Tile({
  peer,
  actions,
}: {
  peer: Peer;
  // The ref itself, read only inside the effect (never during render). Peers only appear once
  // the SDK has loaded, so it is set by the time a tile mounts.
  actions: React.RefObject<{
    attachVideo: (t: string, el: HTMLVideoElement) => Promise<void>;
    detachVideo: (t: string, el: HTMLVideoElement) => Promise<void>;
  } | null>;
}) {
  const ref = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    const el = ref.current;
    const attach = actions.current;
    if (!el || !peer.videoTrack || !attach) return;
    void attach.attachVideo(peer.videoTrack, el);
    return () => {
      void attach.detachVideo(peer.videoTrack!, el);
    };
  }, [peer.videoTrack, actions]);
  return (
    <figure className="overflow-hidden rounded-2xl bg-navy-900">
      <video
        ref={ref}
        autoPlay
        playsInline
        muted={peer.isLocal}
        className="aspect-video w-full object-cover"
      />
      <figcaption className="px-3 py-1.5 text-sm text-white">
        {peer.isLocal ? "You" : peer.name}
      </figcaption>
    </figure>
  );
}
