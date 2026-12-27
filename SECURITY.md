# Security

The platform runs on synthetic data only. This page says how it protects itself, and what a deployment on real data
would still need.

## Reporting a vulnerability

Please open a private security advisory on the repository (Security tab, "Report a vulnerability") rather than a
public issue. Expect a reply within a week.

## What is in place

- **Authentication.** With `ICP_AUTH_SECRET` set (at least 32 bytes), the API accepts only signed bearer tokens (JWT,
  HS256) that name the issuer, audience, user and role and expire; identity headers are ignored. Without a secret,
  `icp serve` listens on this machine only, and the app itself refuses to start.
- **Authorisation.** Deny by default: a permission names the roles that hold it, and anything unlisted is refused.
  Responses are shaped by role, and the grey list never reaches a front-office user.
- **Audit.** Every decision and case action is appended to a hash chain. With `ICP_AUDIT_FILE` set, each event is
  flushed to disk before it is accepted, and the chain is verified when it is read back. A changed, missing or
  reordered event stops the server from starting.
- **Secrets.** Read from the environment only; `.env` files are ignored by git.
- **Supply chain.** Few dependencies, weekly Dependabot updates, and `bandit` and `pip-audit` on every push.

## What a deployment on real data would add

- **Single sign-on.** Tokens from the firm's identity provider, with roles from its directory, in place of a shared
  secret and `icp token`.
- **TLS** at a gateway or load balancer. The server speaks plain HTTP.
- **Storage.** The audit file holds confidential reasons, so restrict who can read it. One server process owns it. A
  hash chain shows tampering but does not prevent someone replacing the whole file: ship events to write-once storage.
- **Model endpoints.** If `ICP_LLM_BASE_URL` is set, prompts (clauses, alert evidence and publications) are sent to
  that endpoint, so it must be one the firm has approved.
