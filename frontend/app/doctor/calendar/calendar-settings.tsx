"use client";

import { useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";

import { RequireRole } from "@/components/guard";
import { Button, Card, Loading, Notice, PageTitle } from "@/components/ui";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useLoad } from "@/lib/use-load";
import { useSubmit } from "@/lib/use-submit";

interface CalendarStatus {
  configured: boolean;
  connected: boolean;
  needs_reconnect: boolean;
  connected_at: string | null;
}

export function CalendarSettings() {
  return <RequireRole roles={["doctor"]}>{() => <Inner />}</RequireRole>;
}

function Inner() {
  const params = useSearchParams();
  const fetcher = useCallback(() => api<CalendarStatus>("/doctor/calendar/"), []);
  const {
    data: status,
    error: loadError,
    setData: setStatus,
  } = useLoad(fetcher, "We couldn't load your calendar settings.");
  const [confirming, setConfirming] = useState(false);
  const connect = useSubmit();
  const disconnect = useSubmit();
  const result = params.get("connected");

  async function onConnect() {
    const res = await connect.run(() =>
      api<{ auth_url: string }>("/doctor/calendar/connect/", { method: "POST" }),
    );
    if (res) window.location.assign(res.auth_url);
  }

  async function onDisconnect() {
    const res = await disconnect.run(() =>
      api<CalendarStatus>("/doctor/calendar/disconnect/", { method: "POST" }),
    );
    if (res) {
      setStatus(res);
      setConfirming(false);
    }
  }

  if (loadError) return <Notice tone="error">{loadError}</Notice>;
  if (!status) return <Loading />;

  return (
    <div className="space-y-6">
      <PageTitle
        title="Google Calendar"
        intro="Add your MindCare sessions to your own Google Calendar so you never double-book."
      />
      {result === "1" && <Notice tone="success">Your calendar is connected.</Notice>}
      {result === "0" && (
        <Notice tone="warn">Your calendar wasn&apos;t connected. You can try again.</Notice>
      )}

      <Card className="space-y-4">
        <h2 className="text-lg font-semibold text-navy-900">What goes in your calendar</h2>
        <ul className="list-disc space-y-1 pl-5 text-navy-800">
          <li>
            An event called <strong>Session</strong> at the booked time.
          </li>
          <li>No client name, contact details or anything else about the client.</li>
          <li>No guests, so Google never emails anyone.</li>
          <li>Cancelled sessions are removed automatically.</li>
        </ul>
        <p className="text-sm text-navy-600">
          MindCare can only add and remove events. It can&apos;t read the rest of your calendar.
        </p>
      </Card>

      <Card className="space-y-4">
        {status.needs_reconnect && (
          <Notice tone="warn">
            Google stopped letting MindCare add your sessions, probably because access was removed
            in your Google account. Connect again to keep your calendar up to date.
          </Notice>
        )}
        {status.connected && !status.needs_reconnect ? (
          <>
            <p className="text-navy-800">
              Connected
              {status.connected_at ? ` since ${formatDate(status.connected_at)}` : ""}.
            </p>
            {disconnect.error && <Notice tone="error">{disconnect.error}</Notice>}
            {confirming ? (
              <div className="space-y-3">
                <p className="text-navy-800">
                  Your upcoming sessions will be removed from Google Calendar, and MindCare&apos;s
                  access will be revoked.
                </p>
                <div className="flex gap-3">
                  <Button variant="danger" onClick={onDisconnect} busy={disconnect.busy}>
                    Disconnect
                  </Button>
                  <Button variant="quiet" onClick={() => setConfirming(false)}>
                    Keep it connected
                  </Button>
                </div>
              </div>
            ) : (
              <Button variant="secondary" onClick={() => setConfirming(true)}>
                Disconnect Google Calendar
              </Button>
            )}
          </>
        ) : status.configured ? (
          <>
            {connect.error && <Notice tone="error">{connect.error}</Notice>}
            <Button onClick={onConnect} busy={connect.busy}>
              {status.needs_reconnect ? "Connect again" : "Connect Google Calendar"}
            </Button>
          </>
        ) : (
          <p className="text-navy-600">Calendar sync isn&apos;t available yet.</p>
        )}
      </Card>
    </div>
  );
}
