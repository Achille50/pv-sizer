# Security policy

Solvion is a preliminary-sizing tool designed for local use. If you find a security problem,
please report it privately through GitHub: open the repository's **Security** tab and choose
**Report a vulnerability**. Please do not open a public issue for security problems.

Reports are read on a best-effort basis, as this is a single-author project.

## Scope

- The web application, the report and export generation, and the place search.
- Not in scope: the public services the application contacts (PVGIS, NASA POWER, OpenStreetMap)
  and the third-party components listed in `THIRD_PARTY_NOTICES.md`. Please report problems in
  those to their own maintainers.

## Notes for anyone hosting the application

The application has no accounts, no authentication and no server-side storage of projects. Before
hosting it publicly, add HTTPS, rate limiting, a dedicated geocoding and tile provider, and secure
cookie settings. See the security notes in `README.md`.
