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
import { providerFetch } from "@/lib/provider-fetch";
import {
  approvalUrl,
  bookingMessage,
  formatAppointment,
  localDate,
  parseAvailability,
  parseCalendars,
  parseLocations,
  parseSession,
  record,
  type TrialAvailability,
  type TrialCalendar,
  type TrialLocation,
  type TrialSession,
} from "./contracts";
import styles from "./trial.module.css";

async function api(path: string, body?: object): Promise<unknown> {
  const response = await providerFetch(`/api/ghl-trial/${path}`, {
    method: body ? "POST" : "GET",
    cache: "no-store",
    redirect: "error",
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(35_000),
  });
  const value: unknown = await response.json();
  if (!response.ok)
    throw new Error(
      record(value) &&
        record(value.error) &&
        typeof value.error.message === "string"
        ? value.error.message
        : "The connection was interrupted. Check status before trying again.",
    );
  return value;
}

export function GhlTrialDialog({
  className,
  autoOpen = false,
  approval,
}: {
  className?: string;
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
  const [locations, setLocations] = useState<TrialLocation[]>([]);
  const [nextPage, setNextPage] = useState<string | null>(null);
  const [calendarId, setCalendarId] = useState("");
  const [day, setDay] = useState("");
  const [availability, setAvailability] = useState<TrialAvailability | null>(
    null,
  );
  const [selection, setSelection] = useState("");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [consent, setConsent] = useState(false);
  const [submitted, setSubmitted] = useState(false);
  const running = useRef(false);
  const initialOpened = useRef(false);
  const popup = useRef<Window | null>(null);
  const requestId = useRef<string | null>(null);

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

  const applySession = useCallback(async (value: unknown) => {
    const current = parseSession(value);
    setSession(current);
    if (current.state !== "AUTHORIZING") setNotice("");
    setSubmitted(current.booking !== null);
    if (current.booking) {
      setName("");
      setEmail("");
      setConsent(false);
    }
    if (current.state === "CHOOSE_LOCATION") {
      const result = parseLocations(await api("locations"));
      setLocations(result.locations);
      setNextPage(result.next_page);
    } else if (current.state === "CONNECTED" && !current.booking) {
      const result = parseCalendars(await api("calendars"));
      setCalendars(result);
      setCalendarId((previous) =>
        result.some((calendar) => calendar.id === previous) ? previous : "",
      );
      if (current.timezone)
        setDay((previous) => previous || localDate(current.timezone!));
    }
  }, []);

  const openDemo = useCallback(() => {
    setOpen(true);
    void run(async () => {
      await applySession(await api("session", {}));
      if (approval === "failed")
        setError(
          "GHL approval could not be completed. Check status or start approval again.",
        );
      if (approval === "denied")
        setNotice("GHL access was declined. Nothing was booked.");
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
        event.data.type !== "ghl-trial-approval"
      )
        return;
      setContinuation("");
      const outcome = event.data.outcome;
      void run(async () => {
        await applySession(await api("status"));
        if (outcome === "failed")
          setError(
            "GHL approval could not be completed. Check status or start approval again.",
          );
        if (outcome === "denied")
          setNotice("GHL access was declined. Nothing was booked.");
      });
    };
    window.addEventListener("message", receive);
    return () => window.removeEventListener("message", receive);
  }, [applySession, run]);

  useEffect(() => {
    if (!open || session?.booking?.state !== "CONFIRMED") return;
    void api("completed", {}).catch(() => undefined);
  }, [open, session?.booking?.reference, session?.booking?.state]);

  function authorize() {
    if (running.current) return;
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
          "Sign in and select an account in the GoHighLevel approval window. If login leaves you on Marketplace, return here and use Resume approval in this tab.",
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
    setAvailability(null);
    setSelection("");
    setConsent(false);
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
            name,
            email,
            confirmed: true,
          }),
        );
      } catch (failure) {
        try {
          await applySession(await api("status"));
        } catch {
          /* Keep submission locked until the server can report its outcome. */
        }
        throw failure;
      }
    });
  }

  const receipt = session?.booking;
  const booked = receipt?.state === "CONFIRMED";
  const timezone = session?.timezone;
  const slot = availability?.slots.find((item) => item.selection === selection);
  const title = booked
    ? "Your test appointment is booked!"
    : session?.state === "CHOOSE_LOCATION"
      ? "Choose your GHL account"
      : session?.state === "CONNECTED"
        ? "Book your test appointment"
        : "Connect your own GHL account";

  return (
    <Dialog.Root
      open={open}
      onOpenChange={(value) => (value ? openDemo() : setOpen(false))}
    >
      <Dialog.Trigger
        className={[styles.trigger, className].filter(Boolean).join(" ")}
      >
        <span className={styles.triggerIcon}>
          <ProductIcon name="calendar" />
        </span>
        <span className={styles.triggerCopy}>
          <span className={styles.triggerLabel}>
            Connect your own GHL account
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
              GOHIGHLEVEL · LIVE BOOKING DEMO
            </span>
            <Dialog.Close className={styles.close} aria-label="Close GHL demo">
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
              ? "Check your selected GoHighLevel calendar to see it."
              : "Connect your account and create one real test appointment. No HVACline signup required."}
          </Dialog.Description>
          {error && (
            <p className={styles.error} role="alert">
              {error}
            </p>
          )}
          {notice && !receipt && (
            <p className={styles.note} role="status">
              {notice}
            </p>
          )}
          {busy && (
            <p role="status" className={styles.note}>
              Connecting with your private demo session…
            </p>
          )}
          {receipt ? (
            <>
              {!booked && (
                <p className={styles.note} role="status">
                  {bookingMessage(receipt)}
                </p>
              )}
              <dl className={styles.receipt}>
                <div>
                  <dt>GHL account</dt>
                  <dd>{session?.location_name ?? "Your selected account"}</dd>
                </div>
                <div>
                  <dt>Calendar</dt>
                  <dd>{receipt.calendar_name}</dd>
                </div>
                <div>
                  <dt>Appointment</dt>
                  <dd>
                    {formatAppointment(
                      receipt.starts_at,
                      receipt.timezone ?? "UTC",
                    )}
                  </dd>
                </div>
                <div>
                  <dt>Timezone</dt>
                  <dd>{receipt.timezone}</dd>
                </div>
                <div>
                  <dt>Duration</dt>
                  <dd>
                    {Math.round(
                      (Date.parse(receipt.ends_at) -
                        Date.parse(receipt.starts_at)) /
                        60_000,
                    )}{" "}
                    minutes
                  </dd>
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
                    Your temporary HVACline connection is closed. The test
                    appointment and contact remain in GHL; you can manage them
                    there. Remove the demo app in GHL Connected Apps when
                    finished.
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
                    already sent to GHL.
                  </p>
                </>
              )}
            </>
          ) : session?.state === "CHOOSE_LOCATION" ? (
            <div className={styles.stack}>
              <p className={styles.note}>
                Select one account where you installed the demo.
              </p>
              {locations.map((location) => (
                <button
                  className={styles.secondary}
                  disabled={busy}
                  key={location.id}
                  onClick={() =>
                    void run(async () =>
                      applySession(
                        await api("location", { location_id: location.id }),
                      ),
                    )
                  }
                >
                  {location.name}
                </button>
              ))}
              {!locations.length && (
                <p>No installed accounts are available to your GHL user.</p>
              )}
              {nextPage && (
                <button
                  className={styles.secondary}
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      const result = parseLocations(
                        await api(
                          `locations?${new URLSearchParams({ page: nextPage })}`,
                        ),
                      );
                      setLocations((previous) => [
                        ...previous,
                        ...result.locations,
                      ]);
                      setNextPage(result.next_page);
                    })
                  }
                >
                  More accounts
                </button>
              )}
            </div>
          ) : session?.state === "CONNECTED" && timezone ? (
            <>
              <p className={styles.connected}>
                Connected to <strong>{session.location_name}</strong>
              </p>
              <form
                onSubmit={(event) => void findTimes(event)}
                className={styles.stack}
              >
                <fieldset
                  disabled={busy || submitted}
                  className={styles.fields}
                >
                  <label>
                    Calendar
                    <select
                      required
                      value={calendarId}
                      onChange={(event) => {
                        setCalendarId(event.target.value);
                        setAvailability(null);
                        setSelection("");
                        setConsent(false);
                      }}
                    >
                      <option value="">Choose a calendar</option>
                      {calendars.map((calendar) => (
                        <option key={calendar.id} value={calendar.id}>
                          {calendar.name} · {calendar.minutes} minutes
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Date <span className={styles.hint}>({timezone})</span>
                    <input
                      type="date"
                      required
                      min={localDate(timezone)}
                      max={localDate(timezone, 60)}
                      value={day}
                      onChange={(event) => {
                        setDay(event.target.value);
                        setAvailability(null);
                        setSelection("");
                        setConsent(false);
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
                  No supported calendars were found. This demo supports active
                  personal, round-robin and event calendars with a fixed
                  duration.
                </p>
              )}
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
                      Available time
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
                        No available times on this date. Try another day.
                      </p>
                    )}
                    {slot && (
                      <>
                        <label>
                          Your name
                          <input
                            autoComplete="name"
                            required
                            maxLength={120}
                            value={name}
                            onChange={(event) => setName(event.target.value)}
                          />
                        </label>
                        <label>
                          Your email
                          <input
                            type="email"
                            autoComplete="email"
                            required
                            maxLength={254}
                            value={email}
                            onChange={(event) => setEmail(event.target.value)}
                          />
                        </label>
                        <div className={styles.review}>
                          <strong>{availability.calendar_name}</strong>
                          <span>
                            {formatAppointment(
                              slot.starts_at,
                              availability.timezone,
                            )}
                          </span>
                          <span>
                            {availability.minutes} minutes ·{" "}
                            {availability.timezone}
                          </span>
                        </div>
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
                            Create this real test appointment using my details.
                            A GHL contact will be created if needed. I
                            understand existing contact workflows may run.
                          </span>
                        </label>
                        <p className={styles.note}>
                          Use your own details and a test calendar. Appointment
                          notifications are disabled for this demo. You can
                          remove the appointment and any new contact in GHL.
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
              {submitted && (
                <p className={styles.note}>
                  Your request was sent. Check status before attempting anything
                  else.
                </p>
              )}
            </>
          ) : session?.state === "DISCONNECTED" ? (
            <p className={styles.note}>
              Your temporary connection is closed. Existing GHL records and the
              app installation remain in your account. You can manage them in
              GHL.
            </p>
          ) : (
            session && (
              <div className={styles.stack}>
                <ul className={styles.benefits}>
                  <li>Approve access securely in GoHighLevel.</li>
                  <li>Choose your calendar and an available time.</li>
                  <li>See a real appointment appear in your account.</li>
                </ul>
                <p className={styles.note}>
                  We use temporary access to calendar availability and
                  contact/appointment creation. Access closes after booking,
                  disconnect or 30 minutes. No password or API token to copy.
                </p>
                <button
                  className={styles.primary}
                  disabled={busy}
                  onClick={authorize}
                >
                  Continue with GoHighLevel <ProductIcon name="arrow" />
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
                      setName("");
                      setEmail("");
                      setAvailability(null);
                      setContinuation("");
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
