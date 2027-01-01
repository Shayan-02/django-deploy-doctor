# Security policy

Django Deploy Doctor 0.x is an alpha and should not be relied on as the only
security control. Use native Django checks and a deployment review.

Report ordinary bugs with a synthetic reproduction. For a sensitive vulnerability,
use GitHub's private vulnerability reporting if enabled on the repository; otherwise
request a private reporting channel in an issue without publishing the details.
Never paste live secrets, tokens, private URLs, production settings, or customer data.

Static scanning deliberately avoids importing target modules. Runtime mode executes
trusted project code and is not sandboxed. Do not enable it for untrusted projects.

Static reads are restricted to bounded project-local regular files and reject
symlink escapes, cyclic links and special files. Scan a stable checkout: this
is not an OS sandbox against concurrent changes to the filesystem.
The composite Action uses Python isolated mode and restricts project/report
paths to the workspace. Use an Action source you trust (pin its commit SHA)
and read-only workflow permissions. Do not expose production credentials to a
workflow inspecting an untrusted pull request.
