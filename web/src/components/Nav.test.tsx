import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { Role } from "../api/types";
import { AuthContext } from "../auth/AuthContext";
import { ROUTER_FUTURE } from "../App";
import { authAs, userWith } from "../test/render";
import { Nav } from "./Layout";
import { StatusBadge } from "./ui";

function linksFor(role: Role): string[] {
  render(
    <AuthContext.Provider value={authAs(userWith(role, role === "dispatcher" || role === "commander" ? 1 : null))}>
      <MemoryRouter future={ROUTER_FUTURE}>
        <Nav />
      </MemoryRouter>
    </AuthContext.Provider>,
  );
  return screen.getAllByRole("link").map((link) => link.textContent ?? "");
}

describe("Nav", () => {
  it("shows a viewer the board but not administration", () => {
    const links = linksFor("viewer");
    expect(links).toContain("Incidents");
    expect(links).toContain("Coverage");
    expect(links).not.toContain("Users");
    expect(links).not.toContain("Audit log");
  });

  it("shows an admin users and the audit log", () => {
    const links = linksFor("admin");
    expect(links).toContain("Users");
    expect(links).toContain("Audit log");
  });

  it("shows a coordinator the audit log but not user administration", () => {
    const links = linksFor("coordinator");
    expect(links).toContain("Audit log");
    expect(links).not.toContain("Users");
  });
});

describe("StatusBadge", () => {
  it("labels and colours a status", () => {
    render(<StatusBadge status="out_of_service" />);
    const badge = screen.getByText("Out of service");
    expect(badge).toHaveClass("badge-muted");
  });
});
