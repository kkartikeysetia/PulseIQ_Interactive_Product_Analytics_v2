# PulseIQ instrumentation and event tracking plan

This tracking plan describes the event contract used by the synthetic AI document assistant. In a production product, product, design and engineering should agree on these names and properties before instrumentation is released.

| Event | Trigger | Key properties | Product question |
|---|---|---|---|
| `user_signed_up` | Account creation succeeds | `source`, `plan`, `device` | Which channels bring new users? |
| `onboarding_completed` | User finishes initial setup | `duration_ms`, `onboarding_version` | Do users finish setup? |
| `prompt_suggestion_clicked` | User selects a suggested prompt | `prompt_category` | Are guided prompts discoverable/useful? |
| `document_uploaded` | Upload is accepted | `file_type`, `file_size_mb` | Can users start the document workflow? |
| `query_submitted` | User submits a question | `query_type`, `input_length` | Do users reach the core value action? |
| `answer_generated` | AI answer is returned | `model_family`, `success`, `duration_ms` | Is the AI experience reliable and responsive? |
| `citation_clicked` | User opens a source citation | `source_index`, `citation_type` | Do users inspect supporting evidence? |
| `feedback_submitted` | User submits in-app feedback | `feedback_score`, `feedback_channel` | How do users rate the experience? |
| `export_clicked` | User exports an answer/report | `format` | Is the result useful beyond the session? |
| `error_occurred` | A user-visible error occurs | `error_type`, `feature`, `app_version` | Where does the product fail? |

## Required common properties

- `event_id`: unique event identifier.
- `user_id`: pseudonymous, stable user identifier; never send secrets or direct personal data to analytics.
- `session_id`: session identifier.
- `event_timestamp`: consistent timestamp including timezone in production.
- `event_name`: exact taxonomy value.
- `feature`: feature group.
- `platform`: client/platform.
- `app_version`: deployed application version.

## Metric definitions

| Metric | Definition used by PulseIQ |
|---|---|
| New users | Distinct users with `user_signed_up` in the selected event window |
| Query-active users | Distinct users with `query_submitted` in the selected event window |
| 7-day activation | Mature sign-ups with a `query_submitted` event within seven days ÷ mature sign-ups |
| Feature reach | Distinct users with at least one event mapped to a feature |
| Events per user | Event count for a feature ÷ distinct users with that feature |
| Funnel conversion | Users reaching the current chronological stage ÷ users reaching the previous stage |
| 7-day activation | Mature user has a `query_submitted` event between signup and signup + 7 days |
| Weekly retention | Cohort users with a qualifying activity event in a given week ÷ cohort size |
| Average AI response time | Mean `duration_ms` for `answer_generated`, converted to seconds |
| Answer success rate | Successful `answer_generated` events ÷ all answer events |
| Error-event rate | `error_occurred` count ÷ all events in view |

## Governance checklist for a real implementation

- [ ] Event names and property types are version-controlled.
- [ ] Events are tested in staging before release.
- [ ] User identifiers are pseudonymous and access is role-based.
- [ ] Duplicate delivery and retry behaviour are documented.
- [ ] Event timestamps use a consistent timezone.
- [ ] Missing/late events and schema drift are monitored.
- [ ] Retention and deletion requirements are followed.
- [ ] Dashboard KPI definitions have an owner and last-reviewed date.
