import { afterEach, expect, it, vi } from "vitest";
import { formatCalendarAppointment, localDate } from "@/lib/calendar-display";
import {
  approvalUrl,
  parseAvailability,
  parseCalendars,
  parseSession,
  type TrialBooking,
} from "./contracts";

afterEach(() => vi.useRealTimers());

const receipt: TrialBooking = {
  reference: "synthetic-reference",
  state: "CONFIRMED",
  calendar_name: "Synthetic test calendar",
  starts_at: "2027-01-10T12:00:00Z",
  ends_at: "2027-01-10T12:30:00Z",
  timezone: "America/New_York",
  error_code: null,
};

it("requires verified matching receipt state before showing a booked session", () => {
  const session = {
    state: "BOOKED",
    expires_at: "2027-01-09T12:00:00Z",
    booking: receipt,
  };
  expect(parseSession(session).booking?.state).toBe("CONFIRMED");
  expect(() => parseSession({ ...session, booking: null })).toThrow();
  expect(() =>
    parseSession({ ...session, booking: { ...receipt, state: "UNKNOWN" } }),
  ).toThrow();
  expect(() =>
    parseSession({
      ...session,
      booking: { ...receipt, timezone: "Invalid/Zone" },
    }),
  ).toThrow();
});

it("accepts only the Google approval endpoint", () => {
  expect(
    approvalUrl({
      url: "https://accounts.google.com/o/oauth2/v2/auth?state=synthetic",
    }),
  ).toContain("accounts.google.com");
  for (const url of [
    "https://foreign.example/o/oauth2/v2/auth",
    "javascript:alert(1)",
    "https://accounts.google.com@foreign.example/o/oauth2/v2/auth",
    "https://accounts.google.com/other",
    "https://marketplace.gohighlevel.com/oauth/chooselocation",
  ])
    expect(() => approvalUrl({ url })).toThrow();
});

it("validates calendars and exact duration without substituting invalid timezones", () => {
  expect(
    parseCalendars({
      calendars: [
        { id: "synthetic@example.com", name: "Synthetic", timezone: "UTC" },
      ],
    }),
  ).toHaveLength(1);
  expect(() =>
    parseCalendars({
      calendars: [
        { id: "synthetic", name: "Synthetic", timezone: "Invalid/Zone" },
      ],
    }),
  ).toThrow();
  const availability = {
    timezone: "UTC",
    calendar_name: "Synthetic",
    minutes: 30,
    slots: [
      {
        starts_at: receipt.starts_at,
        ends_at: receipt.ends_at,
        selection: "synthetic-selection",
      },
    ],
  };
  expect(parseAvailability(availability).slots).toHaveLength(1);
  expect(() => parseAvailability({ ...availability, minutes: 60 })).toThrow();
  expect(() =>
    parseAvailability({
      ...availability,
      slots: [{ ...availability.slots[0], ends_at: receipt.starts_at }],
    }),
  ).toThrow();
});

it("uses calendar-local dates and distinguishes the repeated DST hour", () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2027-01-10T01:00:00Z"));
  expect(localDate("America/New_York")).toBe("2027-01-09");
  expect(localDate("Asia/Karachi")).toBe("2027-01-10");
  const first = formatCalendarAppointment(
    "2027-11-07T05:00:00Z",
    "America/New_York",
  );
  const second = formatCalendarAppointment(
    "2027-11-07T06:00:00Z",
    "America/New_York",
  );
  expect(first).not.toBe(second);
});
