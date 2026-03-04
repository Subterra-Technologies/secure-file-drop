# Security Policy

## Supported Versions

Only the latest release is supported with security updates.

## Reporting a Vulnerability

If you discover a security vulnerability, please report it responsibly:

1. **Do not** open a public issue
2. Use [GitHub's private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability) on this repository, or email the maintainers directly with a description of the vulnerability, steps to reproduce, and potential impact
3. Allow reasonable time for a fix before public disclosure

We aim to acknowledge reports within 48 hours and provide a fix or mitigation within 7 days for critical issues.

## Security Considerations

- The admin dashboard should always be run with `ADMIN_PASSWORD` set in production
- The admin dashboard binds to `127.0.0.1` by default — do not expose it to the internet without additional authentication
- Keep your `CLOUDFLARE_TUNNEL_TOKEN` secret — it grants access to your tunnel
- Upload tokens are single-use and time-limited by design
- The `.env` file contains secrets and is git-ignored — never commit it
