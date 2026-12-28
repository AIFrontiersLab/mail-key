# Mail Key

A triage agent asks a specialist to check a freezer probe. The inbox accepts the task, but the reply never reaches triage. Should triage send it again? Yes, with the **same request ID**. The inbox can look up the original receipt and return it without putting another calibration job on the specialist's list.

This foundation lesson, `agent-messaging-01-duplicate`, follows `agent-messaging-01-required-input`. You will use the request ID to answer one question before delivery. Has this inbox already accepted that request? By the end you should be able to explain why an empty work queue cannot answer that question, demonstrate recovery after a lost reply, and distinguish a duplicate from a malformed submission.

Everything runs locally with Python 3.9 or later and the standard library, including SQLite. The agents are roles you play through a command line. All sample work and receipts are synthetic. No service, account, network connection, or package installation is needed.

## Contents

- [Original demo](#original-demo) covers the supplied decision and its limits.
- [Architecture](#architecture) follows a message through the durable extension.
- [Worked examples](#worked-examples) walk through a shift at the shared inbox.
- [Provenance](#provenance) explains the evidence left by each operation.
- [Failure modes](#failure-modes) and [Troubleshooting](#troubleshooting) cover recovery.
- [Tests](#tests) and [Tradeoffs](#tradeoffs) explore the guarantees.
- [Exercises with solutions](#exercises-with-solutions) give you practice predicting outcomes.

## Original demo

Run the commands in this guide from the project root. The `-B` flag keeps Python from writing bytecode caches. Start with the supplied exercise in [SKILL.md](SKILL.md).

```sh
python3 -B demo.py sample.json
```

Exact output, also stored in [expected.json](expected.json):

```json
[
  {
    "decision": "allow",
    "next": "deliver a task message"
  },
  {
    "decision": "block",
    "next": "return the prior receipt"
  },
  {
    "decision": "block",
    "next": "return the prior receipt"
  }
]
```

Read [sample.json](sample.json) beside [policy.json](policy.json). In order, the requests contain an unseen ID, the known ID `req-1`, and no ID. The duplicate guard tests whether the ID is present and absent from the known list. The field name `new_request` describes the decision. The caller supplies `request_id` and has no authority to declare itself new.

Run the command twice and the first item still passes. [demo.py](demo.py) records permission in its output and leaves the policy unchanged. Its two blocked cases share a recovery instruction. Only one gives you a key to look up. The extension makes this distinction explicit by rejecting a missing ID and returning an actual receipt for a recognized one.

## Architecture

The [starter diagram](architecture.mmd) shows the decision alone. This diagram follows the extension through commit.

```mermaid
flowchart TD
    A[Triage JSON] --> B[Parse envelope and validate ID]
    B --> C{Receipt indexed in SQLite?}
    C -->|Yes| D[Read prior receipt and compare supplied text]
    C -->|No| E[Validate new task]
    E --> F[Insert receipt and pending task]
    D --> G[Append event]
    F --> G
    G --> H[Commit then print result]
    F -. visible after commit .-> I[Specialist inbox]
    I --> J[Complete task and log event]
    J --> K[Receipt stays indexed]
    K -. later retry .-> C
```

[The CLI](mailkey/__main__.py) reads one UTF-8 JSON object per delivery. [Input checks](mailkey/inputs.py) reject repeated keys and unexpected fields. Use an ID of 1 to 64 ASCII letters, digits, underscores or hyphens, beginning with a letter or digit. IDs are case sensitive. For a new ID, include a printable task string of at most 500 characters containing some nonblank text. Spaces are preserved. A recognized ID alone suffices for recovery.

[The store](mailkey/store.py) opens a SQLite transaction with `BEGIN IMMEDIATE` before checking the index. This reserves the writer position while [the service](mailkey/service.py) makes its decision. If two processes arrive together, the second waits for the first to finish or encounters a lock timeout. After a successful first commit the second sees the receipt. The [schema](mailkey/schema.sql) also enforces unique request IDs in both the receipt and task tables.

A fresh database imports the synthetic mapping in [prior.json](fixtures/prior.json) for the starter's known request. Its receipt is `archive-17`. There is no archived task body or pending job. Each session checks the mapping against the policy and existing receipts. Local deliveries accumulate in the database without editing either input file.

## Worked examples

Choose a fresh path for this walkthrough. In a POSIX shell, run the following once and keep the same shell open. The variable holds the path across separate Python processes.

```sh
lab=$(mktemp -d)
db="$lab/inbox.sqlite"
```

### 1. Deliver the calibration request

Triage assigns `req-2` to the probe check. Inspect [calibration.json](fixtures/calibration.json) to see the complete envelope.

```sh
python3 -B -m mailkey --db "$db" deliver fixtures/calibration.json
```

```json
{"action": "delivered", "receipt": "local-req-2", "request_id": "req-2"}
```

The result appears after commit. Imagine that the terminal closed before triage could read it. Triage still knows the ID it assigned before sending. That is enough to recover.

### 2. Retry after the lost reply

```sh
python3 -B -m mailkey --db "$db" deliver fixtures/retry.json
```

```json
{"action": "replayed", "receipt": "local-req-2", "request_id": "req-2"}
```

The action describes this attempt. The receipt identifies the original acceptance. Sending the full calibration envelope again gives the same replay result. If the first attempt never committed, the ID-only retry would lack the task needed for delivery. In that case resend the original envelope with its original ID.

### 3. Detect accidental reuse

Another operator tries to use the same ID for a replacement job. Run both commands in order.

```sh
python3 -B -m mailkey --db "$db" deliver fixtures/reused.json
python3 -B -m mailkey --db "$db" inbox
```

```text
{"action": "conflict", "receipt": "local-req-2", "request_id": "req-2"}
[{"receipt": "local-req-2", "request_id": "req-2", "source": "calibration.json", "task": "Check the freezer probe against the reference reading."}]
```

The specialist still sees one probe check. The changed text cannot overwrite the first task. Treat the conflict as a reason to investigate what triage intended before assigning any new ID. For archived receipts the service lacks text to compare, so it reports a replay even when the sender includes a task.

### 4. Complete the work and retry again

```sh
python3 -B -m mailkey --db "$db" complete req-2
python3 -B -m mailkey --db "$db" deliver fixtures/retry.json
python3 -B -m mailkey --db "$db" inbox
```

```text
{"action": "completed", "request_id": "req-2"}
{"action": "replayed", "receipt": "local-req-2", "request_id": "req-2"}
[]
```

Completion timestamps the task and removes it from the pending view. The receipt outlives the work. If the duplicate guard searched only pending tasks, a delayed retry could send the specialist back to a freezer already checked.

### 5. Handle missing evidence

```sh
python3 -B -m mailkey --db "$db" deliver fixtures/missing.json
```

Exact standard error with exit status 2:

```text
error: invalid or missing request_id
```

There is no receipt to return without a lookup key. Recover the ID from the original assignment. Guessing an ID could either suppress legitimate work or create a second job.

## Provenance

```sh
python3 -B -m mailkey --db "$db" history
```

History prints a JSON array in event sequence order. Each row contains a sequence number, UTC recording time, actor, action, request ID, receipt and source. Times depend on your run. Following the commands exactly gives the actions `imported`, `delivered`, `replayed`, `conflict`, `completed`, and `replayed`. The rejected envelope contributes no event. Sequence numbers break ties when multiple events occur within a second.

The inbox shows the first source filename. History separately records each retry filename, so you can trace a conflict to `reused.json` while retaining `calibration.json` as the origin. Completion records the specialist role and `cli` source. The archive timestamp marks local import. The original acceptance time is unknown. Filenames can coincide across directories and roles are assigned by command. This evidence helps reproduce a classroom run but cannot authenticate a sender.

## Failure modes

| Condition | Observable result | Recovery |
| --- | --- | --- |
| Known ID with different local text | Status 0, conflict and prior receipt | Review the original assignment |
| Invalid JSON, envelope or new task | Status 2, diagnostic on standard error | Correct the input before resubmission |
| Unknown or already completed task | Status 2, no pending task | Check history for the ID |
| Missing file or inaccessible directory | Status 1, storage error | Verify paths and permissions |
| Busy or damaged database | Status 1, storage error | Preserve the file and investigate before retrying |
| Failure while recording an event | Transaction rolls back | Restore storage availability and resend the same envelope |

A successful command exits with status 0. Automation should also inspect the action because a successful lookup can report a conflict. A receipt proves acceptance only. Check history to establish whether a specialist marked the work complete.

## Troubleshooting

**I expected a replay and got a delivery.** Check that both processes used the same database path and identical ID spelling. SQLite creates a database when the file is absent. Even an inbox inspection can initialize a new file. Print the shell variable with `printf '%s\n' "$db"` and compare it across terminals.

**The database is locked.** Close any interactive SQLite transaction holding the writer position. The connection waits up to five seconds for a busy lock. Retry with the same ID once the competing transaction finishes.

**The demo accepts my file but the extension rejects it.** The starter consumes an array of decisions. The delivery command accepts one object. Use the fixtures directory for delivery and keep the supplied array for the demo. Run `python3 -B -m mailkey --help` to check argument order.

## Tests

```sh
python3 -B -m unittest -v
```

The suite includes the starter policy test. [Delivery tests](tests/test_delivery.py) launch separate CLI processes against temporary databases, including four competing submissions for one ID. [Failure tests](tests/test_failures.py) install a temporary database trigger that aborts event insertion after the receipt and task writes. They verify that neither write survives and that a later attempt succeeds. The [test helper](tests/helper.py) isolates each database from your walkthrough.

## Tradeoffs

One local file makes the check and delivery atomic because the inbox itself lives in SQLite. All commands reserve a writer position, including inspections that may initialize the archive. This simplifies startup at the cost of concurrency. A busy deployment could separate initialization from read transactions.

The project retains completed tasks and receipts indefinitely. Deleting old receipts would allow late duplicates. Deterministic receipt labels make the examples repeatable and can repeat across independent databases. They carry no authority outside their inbox. Two specialists can also read the same pending task before either completes it. Preventing duplicate physical work would require a separate claiming protocol.

## Exercises with solutions

1. **Predict the next shift.** After step 5, deliver `fixtures/followup.json` and inspect the inbox. Which request appears?

   **Solution.** Only `req-3` appears. The log review has a distinct ID and the completed calibration remains hidden. Try these commands.

   ```sh
   python3 -B -m mailkey --db "$db" deliver fixtures/followup.json
   python3 -B -m mailkey --db "$db" inbox
   ```

   ```text
   {"action": "delivered", "receipt": "local-req-3", "request_id": "req-3"}
   [{"receipt": "local-req-3", "request_id": "req-3", "source": "followup.json", "task": "Review the overnight temperature log."}]
   ```

2. **Test the archive.** Write a temporary object containing only `req-1`. Can a specialist complete it?

   **Solution.** Delivery returns the imported receipt. Completion fails because import created no task.

   ```sh
   printf '%s\n' '{"request_id":"req-1"}' > "$lab/old.json"
   python3 -B -m mailkey --db "$db" deliver "$lab/old.json"
   python3 -B -m mailkey --db "$db" complete req-1
   ```

   ```text
   {"action": "replayed", "receipt": "archive-17", "request_id": "req-1"}
   error: no pending task for req-1
   ```

3. **Find the crash boundary.** What happens if the process stops immediately before commit? What changes immediately after commit?

   **Solution.** Before commit, SQLite discards the unfinished transaction during rollback or recovery. A full retry can deliver the task. After commit, even a lost reply leaves a durable receipt. The same retry returns that receipt and adds only a replay event.
