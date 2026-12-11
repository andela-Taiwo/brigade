import { describe, expect, it, vi } from "vitest";

import { fakeApi } from "../test/render";
import { api, ApiError, setCsrfToken, setUnauthorisedHandler, withQuery } from "./client";

describe("withQuery", () => {
  it("drops empty values and keeps the rest in order", () => {
    expect(withQuery("/api/incidents", { status: "open", region_id: undefined, active: true, q: "" })).toBe(
      "/api/incidents?status=open&active=true",
    );
  });

  it("returns the bare path when nothing is set", () => {
    expect(withQuery("/api/zones", { region_id: null })).toBe("/api/zones");
  });
});

describe("api", () => {
  it("sends the CSRF token on writes but not on reads", async () => {
    setCsrfToken("token-123");
    const { calls } = fakeApi({ "GET /api/zones": [], "POST /api/incidents": { status: 201, body: {} } });

    await api.get("/api/zones");
    await api.post("/api/incidents", { zone_id: 1 });

    const headers = (i: number) => (calls[i]?.init?.headers ?? {}) as Record<string, string>;
    expect(headers(0)["X-CSRF-Token"]).toBeUndefined();
    expect(headers(1)["X-CSRF-Token"]).toBe("token-123");
    expect(calls[1]?.init?.credentials).toBe("same-origin");
  });

  it("turns a refusal into an ApiError carrying the server's message", async () => {
    fakeApi({ "POST /api/aid": () => ({ status: 409, body: { detail: "the request is already approved" } }) });

    const error = await api.post("/api/aid").catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(409);
    expect((error as ApiError).message).toBe("the request is already approved");
  });

  it("joins validation errors into one readable line", async () => {
    fakeApi({
      "POST /api/users": () => ({
        status: 422,
        body: {
          detail: [
            { loc: ["body", "email"], msg: "String should match pattern" },
            { loc: ["body", "name"], msg: "Field required" },
          ],
        },
      }),
    });

    const error = (await api.post("/api/users", {}).catch((e: unknown) => e)) as ApiError;

    expect(error.message).toBe("email: String should match pattern; name: Field required");
  });

  it("keeps the list of problems a country file reports", async () => {
    fakeApi({
      "POST /api/country": () => ({ status: 422, body: { detail: "2 problem(s)", problems: ["a", "b"] } }),
    });

    const error = (await api.post("/api/country").catch((e: unknown) => e)) as ApiError;

    expect(error.problems).toEqual(["a", "b"]);
  });

  it("tells the app when a session has ended, but not for a failed sign-in", async () => {
    const onGone = vi.fn();
    setUnauthorisedHandler(onGone);
    fakeApi({
      "GET /api/incidents": () => ({ status: 401, body: { detail: "sign in first" } }),
      "POST /api/auth/login": () => ({ status: 401, body: { detail: "email or password is wrong" } }),
    });

    await api.post("/api/auth/login", {}).catch(() => undefined);
    expect(onGone).not.toHaveBeenCalled();

    await api.get("/api/incidents").catch(() => undefined);
    expect(onGone).toHaveBeenCalledTimes(1);
    setUnauthorisedHandler(null);
  });

  it("returns nothing for 204 responses", async () => {
    fakeApi({ "DELETE /api/vehicles/3": () => ({ status: 204 }) });

    await expect(api.delete("/api/vehicles/3")).resolves.toBeUndefined();
  });
});
