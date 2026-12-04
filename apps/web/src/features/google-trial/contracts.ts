export type TrialBooking = {
  reference: string;
  state: "CREATING" | "UNKNOWN" | "CONFIRMED";
  calendar_name: string;
  starts_at: string;
  ends_at: string;
  timezone: string;
  error_code: string | null;
};

export type TrialSession = {
  state: "READY" | "AUTHORIZING" | "CONNECTED" | "BOOKED" | "DISCONNECTED";
  expires_at: string;
  booking: TrialBooking | null;
};

export type TrialCalendar = { id: string; name: string; timezone: string };
export type TrialSlot = {
  starts_at: string;
  ends_at: string;
  selection: string;
};
export type TrialAvailability = {
  timezone: string;
  calendar_name: string;
  minutes: number;
  slots: TrialSlot[];
};

export function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function text(value: unknown, maximum = 500): value is string {
  return (
    typeof value === "string" && value.length > 0 && value.length <= maximum
  );
}

function timestamp(value: unknown): value is string {
  return (
    typeof value === "string" &&
    /^\d{4}-\d{2}-\d{2}T/.test(value) &&
    Number.isFinite(Date.parse(value))
  );
}

function timezone(value: unknown): value is string {
  if (!text(value, 100)) return false;
  try {
    new Intl.DateTimeFormat("en", { timeZone: value }).format(new Date());
    return true;
  } catch {
    return false;
  }
}

function validSlot(value: unknown): value is TrialSlot {
  return (
    record(value) &&
    timestamp(value.starts_at) &&
    timestamp(value.ends_at) &&
    Date.parse(value.ends_at) - Date.parse(value.starts_at) === 30 * 60_000 &&
    text(value.selection, 4096)
  );
}

export function parseSession(value: unknown): TrialSession {
  if (
    !record(value) ||
    !["READY", "AUTHORIZING", "CONNECTED", "BOOKED", "DISCONNECTED"].includes(
      String(value.state),
    ) ||
    !timestamp(value.expires_at)
  )
    throw new Error("The demo session could not be read. Refresh status.");
  if (value.booking !== null) {
    const booking = value.booking;
    if (
      !record(booking) ||
      !text(booking.reference, 100) ||
      !["CREATING", "UNKNOWN", "CONFIRMED"].includes(String(booking.state)) ||
      !text(booking.calendar_name) ||
      !timezone(booking.timezone) ||
      !timestamp(booking.starts_at) ||
      !timestamp(booking.ends_at) ||
      Date.parse(booking.ends_at) - Date.parse(booking.starts_at) !==
        30 * 60_000 ||
      !(booking.error_code === null || text(booking.error_code, 100))
    )
      throw new Error(
        "The booking result could not be read. Check status before submitting again.",
      );
  }
  if (
    value.state === "BOOKED" &&
    (!record(value.booking) || value.booking.state !== "CONFIRMED")
  )
    throw new Error("The appointment has not been verified. Check status.");
  return value as TrialSession;
}

export function parseCalendars(value: unknown): TrialCalendar[] {
  if (
    !record(value) ||
    !Array.isArray(value.calendars) ||
    value.calendars.length > 1000 ||
    !value.calendars.every(
      (item: unknown) =>
        record(item) &&
        text(item.id, 1024) &&
        text(item.name) &&
        timezone(item.timezone),
    )
  )
    throw new Error("Your calendars could not be read. Refresh status.");
  return value.calendars as TrialCalendar[];
}

export function parseAvailability(value: unknown): TrialAvailability {
  if (
    !record(value) ||
    !timezone(value.timezone) ||
    !text(value.calendar_name) ||
    value.minutes !== 30 ||
    !Array.isArray(value.slots) ||
    value.slots.length > 60 ||
    !value.slots.every(validSlot)
  )
    throw new Error("Available times could not be read. Please refresh.");
  return value as TrialAvailability;
}

export function approvalUrl(value: unknown): string {
  if (!record(value) || !text(value.url, 8192))
    throw new Error("Google approval could not be opened.");
  const url = new URL(value.url);
  if (
    url.origin !== "https://accounts.google.com" ||
    url.pathname !== "/o/oauth2/v2/auth" ||
    url.username ||
    url.password ||
    url.hash
  )
    throw new Error("Google approval could not be opened.");
  return url.toString();
}
