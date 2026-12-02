import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { duration, safety, words } from "../lib/format";
import fixture from "./fixture.json";

afterEach(() => vi.restoreAllMocks());
const ok = (body: unknown = fixture) => new Response(JSON.stringify(body));

describe("dashboard", () => {
  it("shows a skeleton, then every section", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok());
    render(<App />);
    expect(screen.getAllByLabelText("Loading results").length).toBeGreaterThan(0);
    for (const h of [/Diagnosed before/, /handled three ways/, /What each part/, /still gets it wrong/, /One Thursday/]) {
      expect(await screen.findByRole("heading", { name: h })).toBeTruthy();
    }
    expect(screen.getByLabelText("Work order")).toBeTruthy();
    expect(screen.getByRole("img", { name: /Load and capacity/ })).toBeTruthy();
  });

  it("switches the measure", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok());
    render(<App />);
    const tab = await screen.findByRole("tab", { name: "Wrong parts shipped" });
    fireEvent.click(tab);
    await waitFor(() => expect(tab.getAttribute("aria-selected")).toBe("true"));
    expect(screen.getByRole("tabpanel", { name: "Wrong parts shipped" })).toBeTruthy();
  });

  it("shows empty states when a run has no example and no misses", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok({ ...fixture, example: null, agent_misses: {} }));
    render(<App />);
    expect(await screen.findByText("No example case in this run.")).toBeTruthy();
    expect(screen.getByText("No misses in this run")).toBeTruthy();
  });

  it("explains a failed load and retries", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response("", { status: 500 })).mockResolvedValue(ok());
    render(<App />);
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    fireEvent.click(screen.getByText("Try again"));
    expect(await screen.findByRole("heading", { name: /handled three ways/ })).toBeTruthy();
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("says things the way a service engineer would", () => {
    expect(words("oil_seal_leak")).toBe("oil seal leak");
    expect(safety("refrigerant_cert")).toBe("F-gas certificate");
    expect(duration(2040)).toBe("2.0 s");
    expect(duration(182_000)).toBe("3 min");
    expect(duration(null)).toBe("–");
  });
});
