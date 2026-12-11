# 0002: Sign-in, roles and region scope

## Status

Accepted

## Context

The control room is used by people with different jobs: dispatchers send engines in one
region, commanders run a region's fleet and lend engines, a national coordinator sees and
decides across regions, admins look after people and reference data, and viewers watch.
Mutual aid adds a separation-of-duties rule: whoever asks for help must not be the one who
grants it. The audit log has to show who did each thing.

## Decision

**Sessions in the database, not tokens in the browser.** Signing in creates a row holding a
SHA-256 of a random token; the browser keeps the token in an HTTP-only, `SameSite=Lax`
cookie. Signing out, disabling a user, or changing their role or region revokes their rows, so
the change takes effect on the next request. A JWT would carry the old role until it expired.

**CSRF token on every write.** A cookie is sent on cross-site requests too, so each session
carries a second random token that the browser must echo in `X-CSRF-Token` on anything but
GET. The API returns it at sign-in; the page holds it in memory, never in storage.

**Passwords** are hashed with argon2, at least twelve characters. Five wrong attempts in a row
lock the account for fifteen minutes; an unknown email costs the same time as a wrong password
and gets the same answer.

**One permission matrix.** `brigade.rbac.MATRIX` maps each role to its permissions. Routes ask
for a permission through one dependency; they never test a role. Admins manage people and
reference data but do not run incidents; coordinators do.

**Scope is separate from permission.** A dispatcher may dispatch, but only in their region.
Services call `require_scope` with the region the object belongs to (an incident's region, a
vehicle's serving region, a request's lending region). Reads stay national, because a
dispatcher needs to see a neighbour's calls to ask for help.

**The browser hides, the server decides.** The page receives the user's permissions and hides
what would be refused. Nothing it hides is relied on.

## How it is checked

- A table test sends every route to one user of every role and asserts allowed or refused
  from the matrix; another test fails if a route is missing from the table.
- Scope, separation of duties, lockout, expiry, CSRF and sign-out-on-change each have tests.
- Twelve deliberate breaks of this layer (scope always true, CSRF unchecked, requester
  approving their own request, lending the last engine, and more) each fail the suite.

## Consequences

Every request reads a session row; at this scale that is nothing. An identity provider (OIDC)
can replace the password step later without touching permissions or scope, because they key
on the user row, not on how the user signed in.
