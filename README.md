# Vera Context Assistant — magicpin AI Challenge

A deterministic, stateful merchant assistant using the four-context framework. FastAPI stores versioned category, merchant, trigger and customer contexts. A trigger-aware composer creates grounded messages, and the reply state machine delivers concrete drafts or checklists, recognizes automated replies and commitment, respects deferral, and stops on opt-out.

## Run
```bash
pip install -r requirements.txt
uvicorn bot:app --host 0.0.0.0 --port 8080 --workers 1
```
The five required endpoints are exposed under /v1, plus optional teardown. Interactive API documentation is at /docs. Set TEAM_NAME, TEAM_MEMBERS, CONTACT_EMAIL and SUBMITTED_AT via environment variables.

## Design decisions
- No external LLM calls: predictable latency, reproducibility and no paid model dependency.
- Uses category voice and language preferences, real merchant metrics and supplied offers, with YES/STOP or a relevant open-ended CTA.
- Handles context revisions, urgency, expiration, duplicate suppression, opt-out and matching customer consent (including consent updates during a conversation).
- Does not claim external bookings, payments or publishing.
- In-memory context storage requires a single continuously running worker; free hosting may sleep or restart.
- Placeholder trigger data limits personalization. Four of thirty canonical cases are withheld for missing consent or appointment details, rather than inventing facts. More detailed trigger data and authorized customer contexts would help.

## Verification
The local test suite using the supplied dataset passed 17 integration tests after the v1.1.0 changes. The original challenge dataset and local submission artifacts are kept outside this public deployment repository. Official magicpin LLM scoring is not yet verified.
