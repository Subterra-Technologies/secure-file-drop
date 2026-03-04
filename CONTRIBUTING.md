# Contributing to Subterra Upload

Thanks for your interest in contributing!

## Getting Started

1. Fork the repository
2. Create a feature branch: `git checkout -b my-feature`
3. Make your changes
4. Test locally with `docker compose up` and `ADMIN_PASSWORD=test python3 admin/admin.py`
5. Commit and push your branch
6. Open a pull request

## Guidelines

- Keep changes focused — one feature or fix per PR
- Test token creation, upload flow, and admin dashboard before submitting
- Shell scripts must pass `shellcheck` without warnings
- Python code should work with Python 3.8+ with no external dependencies

## Reporting Bugs

Open an issue with:
- Steps to reproduce
- Expected vs actual behavior
- OS, Docker version, and browser (if relevant)

## Security Issues

Please report security vulnerabilities privately — see [SECURITY.md](SECURITY.md).
