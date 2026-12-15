# Verify the delivered c07s ZIP locally

Build `e2ff8610f7ae7a05cd8df418d4fe26fcaa8c7ca2` · QA tooling branch
`nord/c07s-qa-repro`. Use the private original ZIP obtained through the approved
channel. Do not unpack and repackage it. Only these files from this branch are
needed side by side: `repro.py`, `browser.py`, and byte-exact `manifest.json`.
No Git history, source registrations, additional motion data or build step.

Use an approved isolated Linux environment with Python 3.10+, Playwright for
Python and /usr/bin/chromium. The existing harness uses headless SwiftShader
and --no-sandbox. Use only in an environment where this is permitted.
Allow temporary local storage and loopback on an ephemeral port. No network
downloads are required with dependencies installed.

From the repository root with ZIP set to the private file path:

```sh
python c07s/repro.py "$ZIP" > report.json
```

If using only those three files, run `python repro.py "$ZIP" > report.json`
in their directory. Check the exit status before reading the report.
Keep stderr and any temporary files local. Do not commit report.json.

* The wrapper verifies the manifest SHA-256
  `797af5b24fbc2a721998a72946dedf3d27822133eebc33c97f35683d3cd4544f`
  and ZIP SHA-256
  `4ed958ad87af63d93f3b952bd9983042b554972ccf9127e204ef995b795ccc35`
  before extraction. It invokes browser.py on a temporary copy of the verified
  bytes with --exact-only. This mode skips the old altered-hold negative copy.
* The existing index.html is tried directly, with localhost fallback.
  Play runs once on the native clock. Then Play runs with controlled animation
  timestamps. The 26 samples come from getCtReplayState during this second run.
  They are not native frame timings. Software rendering may take several minutes.
* Output includes depth in mm, hold membership, exact matrix equality to bottom
  and standing, and bilateral equality of all 30 forefoot-driven transforms to
  standing. At sampled keys and throughout the sampled hold, upperMatchesKey
  compares both humeri, both capitates and five lumbar world transforms to
  the ZIP's own key matrices. Intermediate samples omit this field. This checks
  playback fidelity only. Absolute LP landmarks require the separate source
  registration audit. No matrices or mesh data are emitted in report.json.
* Any failure exits nonzero. A wrong-input control can be run without the ZIP
  using `python c07s/repro.py c07s/manifest.json`. Expect SHA-256 mismatch,
  nonzero exit and no JSON on stdout before Chromium starts.

These are reproducibility checks. Independent QA and trainer review remain open.
