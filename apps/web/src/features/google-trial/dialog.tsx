"use client";

import * as Dialog from "@radix-ui/react-dialog";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { ProductIcon } from "@/components/product-icons";
import {
  formatCalendarAppointment as formatAppointment,
  localDate,
} from "@/lib/calendar-display";
import { trialApi as api } from "./client";
import {
  approvalUrl,
  parseAvailability,
  parseCalendars,
  parseSession,
  record,
  type TrialAvailability,
  type TrialCalendar,
  type TrialSession,
} from "./contracts";
import styles from "@/features/ghl-trial/trial.module.css";

export function GoogleTrialDialog({
  autoOpen = false,
  approval,
}: {
  autoOpen?: boolean;
  approval?: string;
}) {
  const [open, setOpen] = useState(false);
  const [session, setSession] = useState<TrialSession | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [continuation, setContinuation] = useState("");
  const [calendars, setCalendars] = useState<TrialCalendar[]>([]);
  const [calendarId, setCalendarId] = useState("");
  const [day, setDay] = useState("");
  const [availability, setAvailability] = useState<TrialAvailability | null>(
    null,
  );
  const [selection, setSelection] = useState("");
  const [consent, setConsent] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const running = useRef(false);
  const initialOpened = useRef(false);
  const popup = useRef<Window | null>(null);
  const requestId = useRef<string | null>(null);

  const clearSelection = useCallback(() => {
    setAvailability(null);
    setSelection("");
    setConsent(false);
  }, []);

  const applySession = useCallback(
    async (value: unknown) => {
      const current = parseSession(value);
      setSession(current);
      setSubmitted(current.booking !== null);
      clearSelection();
      if (current.state !== "AUTHORIZING") {
        setContinuation("");
        setNotice("");
      }
      if (current.state === "CONNECTED" && !current.booking) {
        const result = parseCalendars(await api("calendars"));
        setCalendars(result);
        setCalendarId((previous) =>
          result.some((item) => item.id === previous) ? previous : "",
        );
      } else {
        setCalendars([]);
        setCalendarId("");
      }
    },
    [clearSelection],
  );

  const run = useCallback(async (task: () => Promise<void>) => {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setError("");
    try {
      await task();
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "The demo could not be loaded. Check status.",
      );
    } finally {
      running.current = false;
      setBusy(false);
    }
  }, []);

  const openDemo = useCallback(() => {
    setOpen(true);
    void run(async () => {
      await applySession(await api("session", {}));
      if (approval === "failed")
        setError(
          "Google approval could not be completed. Check status or start approval again.",
        );
      if (approval === "denied")
        setNotice("Google access was declined. Nothing was booked.");
    });
  }, [applySession, approval, run]);

  useEffect(() => {
    if (autoOpen && !initialOpened.current) {
      initialOpened.current = true;
      openDemo();
    }
  }, [autoOpen, openDemo]);

  useEffect(() => {
    const receive = (event: MessageEvent<unknown>) => {
      if (
        event.origin !== window.location.origin ||
        event.source !== popup.current ||
        !record(event.data) ||
        event.data.type !== "google-trial-approval"
      )
        return;
      const outcome = event.data.outcome;
      void run(async () => {
        await applySession(await api("status"));
        if (outcome === "failed")
          setError(
            "Google approval could not be completed. Check status or start approval again.",
          );
        if (outcome === "denied")
          setNotice("Google access was declined. Nothing was booked.");
      });
    };
    window.addEventListener("message", receive);
    return () => window.removeEventListener("message", receive);
  }, [applySession, run]);

  useEffect(() => {
    if (open && session?.booking?.state === "CONFIRMED")
      void api("completed", {}).catch(() => undefined);
  }, [open, session?.booking?.reference, session?.booking?.state]);

  function authorize() {
    if (running.current) return;
    popup.current?.close();
    popup.current = window.open(
      "about:blank",
      "_blank",
      "popup,width=560,height=760",
    );
    void run(async () => {
      try {
        const url = approvalUrl(await api("authorize", {}));
        setContinuation(url);
        setNotice(
          "Choose your Google account and approve calendar access. Return here after approval.",
        );
        if (popup.current && !popup.current.closed)
          popup.current.location.replace(url);
      } catch (failure) {
        popup.current?.close();
        throw failure;
      }
    });
  }

  async function findTimes(event: FormEvent) {
    event.preventDefault();
    clearSelection();
    await run(async () =>
      setAvailability(
        parseAvailability(
          await api("availability", { calendar_id: calendarId, day }),
        ),
      ),
    );
  }

  async function book(event: FormEvent) {
    event.preventDefault();
    if (!consent || !selection || submitted || running.current) return;
    requestId.current ??= crypto.randomUUID();
    setSubmitted(true);
    await run(async () => {
      try {
        await applySession(
          await api("booking", {
            request_id: requestId.current,
            selection,
            confirmed: true,
          }),
        );
      } catch (failure) {
        try {
          await applySession(await api("status"));
        } catch {
          setNotice(
            "Your request may have been sent. Check status before attempting anything else.",
          );
        }
        throw failure;
      }
    });
  }

  const receipt = session?.booking;
  const booked = receipt?.state === "CONFIRMED";
  const calendar = calendars.find((item) => item.id === calendarId);
  const slot = availability?.slots.find((item) => item.selection === selection);
  const title = booked
    ? "Your test appointment is booked!"
    : session?.state === "CONNECTED"
      ? "Book your test appointment"
      : "Connect your Google Calendar";

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(value) => (value ? openDemo() : setOpen(false))}
    >
      <Dialog.Trigger className={styles.trigger}>
        <span className={styles.triggerIcon}>
          <ProductIcon name="calendar" />
        </span>
        <span className={styles.triggerCopy}>
          <span className={styles.triggerLabel}>
            Connect your Google Calendar
          </span>
          <span className={styles.triggerHint}>
            Try a real booking · No signup required
          </span>
        </span>
        <ProductIcon name="arrow" className={styles.triggerArrow} />
      </Dialog.Trigger>
      <Dialog.Portal>
        <Dialog.Overlay className={styles.overlay} />
        <Dialog.Content className={styles.dialog} aria-busy={busy}>
          <div className={styles.heading}>
            <span className={styles.eyebrow}>
              GOOGLE CALENDAR · LIVE BOOKING DEMO
            </span>
            <Dialog.Close
              className={styles.close}
              aria-label="Close Google Calendar demo"
            >
              ×
            </Dialog.Close>
          </div>
          <div
            className={booked ? styles.successMark : styles.mark}
            aria-hidden="true"
          >
            <ProductIcon name={booked ? "shield" : "calendar"} />
          </div>
          <Dialog.Title className={styles.title}>{title}</Dialog.Title>
          <Dialog.Description className={styles.description}>
            {booked
              ? "Check your selected Google Calendar to see it."
              : "Connect your account and create one real 30-minute test event. No HVACline signup required."}
          </Dialog.Description>
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
          {notice && (
            <p className={styles.note} role="status">
              {notice}
            </p>
          )}
          {busy && (
            <p className={styles.note} role="status">
              Loading your private demo…
            </p>
          )}
          {receipt ? (
            <>
              {!booked && (
                <p className={styles.note} role="status">
                  Your event has not been verified and may already exist. Check
                  booking status and your Google Calendar before creating
                  anything else.
                </p>
              )}
              <dl className={styles.receipt}>
                <div>
                  <dt>Calendar</dt>
                  <dd>{receipt.calendar_name}</dd>
                </div>
                <div>
                  <dt>Appointment</dt>
                  <dd>
                    {formatAppointment(receipt.starts_at, receipt.timezone)}
                  </dd>
                </div>
                <div>
                  <dt>Timezone</dt>
                  <dd>{receipt.timezone}</dd>
                </div>
                <div>
                  <dt>Duration</dt>
                  <dd>30 minutes</dd>
                </div>
                <div>
                  <dt>Reference</dt>
                  <dd className={styles.reference}>{receipt.reference}</dd>
                </div>
              </dl>
              {booked ? (
                <>
                  <div className={styles.upwork}>
                    <p>Want this connected to your business?</p>
                    <strong>Reach out to the developer on Upwork.</strong>
                  </div>
                  <p className={styles.note}>
                    Your temporary HVACline connection is closed. The test event
                    remains in Google Calendar; you can delete it there. You can
                    also remove the app’s access in your Google Account.
                  </p>
                  <Dialog.Close className={styles.primary}>Done</Dialog.Close>
                </>
              ) : (
                <>
                  <button
                    className={styles.primary}
                    disabled={busy || session?.state === "DISCONNECTED"}
                    onClick={() =>
                      void run(async () =>
                        applySession(await api("booking/status", {})),
                      )
                    }
                  >
                    Check booking status
                  </button>
                  <p className={styles.note}>
                    Closing or disconnecting this demo does not undo a request
                    already sent to Google.
                  </p>
                </>
              )}
            </>
          ) : session?.state === "CONNECTED" ? (
            <>
              <form
                onSubmit={(event) => void findTimes(event)}
                className={styles.stack}
              >
                <fieldset
                  disabled={busy || submitted}
                  className={styles.fields}
                >
                  <label>
                    Calendar you own
                    <select
                      required
                      value={calendarId}
                      onChange={(event) => {
                        const item = calendars.find(
                          (value) => value.id === event.target.value,
                        );
                        setCalendarId(event.target.value);
                        setDay(item ? localDate(item.timezone) : "");
                        clearSelection();
                      }}
                    >
                      <option value="">Choose a calendar</option>
                      {calendars.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.name} · {item.timezone}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Date{" "}
                    {calendar && (
                      <span className={styles.hint}>({calendar.timezone})</span>
                    )}
                    <input
                      type="date"
                      required
                      value={day}
                      disabled={!calendar}
                      min={calendar ? localDate(calendar.timezone) : undefined}
                      max={
                        calendar ? localDate(calendar.timezone, 60) : undefined
                      }
                      onChange={(event) => {
                        setDay(event.target.value);
                        clearSelection();
                      }}
                    />
                  </label>
                  <button
                    className={styles.secondary}
                    disabled={!calendarId || !day}
                  >
                    Find available times
                  </button>
                </fieldset>
              </form>
              {!calendars.length && (
                <p className={styles.note}>
                  No owned calendars were found. This demo only writes to
                  calendars you own.
                </p>
              )}
              <p className={styles.note}>
                Times are based on busy events in the selected calendar only,
                across the full day. They do not represent business opening
                hours or availability in your other calendars.
              </p>
              {availability && (
                <form
                  onSubmit={(event) => void book(event)}
                  className={styles.stack}
                >
                  <fieldset
                    disabled={busy || submitted}
                    className={styles.fields}
                  >
                    <label>
                      Available time · {availability.timezone}
                      <select
                        required
                        value={selection}
                        onChange={(event) => {
                          setSelection(event.target.value);
                          setConsent(false);
                        }}
                      >
                        <option value="">Choose a time</option>
                        {availability.slots.map((item) => (
                          <option key={item.selection} value={item.selection}>
                            {formatAppointment(
                              item.starts_at,
                              availability.timezone,
                            )}
                          </option>
                        ))}
                      </select>
                    </label>
                    {!availability.slots.length && (
                      <p className={styles.note}>
                        No free 30-minute times on this date. Try another day.
                      </p>
                    )}
                    {slot && (
                      <>
                        <p className={styles.connected}>
                          <strong>{availability.calendar_name}</strong>
                          <br />
                          {formatAppointment(
                            slot.starts_at,
                            availability.timezone,
                          )}{" "}
                          –{" "}
                          {formatAppointment(
                            slot.ends_at,
                            availability.timezone,
                          )}
                          <br />
                          {availability.timezone} · 30 minutes
                        </p>
                        <label className={styles.consent}>
                          <input
                            type="checkbox"
                            required
                            checked={consent}
                            onChange={(event) =>
                              setConsent(event.target.checked)
                            }
                          />
                          <span>
                            Create this real test event in my selected calendar
                            at the time shown above.
                          </span>
                        </label>
                        <p className={styles.note}>
                          Use a test calendar you own. No guests are invited,
                          and event reminders are disabled. You can remove the
                          event in Google Calendar.
                        </p>
                        <button
                          className={styles.primary}
                          disabled={!consent || submitted}
                        >
                          Confirm test appointment
                        </button>
                      </>
                    )}
                  </fieldset>
                </form>
              )}
            </>
          ) : session?.state === "DISCONNECTED" ? (
            <p className={styles.note}>
              Your temporary connection is closed. Existing events remain in
              Google Calendar. You can manage events there and remove the app’s
              access in your Google Account.
            </p>
          ) : (
            session && (
              <div className={styles.stack}>
                <ul className={styles.benefits}>
                  <li>Approve access securely with Google.</li>
                  <li>Choose a calendar you own and a free time.</li>
                  <li>See a real test appointment appear in your calendar.</li>
                </ul>
                <p className={styles.note}>
                  Google will ask to list your calendars, read availability and
                  manage events on calendars you own. This demo creates one
                  event after your confirmation. Temporary access is removed
                  from HVACline after booking, disconnect or 30 minutes.
                </p>
                <button
                  className={styles.primary}
                  disabled={busy}
                  onClick={authorize}
                >
                  Continue with Google <ProductIcon name="arrow" />
                </button>
                {continuation && (
                  <a
                    className={styles.secondary}
                    href={continuation}
                    referrerPolicy="no-referrer"
                  >
                    Resume approval in this tab
                  </a>
                )}
              </div>
            )
          )}
          {!booked && (
            <div className={styles.footer}>
              <button
                className={styles.textButton}
                disabled={busy || !session}
                onClick={() =>
                  void run(async () => applySession(await api("status")))
                }
              >
                Refresh session status
              </button>
              {session && session.state !== "DISCONNECTED" && (
                <button
                  className={styles.textButton}
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      await applySession(await api("disconnect", {}));
                      popup.current?.close();
                    })
                  }
                >
                  Disconnect
                </button>
              )}
            </div>
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
