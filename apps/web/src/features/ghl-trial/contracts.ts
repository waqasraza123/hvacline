export type TrialBooking = {
  reference: string;
  state:
    | "PREPARING"
    | "CONTACT_CREATING"
    | "CONTACT_UNKNOWN"
    | "APPOINTMENT_CREATING"
    | "UNKNOWN"
    | "FAILED"
    | "CONFIRMED";
  calendar_name: string;
  starts_at: string;
  ends_at: string;
  timezone: string | null;
  error_code: string | null;
};

export type TrialSession = {
  state:
    | "READY"
    | "AUTHORIZING"
    | "CHOOSE_LOCATION"
    | "CONNECTED"
    | "BOOKED"
    | "DISCONNECTED";
  expires_at: string;
  location_name: string | null;
  timezone: string | null;
  booking: TrialBooking | null;
};

export type TrialCalendar = { id: string; name: string; minutes: number };
export type TrialLocation = { id: string; name: string };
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
  if (!text(value)) return false;
  try {
    new Intl.DateTimeFormat("en", { timeZone: value }).format(new Date());
    return true;
  } catch {
    return false;
  }
}

export function parseSession(value: unknown): TrialSession {
  if (
    !record(value) ||
    ![
      "READY",
      "AUTHORIZING",
      "CHOOSE_LOCATION",
      "CONNECTED",
      "BOOKED",
      "DISCONNECTED",
    ].includes(String(value.state)) ||
    !timestamp(value.expires_at) ||
    !(value.location_name === null || text(value.location_name)) ||
    !(value.timezone === null || timezone(value.timezone))
  )
    throw new Error("The demo session could not be read. Refresh status.");
  if (value.booking !== null) {
    const booking = value.booking;
    if (
      !record(booking) ||
      !text(booking.reference, 100) ||
      ![
        "PREPARING",
        "CONTACT_CREATING",
        "CONTACT_UNKNOWN",
        "APPOINTMENT_CREATING",
        "UNKNOWN",
        "FAILED",
        "CONFIRMED",
      ].includes(String(booking.state)) ||
      !text(booking.calendar_name) ||
      !timestamp(booking.starts_at) ||
      !timestamp(booking.ends_at) ||
      !(booking.timezone === null || timezone(booking.timezone)) ||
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
    value.calendars.length > 500 ||
    !value.calendars.every(
      (row: unknown) =>
        record(row) &&
        text(row.id, 200) &&
        text(row.name) &&
        Number.isInteger(row.minutes) &&
        Number(row.minutes) > 0 &&
        Number(row.minutes) <= 480,
    )
  )
    throw new Error("Your calendars could not be read. Please refresh.");
  return value.calendars as TrialCalendar[];
}

export function parseLocations(value: unknown): {
  locations: TrialLocation[];
  next_page: string | null;
} {
  if (
    !record(value) ||
    !Array.isArray(value.locations) ||
    value.locations.length > 100 ||
    !value.locations.every(
      (row: unknown) => record(row) && text(row.id, 200) && text(row.name),
    ) ||
    !(value.next_page === null || text(value.next_page, 4096))
  )
    throw new Error("Your GHL accounts could not be read. Please refresh.");
  return value as { locations: TrialLocation[]; next_page: string | null };
}

export function parseAvailability(value: unknown): TrialAvailability {
  if (
    !record(value) ||
    !timezone(value.timezone) ||
    !text(value.calendar_name) ||
    !Number.isInteger(value.minutes) ||
    Number(value.minutes) <= 0 ||
    Number(value.minutes) > 480 ||
    !Array.isArray(value.slots) ||
    value.slots.length > 1440 ||
    !value.slots.every(
      (row: unknown) =>
        record(row) &&
        timestamp(row.starts_at) &&
        timestamp(row.ends_at) &&
        text(row.selection, 4096),
    )
  )
    throw new Error("Available times could not be read. Please refresh.");
  return value as TrialAvailability;
}

export function approvalUrl(value: unknown): string {
  if (!record(value) || !text(value.url, 8192))
    throw new Error("GHL approval could not be opened.");
  const url = new URL(value.url);
  if (
    url.origin !== "https://marketplace.gohighlevel.com" ||
    !["/oauth/chooselocation", "/v2/oauth/chooselocation"].includes(
      url.pathname,
    ) ||
    url.username ||
    url.password ||
    url.hash
  )
    throw new Error("GHL approval could not be opened.");
  return url.toString();
}

export function bookingMessage(booking: TrialBooking): string {
  if (booking.state === "CONFIRMED") return "Your test appointment is booked!";
  if (booking.state === "FAILED")
    return "GoHighLevel did not confirm this appointment. A contact may have been created. Check your GHL account before starting another demo.";
  return "The booking outcome is uncertain. An appointment or contact may already exist in GHL. Check status and your GHL calendar; do not create a replacement. Reach out to the developer on Upwork if you need help.";
}

export function formatAppointment(value: string, timezone: string) {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: timezone,
  }).format(new Date(value));
}

export function localDate(timezone: string, days = 0) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: timezone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(new Date());
  const part = (name: string) =>
    parts.find((item) => item.type === name)?.value ?? "";
  const date = new Date(
    `${part("year")}-${part("month")}-${part("day")}T12:00:00Z`,
  );
  date.setUTCDate(date.getUTCDate() + days);
  return date.toISOString().slice(0, 10);
}
