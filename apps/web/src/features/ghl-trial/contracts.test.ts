import { afterEach, expect, it, vi } from "vitest";
import {
  approvalUrl,
  bookingMessage,
  formatAppointment,
  localDate,
  parseAvailability,
  parseCalendars,
  parseSession,
  type TrialBooking,
} from "./contracts";

afterEach(() => vi.useRealTimers());

const receipt: TrialBooking = {
  reference: "synthetic-reference",
  state: "CONFIRMED",
  calendar_name: "Synthetic calendar",
  starts_at: "2026-12-03T15:00:00Z",
  ends_at: "2026-12-03T15:30:00Z",
  timezone: "America/New_York",
  error_code: null,
};

it("requires a verified receipt before representing a booked session", () => {
  const session = {
    state: "BOOKED",
    expires_at: "2026-12-01T14:00:00Z",
    location_name: "Synthetic business",
    timezone: "America/New_York",
    booking: receipt,
  };
  expect(parseSession(session).booking?.state).toBe("CONFIRMED");
  expect(() => parseSession({ ...session, booking: null })).toThrow();
  expect(() =>
    parseSession({ ...session, booking: { ...receipt, state: "UNKNOWN" } }),
  ).toThrow();
  expect(bookingMessage({ ...receipt, state: "UNKNOWN" })).toContain(
    "do not create a replacement",
  );
  expect(bookingMessage({ ...receipt, state: "CONTACT_UNKNOWN" })).toContain(
    "uncertain",
  );
});

it("rejects unexpected approval destinations", () => {
  expect(
    approvalUrl({
      url: "https://marketplace.gohighlevel.com/oauth/chooselocation?state=synthetic",
    }),
  ).toContain("marketplace.gohighlevel.com");
  expect(
    approvalUrl({
      url: "https://marketplace.gohighlevel.com/v2/oauth/chooselocation?loginWindowOpenMode=self&state=synthetic",
    }),
  ).toContain("loginWindowOpenMode=self");
  for (const url of [
    "https://foreign.example/oauth/chooselocation",
    "javascript:alert(1)",
    "https://marketplace.gohighlevel.com@foreign.example/oauth/chooselocation",
    "https://marketplace.gohighlevel.com/unexpected",
    "https://foreign.example/v2/oauth/chooselocation",
    "https://marketplace.gohighlevel.com/v2/oauth/chooselocation/extra",
  ])
    expect(() => approvalUrl({ url })).toThrow();
});

it("validates available slots and rejects malformed calendar payloads", () => {
  expect(
    parseCalendars({
      calendars: [
        { id: "calendar-one", name: "Synthetic calendar", minutes: 30 },
      ],
    }),
  ).toHaveLength(1);
  expect(() =>
    parseCalendars({
      calendars: [
        { id: "calendar-one", name: "Synthetic calendar", minutes: -1 },
      ],
    }),
  ).toThrow();
  expect(() =>
    parseAvailability({
      timezone: "UTC",
      calendar_name: "Synthetic calendar",
      minutes: 30,
      slots: [
        { starts_at: "tomorrow", ends_at: "later", selection: "synthetic" },
      ],
    }),
  ).toThrow();
});

it("uses the GHL timezone for dates and appointment presentation", () => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-12-01T01:00:00Z"));
  expect(localDate("America/New_York")).toBe("2026-11-30");
  expect(localDate("Asia/Karachi")).toBe("2026-12-01");
  expect(localDate("America/New_York", 60)).toBe("2027-01-29");
  expect(
    formatAppointment("2026-12-03T15:00:00Z", "America/New_York"),
  ).toContain("10:00");
});
