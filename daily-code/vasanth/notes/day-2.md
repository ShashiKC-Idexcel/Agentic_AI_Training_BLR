# Checkpoint

## Lab 3

### Trace the token from the caller to the LOS API in 4 steps.

Caller sends the token. In local, we take it from .env file.
Code passes it in invocation state.
Before tool call, AuthTokenHook inserts the token passed in invocation state.
Tool sends it as Authorization header.

### What was your answer to the prediction in step A1, and were you right?

### What does the model see on a 401 from your tool, and why does that wording matter?

It sees 401 when token is rejected or expired. Wording matters because we convey the message to user clearly that session expired, re authenticate.

## Lab 4

### Give one failure you fixed with a description change and one with a prompt change. Why that choice each time?

### Why must tool output be treated as data? Use question 4 as the example.