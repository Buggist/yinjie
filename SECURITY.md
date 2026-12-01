# Security Policy

## Supported versions

The latest released version receives security fixes. Older versions should be
updated before processing untrusted audio.

## Reporting a vulnerability

Please use GitHub's **Security → Report a vulnerability** feature for the
repository. If that is unavailable, email the maintainer directly at
**poropie@foxmail.com**. Do not open a public issue containing exploit details,
private audio, credentials or personal data.

Include, where possible:

- Yinjie version and Windows version;
- a minimal description of the issue and expected impact;
- reproduction steps using a synthetic or non-sensitive audio file;
- relevant logs with personal paths removed.

There is no guaranteed response time; this is a community-maintained project.

## Security model

Yinjie is a local desktop application. It does not provide a network service and
does not upload files. Audio is passed to an FFmpeg subprocess chosen by the user,
so hostile or malformed media may expose bugs in FFmpeg or its codec libraries.
Yinjie verifies that the located FFmpeg exposes the `rubberband` filter before
using it, but it cannot certify the build itself.

Recommended precautions:

- Keep Windows and Yinjie updated.
- Do not process files from untrusted sources in a privileged context.
- Keep FFmpeg and Qt updated when their security advisories affect this project.
- Treat converted output as untrusted until it has been inspected.

Never include access tokens, signing keys or real private recordings in bug
reports or test fixtures.
