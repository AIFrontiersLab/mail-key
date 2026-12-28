---
name: agent-messaging-01-duplicate
description: Deliver a task message with a duplicate check.
---

# Deliver a task message with a duplicate check

Check the request ID against the durable receipt index. On failure, return the prior receipt. Run `python3 demo.py sample.json`.
