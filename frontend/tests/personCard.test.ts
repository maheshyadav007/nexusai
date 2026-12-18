import { describe, expect, it } from "vitest";
import { localTime } from "@/ui/features/messages/PersonCard";
import { roomIcon } from "@/ui/features/messages/roomIcon";

describe("person card and room avatars", () => {
  it("shows a time only for a real time zone", () => {
    expect(localTime("Asia/Kolkata", new Date("2026-12-17T10:00:00Z"))).toMatch(/3:30/);
    expect(localTime("Not/AZone")).toBeNull();
  });
  it("draws a DM as the person and other rooms by kind", () => {
    expect(roomIcon("direct")).toBeUndefined();
    expect(roomIcon("group")).toBe("roomGroup");
    expect(roomIcon("channel")).toBe("roomChannel");
    expect(roomIcon("notice")).toBe("roomChannel");
  });
});
