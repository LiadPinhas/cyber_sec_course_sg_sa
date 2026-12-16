# Login Summary Agent

## Agent Name

**Login Summary Agent**, registered in AG2 and shown in Chainlit as `login_summary_agent`.

## Agent Purpose

The agent reports login statistics for a small, fixed **synthetic** sample of
12 login attempts. Every attempt belongs to one of three services (VPN, email
or portal) and has one outcome (success or failure).

**Questions it handles**

- How many attempts, successes and failures a service had, and its failure rate.
- The same statistics for the whole sample, when the user explicitly asks for
  all services.
- Follow-up questions about a result it has just given, such as what the
  failure rate was divided by.

**How it should behave** (this is what `SYSTEM_PROMPT` in `app.py` instructs):

- A statistic always needs a scope. If the user does not name a service or
  "all", the agent asks which scope is meant and does not call the tool.
- If the user names a service, the agent calls `summarize_logins` with that
  name, even when the name is not supported, so that the tool does the
  validation. On an error it explains the problem and lists the valid choices.
- The tool does the counting; the agent only explains the returned numbers in
  English and always states which scope they describe.

**What it cannot conclude.** The rows record attempts, not people. The sample
cannot tell why an attempt failed, how many distinct users were involved, or
whether there is any real-world security risk.

### Synthetic data

`LOGIN_ATTEMPTS` in `app.py` holds the 12 rows. Grouped by service:

| Service | Attempts | Successes | Failures |
| --- | --- | --- | --- |
| vpn | 5 | 3 | 2 |
| email | 4 | 3 | 1 |
| portal | 3 | 3 | 0 |
| **all** | **12** | **9** | **3** |

## Agent Tools

### `summarize_logins(service: str) -> dict`

**Purpose.** Select the login attempts for one scope and count them. The
function is read-only: it works on the fixed in-memory tuple, writes nothing
and makes no network calls.

**Expected input.** `service` is one of `vpn`, `email`, `portal` or `all`.
Leading and trailing spaces are removed and letter case is ignored, so `VPN`
and ` Email ` are accepted.

**Returned output (valid scope).**

| Field | Meaning |
| --- | --- |
| `ok` | `true` when the scope was accepted. |
| `scope` | The normalised scope that was counted. |
| `total_attempts` | Rows in the scope (successes and failures). |
| `successful_attempts` | Rows in the scope with outcome `success`. |
| `failed_attempts` | Rows in the scope with outcome `failure`. |
| `failure_rate_pct` | `failed_attempts / total_attempts × 100`, rounded to two decimals. The denominator is the selected scope only, not the whole sample. |

If a valid scope had no rows the rate would be `null` instead of a division by
zero. With the current data every service has attempts, so this case is a
safeguard only.

**Returned output (invalid input).** Any other value, including an empty
string, returns `ok: false`, `error: "invalid_service"` and the list
`supported_services`. No counts are returned in that case.

## Example Interaction

**Test setup.** The dialogues below were recorded from the running Chainlit
application (AG2 agent) with a local **Qwen3 1.7B** model served through an
OpenAI-compatible endpoint. The user prompts, tool arguments, tool outputs and
agent replies are copied from the run; the tool outputs are shown as formatted
JSON. Text after each exchange is our own check.

### Main conversation (one chat, three turns)

#### Turn 1 – VPN summary (valid request)

**User**

> Summarize VPN logins. Include the total, successes, failures, and failure rate.

**Tool step:** `summarize_logins({"service": "VPN"})`

```json
{
  "ok": true,
  "scope": "vpn",
  "total_attempts": 5,
  "successful_attempts": 3,
  "failed_attempts": 2,
  "failure_rate_pct": 40.0
}
```

**Agent**

> For the VPN service, the summary is as follows:
>
> - **Total login attempts**: 5
> - **Successful login attempts**: 3
> - **Failed login attempts**: 2
> - **Failure rate**: 40.0%
>
> The failure rate is calculated based on the total number of recorded attempts in the VPN scope. If no attempts were recorded, the failure rate would be undefined.

