# Authorization-matrix replay

Authorized access-control testing: replay operator-authored request templates
against a host you are **explicitly permitted to test**, under several
vault-held identities, and compare each answer against the owner's. The output
tells you where to look — it never tells you what is vulnerable.

**Classes are leads, never verdicts.** Different credentials do not prove
different users; shared public content, login pages, and a pair of HTTP 200
responses are not proof of unauthorized access. Establish account identity,
resource ownership, and expected permissions separately, then confirm every
lead manually. This tool never assigns a vulnerability verdict — matching
aiZee's proof-over-prose discipline and the ARTEX AuthMatrix semantics that
inspired the design (clean-room implementation).

## Gates — all must hold, in this order

1. `security_testing.session_vault` — identities come from the encrypted vault.
2. `security_testing.auth_matrix` — the master replay switch.
3. The target host must appear in `security_testing.authorized_hosts` —
   the operator's declared authorization boundary.
4. Mutating methods (POST/PUT/PATCH/DELETE) additionally require
   `security_testing.allow_mutating`.
5. Every connection passes the unified egress gate, scoped to the exact
   scheme/host/port of the plan, with pinned validated addresses.

Everything is off by default. Enabling any of these in Dashboard → Settings →
Security Testing asks for explicit confirmation against the authorization
notice.

## What a run does

```
aizee authmatrix status [--json]
aizee authmatrix run --file plan.json [--json]     # stdin when --file omitted
```

A plan:

```json
{
  "scheme": "https",
  "host": "app.example.com",
  "port": 443,
  "owner": "owner-session-label",
  "roles": ["user-b-label"],
  "endpoints": [
    {"id": "profile", "method": "GET", "path": "/api/users/7"},
    {"id": "cancel", "method": "POST", "path": "/api/orders/9/cancel",
     "owner_observed": {"status": 302, "location": "https://app.example.com/orders"}}
  ]
}
```

- One scheme/host/port per plan. Plain `http` is accepted only for loopback
  targets — testing a dev server is legitimate, plaintext credentials across
  the network are not.
- The anonymous answer (`anon`, no credentials) is always measured.
- Up to 3 roles, 24 endpoints, 64 total requests, 4 minutes. One request at
  a time, redirects never followed (a redirect is a signal, not a path).

## Mutation discipline

- **The owner's mutating request is never replayed** — re-execution could
  double-apply the action. Instead the operator declares what the owner
  observed (`owner_observed.status`, plus `location` for form-style
  redirects) after performing the action once manually.
- At most 4 mutating endpoints per plan, each sent once per identity.
- A mutating row **stops at the first identity whose request was or may have
  been applied** — a lost answer, a server error, or a non-matching redirect
  all halt the row, because repeated mutations compound state damage.
- A redirect matching the owner-observed location (host, path, query) counts
  as acceptance; any other redirect reads as *maybe applied*.
- Logout routes and templates carrying credential-looking material in the URL
  query or body are never sent at all.

## What the output shows — and never shows

Every cell carries: endpoint id, role label, credential fingerprint
(`auth:<8 hex>` — distinguishes credential sets without exposing them),
class, status, byte size, reasons, and at most 20 changed top-level JSON
field **names**. Never a credential value, never a response body.

| Class | Meaning — a lead, not a verdict |
| --- | --- |
| `access_gap` | A non-owner identity received owner-equivalent content while anonymous was denied; the anonymous answer holds private-looking fields; or a mutation was accepted for a non-owner. Investigate first. |
| `denied` | 401/403/404/407/410, a redirect to a login page, or a 200 holding a password form. Access control appears to discriminate. |
| `public_identical` | The anonymous answer equals the owner's — the endpoint looks public. |
| `inconclusive` | Anything else, with reasons: different content, server errors, transport failures, expired sessions, or a public endpoint offering no discrimination signal. |

Every run appends one blind line to `state/authmatrix-runs.jsonl` (timestamp,
host, counts — no values, no bodies). A request without a response proves
nothing; transport failures are inconclusive, matching the proof system's
tri-state discipline.

## Limitations, honestly

- Body comparison is semantic for JSON (whitespace/key-order insensitive,
  big integers exact) and byte-exact otherwise. Dynamic content (timestamps,
  CSRF nonces) often reads as `inconclusive` — that is the honest answer.
- Denial heuristics (login redirects, password forms) are exactly that —
  heuristics. False positives land in `inconclusive`-adjacent reasoning, not
  in verdicts, because there are no verdicts.
- Session expiry is indistinguishable from access control: if the owner's
  baseline itself is denied, the whole endpoint is inconclusive — rotate the
  vault session and re-run.
