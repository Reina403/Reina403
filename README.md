<picture>
  <source media="(max-width: 700px)" srcset="./assets/cover-mobile.svg">
  <img src="./assets/cover.svg" width="100%" alt="Reina403, backend developer. Chat bots, queues and command-line tools.">
</picture>

My kind of bug report is **“I clicked once. Why did the bot reply twice?”** I like following an event from the first API call to the last log line. The best part is finding the tiny detail that explains the whole thing.

<picture>
  <source media="(max-width: 700px)" srcset="./assets/workbench-mobile.svg">
  <img src="./assets/workbench.svg" width="100%" alt="My workbench. Node.js for event-driven APIs and real-time bots. Python for log analysis and automation. Go for network services and concurrent workers. Rust for memory-safe parsers and command-line tools.">
</picture>

<details>
<summary><strong>From my notebook</strong> · One click, two replies</summary>

A bot posts its reply, then the worker restarts before it can acknowledge the job. The queue delivers the same event again. Both deliveries make sense. The second reply is the surprise.

I’d log the **event ID** and **attempt number** together. Two attempts with the same ID would tell me where to look. If the messaging API supports idempotency keys, I’d reuse that event ID on both sends and test what happens when the acknowledgement goes missing.

</details>

<picture>
  <source media="(max-width: 700px)" srcset="./assets/field-notes-mobile.svg">
  <img src="./assets/field-notes.svg" width="100%" alt="Field notes on dark-web privacy, exploit postmortems, and platform rules. What can a timestamp reveal about an anonymous user? Which assumption did a security patch change? When does a valid API request cross a line in the terms of use?">
</picture>

<!-- profile-stats:start -->
<picture>
  <source media="(max-width: 700px)" srcset="./assets/stats-mobile.svg">
  <img src="./assets/stats.svg" width="100%" alt="Reina403 recorded 4 contributions from Dec 5, 2026 to Jan 1, 2027. 1 public repository, 0 stars received and 0 followers. Joined November 2026.">
</picture>
<!-- profile-stats:end -->