**Check:** correct. All four numbers are copied from the tool output, and
2 ÷ 5 = 40%. The tool received `VPN` in capitals and normalised it to `vpn`.

#### Turn 2 – What is the 40% based on? (clarification)

**User**

> Does that 40% use all sample records as the denominator, or only VPN attempts?

No tool step appeared for this turn; the agent answered from the previous result.

**Agent**

> The failure rate for the VPN service is calculated using **all recorded attempts in the VPN scope** as the denominator. This ensures the failure rate reflects the proportion of failed attempts relative to all attempts in that specific service.

**Check:** correct. The denominator is the 5 VPN attempts, not all 12 rows,
which matches how the tool computes the rate.

#### Turn 3 – All services (additional evidence)

**User**

> Use the tool for all services combined. What are the total attempts, failures, and failure rate?

**Tool step:** `summarize_logins({"service": "all"})`

```json
{
  "ok": true,
  "scope": "all",
  "total_attempts": 12,
  "successful_attempts": 9,
  "failed_attempts": 3,
  "failure_rate_pct": 25.0
}
```

**Agent**

> For all services combined, the summary is as follows:
>
> - **Total login attempts**: 12
> - **Successful login attempts**: 9
> - **Failed login attempts**: 3
> - **Failure rate**: 25.0%
>
> The failure rate is calculated based on the total number of recorded attempts in the "all" scope. If no attempts were recorded, the failure rate would be undefined.

**Check:** correct. The agent made a new tool call instead of reusing the VPN
numbers; 3 ÷ 12 = 25%. The whole sample has a lower failure rate than VPN alone.

### Independent tests (each in a new chat)

#### Unsupported service (invalid input)

**User**

> Summarize SSH logins in the synthetic sample.

**Tool step:** `summarize_logins({"service": "SSH"})`

```json
{
  "ok": false,
  "error": "invalid_service",
  "supported_services": [
    "vpn",
    "email",
    "portal",
    "all"
  ]
}
```

**Agent**

> The service "SSH" is not a supported service. The supported services are: VPN, email, portal, or all. Please specify one of these options.

**Check:** correct. The name was passed to the tool for validation, the agent
reported the error with the valid choices, and it gave no invented numbers.

#### Different service (alternative input)

**User**

> How many login attempts failed for email?

**Tool step:** `summarize_logins({"service": "email"})`

```json
{
  "ok": true,
  "scope": "email",
  "total_attempts": 4,
  "successful_attempts": 3,
  "failed_attempts": 1,
  "failure_rate_pct": 25.0
}
```

**Agent**

> There were 1 failed login attempt for the email service out of 4 total attempts. The failure rate is 25%.

