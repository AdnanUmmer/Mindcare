"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { ChatPanel } from "@/components/chat-panel";
import { CrisisBanner } from "@/components/crisis";
import { RequireRole } from "@/components/guard";
import { NotesPanel } from "@/components/notes-panel";
import { ClientPrescriptions, DoctorPrescriptions } from "@/components/prescriptions";
import { Button, Card, Loading, Notice, PageTitle } from "@/components/ui";
import { VideoRoom } from "@/components/video-room";
import { api } from "@/lib/api";
import { formatDateTime, formatTime } from "@/lib/format";
import type { JoinResult, SessionSummary } from "@/lib/types";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

const CHECK_EVERY_MS = 30_000;
const GENTLE_NOTICE_MS = 5 * 60_000;

export function SessionRoom() {
  return <RequireRole roles={["client", "doctor"]}>{() => <Inner />}</RequireRole>;
}

/**
 * The one end-of-session notice (PRD §8), deliberately not a countdown (CLAUDE.md:
 * "no countdown anxiety"). Exported for tests.
 */
export function gentleNotice(endAt: string, now: number): string | null {
  const left = new Date(endAt).getTime() - now;
  if (left <= 0 || left > GENTLE_NOTICE_MS) return null;
  return "About 5 minutes left. There's no need to rush, there's time to wrap up together.";
}

function Inner() {
  const { id } = useParams<{ id: string }>();
  const fetcher = useCallback(() => api<SessionSummary>(`/sessions/${id}/`), [id]);
  const { data: summary, error, reload } = useLoad(fetcher, "We couldn't load this session.");
  const [joined, setJoined] = useState<JoinResult | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const join = useSubmit();

  useEffect(() => {
    // Quietly re-check so the page opens on time and shows the end notice. No ticking.
    const timer = setInterval(() => {
      setNow(Date.now());
      void reload();
    }, CHECK_EVERY_MS);
    return () => clearInterval(timer);
  }, [reload]);

  async function onJoin() {
    const res = await join.run(() => api<JoinResult>(`/sessions/${id}/join/`, { method: "POST" }));
    if (res) setJoined(res);
  }

  // A failed background re-check keeps the room (and any call) on screen.
  if (error && !summary) return <Notice tone="error">{error}</Notice>;
  if (!summary) return <Loading />;

  const isDoctor = summary.role === "doctor";
  const back = isDoctor ? "/doctor/sessions" : `/client/bookings/${summary.booking_id}`;
  const notice = summary.state === "open" ? gentleNotice(summary.end_at, now) : null;

  return (
    <div className="space-y-6">
      <Link href={back} className="text-sm font-semibold text-teal-800 underline">
        Back
      </Link>
      <PageTitle
        title={`${summary.session_type === "video" ? "Video" : "Chat"} session with ${summary.other_party}`}
        intro={`${formatDateTime(summary.start_at)} to ${formatTime(summary.end_at)} (India time)`}
      />
      <CrisisBanner />

      {summary.state === "upcoming" && (
        <Notice>
          Your session room opens at {formatTime(summary.opens_at)}, 10 minutes before the start.
          You can leave this page open.
        </Notice>
      )}
      {summary.state === "closed" && (
        <Notice>This session has ended. You can still read the chat below.</Notice>
      )}
      {notice && <Notice tone="warn">{notice}</Notice>}

      {summary.state === "open" && !joined && (
        <Card className="space-y-3">
          <p className="text-navy-800">
            {summary.session_type === "video"
              ? "When you join, your browser will ask to use your camera and microphone. The call isn't recorded."
              : "This is a chat session. Messages are private to you and your " +
                (isDoctor ? "client." : "doctor.")}
          </p>
          {join.error && <Notice tone="error">{join.error}</Notice>}
          <Button onClick={onJoin} busy={join.busy}>
            Join session
          </Button>
        </Card>
      )}

      {joined?.video && (
        <VideoRoom
          authToken={joined.video.auth_token}
          displayName={joined.video.display_name}
          onLeft={() => setJoined(null)}
        />
      )}

      {(joined || summary.state === "closed") && (
        <ChatPanel
          bookingId={summary.booking_id}
          role={summary.role}
          canSend={summary.state === "open"}
        />
      )}

      {isDoctor ? (
        <DoctorPrescriptions bookingId={summary.booking_id} />
      ) : (
        <ClientPrescriptions bookingId={summary.booking_id} />
      )}
      {isDoctor && <NotesPanel bookingId={summary.booking_id} />}
    </div>
  );
}
