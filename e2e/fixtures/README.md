# Test fixtures

Rules for anything in this folder:

- **Synthetic or explicitly consented audio only.** Never real customer, patient, client, or employee recordings, and never anything you would not want in a public repository.
- Keep files small (a few seconds, under 1 MB each). Large media does not belong in git.
- Every audio file has a sibling `<name>.expected.json` with the known transcript or the facts tests may assert (duration, language, speakers).
- Include the cases that break things: very short, silent, noisy, two speakers, wrong extension, corrupt header, and over the size limit.
- Record in the table below how each file was produced and its licence or consent status.

| File | Description | Source / consent |
|---|---|---|
| `no-picture.mp4` | 12 seconds of hum with a test picture in MPEG-4 Part 2, which Chromium cannot show | Made with FFmpeg (`testsrc` and `sine`), no rights involved |