**Check:** correct. Both the tool output and the answer changed with the new
service: 1 failure out of 4 email attempts. (The grammar "There were 1" is the
model's own wording.)

#### No scope given (missing input)

**User**

> What was the failure rate?

No tool step appeared.

**Agent**

> Please specify the scope (VPN, email, portal, or all services) you are interested in. I will then provide the failure rate for that specific scope.

**Check:** correct. In a fresh chat there is no earlier service to refer to,
and the agent requested one rather than picking a scope itself.

### Supplementary Meta-AI reflection

| Dimension | What we did and observed |
| --- | --- |
| **Verification** | We compared the Turn 1 answer with its tool step. Total 5, successes 3, failures 2 and rate 40.0% are identical in both, and the rate agrees with a manual calculation (2 ÷ 5). |
| **Challenge** | The tool-based answers contained no number that the tool did not return. One weakness did appear during development: in an earlier run, the fresh-chat prompt "What was the failure rate?" was answered with whole-sample figures although no scope had been given. We did not accept that scope as confirmed, made the scope rule in the system prompt explicit ("never treat a missing service as all"), restarted the app and sent the same question again. This time the agent asked for the scope (see the test above). |
| **Evidence seeking** | Instead of relying on the VPN result only, we asked for a new tool call over all services (Turn 3). It returned 12 attempts, 3 failures and a 25.0% rate. |
| **Clarification** | *Original answer:* "Failure rate: 40.0%". *Our question:* does the 40% divide by all sample records or only by VPN attempts? *Reply:* the denominator is all recorded attempts in the VPN scope. *Resolved:* yes; this matches the tool's calculation (5 VPN attempts). |
| **Justification** | We accept the reported counts and rates because each one appears in a visible tool step and the arithmetic checks out. We qualify them as facts about this synthetic sample only. The clarification reply came from the LLM, not from a tool, but it agrees with the tool's code. |
| **Reflection / calibration** | We rely on an answer more when we can see, in the expanded step, which scope went into the tool and which counts came out. The earlier unscoped answer showed that a plausible number is not enough: the scope must be checked too. The data still cannot explain why a login failed, how many different people made the attempts, or how risky the real environment is, and model wording and tool choice may vary between runs. |

### Reference agent baseline

Before replacing the course agent, we ran its three suggested prompts.

#### List datasets

**User**

> What datasets are available?

**Tool step:** `list_datasets({})`

```json
{
  "datasets": [
    {
      "name": "customers",
      "num_records": 2,
      "num_fields": 3,
      "field_names": [
        "id",
        "name",
        "country"
      ]
    },
    {
      "name": "orders",
      "num_records": 3,
      "num_fields": 4,
      "field_names": [
        "order_id",
        "customer_id",
        "amount",
        "currency"
      ]
    }
  ]
}
```

**Agent**

> The available datasets are:
>
> 1. **customers**: Contains 2 records with 3 fields: `id`, `name`, and `country`.
> 2. **orders**: Contains 3 records with 4 fields: `order_id`, `customer_id`, `amount`, and `currency`.

**Check:** both datasets, their record counts and their field names match the tool output.

#### Describe the orders dataset

**User**

> Describe the orders dataset.

**Tool step:** `describe_dataset({"dataset_name": "orders"})`

```json
{
  "ok": true,
  "dataset": "orders",
  "num_records": 3,
  "num_fields": 4,
  "field_names": [
    "order_id",
    "customer_id",
    "amount",
    "currency"
  ],
  "example_row": {
    "order_id": 100,
    "customer_id": 1,
    "amount": 120.5,
    "currency": "USD"
  }
}
```

**Agent**

> The `orders` dataset contains information about orders made by customers. It has the following structure:
>
> - **Number of records**: 3
> - **Number of fields**: 4
> - **Fields**: `order_id`, `customer_id`, `amount`, `currency`
> - **Example row**:
>   - `order_id`: 100
>   - `customer_id`: 1
>   - `amount`: 120.5
>   - `currency`: USD
>
> This dataset shows the details of each order, including the order ID, customer ID, amount, and currency used.

**Check:** 3 records, 4 fields and every value of the example row match the tool output.

#### Show the customers dataset

**User**

> Show the full content of the customers dataset.

**Tool step:** `show_data({"dataset_name": "customers"})`

```json
{
  "ok": true,
  "dataset": "customers",
  "raw_data": [
    {
      "id": 1,
      "name": "Alice",
      "country": "US"
    },
    {
      "id": 2,
      "name": "Bob",
      "country": "UK"
    }
  ]
}
```

**Agent**

> Here is the full content of the `customers` dataset:
>
> ```
> [
>   {
>     "id": 1,
>     "name": "Alice",
>     "country": "US"
>   },
>   {
>     "id": 2,
>     "name": "Bob",
>     "country": "UK"
>   }
> ]
> ```

**Check:** both synthetic customer records are reproduced exactly.

### How to run

From the course repository, in `labs/lab3 LLM Agent`:

1. Create a `.env` file containing `API_KEY=...` (never commit it).
2. In `compose.yml`, check that `API_BASE_URL` and `MODEL` point to a provider
   and model that support function calling.
3. Copy this `app.py` and `README.md` into `app/agent/`.
4. Build and start:

```bash
docker build -t cybersec-agent-chainlit-lab3 .
docker compose up
```

5. Open http://localhost:8000, start a new chat for every independent test,
   and expand each tool step to see its input and output.

Stop with Ctrl+C and then `docker compose down`. The model's wording and its
choice to call the tool can differ from run to run.
