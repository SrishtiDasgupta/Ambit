# Provider retry policy for the next controller freeze

The controller for trial h-v4-lammps-32 ended with three HTTP 429 responses. Its two recorded waits were 2.8 and 5.8 seconds. Hermes already implements jittered exponential backoff and interprets provider wait hints. The campaign proxy previously forwarded only the content type and body, so the trial cannot establish whether the upstream service supplied a Retry-After header.

The revised Option B profile permits eight attempts per model request under the existing trial deadline. Hermes also uses this attempt budget for other errors it classifies as retryable. The proxy now forwards Retry-After on HTTP 429 and the wire journal records it. Hermes applies its installed wait limits. Without a hint it uses a two-second exponential base, capped at sixty seconds before jitter. The controller checks the effective attempt limit at startup and records it in the loop policy.

The pinned runtime completed a synthetic conversation after three consecutive refusals and a successful fourth response. All three waits exceeded the two-second provider hint. The Unix-socket regression separately checks that the hint reaches the HTTP client and the journal. This is a prospective source change awaiting a controller freeze and deployment. [Hermes control result](control.json)
