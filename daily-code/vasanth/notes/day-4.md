# Checkpoint

## Lab 7

### What's in payload and what's in context?

payload is the JSON object which we get from caller. it includes payload, auth token and other such details.
context is added by runtime. It holds data such as session id, headers and others.

### Point to the line in the starter's main.py where the token enters invocation state, and the line that gives AuthTokenHook the snake_case auth_token.

`async for event in stream_model_events(agent, parsed["user_message"], {"authToken": parsed["auth_token"]}):`

At line 47, parsed token enters the invocation state.

At line 45 `hooks=[AuthTokenHook(inject_snake_case=True)]` AuthTokenHook gives the snake_case auth_token.

### Why must the entrypoint be an async generator?

We are using streamable http transport - So we keep getting responses for thinking and output in chunks. We need to yield the thinking chunks as they come. So it is essential to keey the   
entrypoint async.

## Lab 8

### Why ARM64, and what does the failure look like if you forget?

Without ARM64, when I build from mac, it pulls from macos and cloud formation fails.

### Why does the script put a timestamp in the S3 key?

By adding timestamp, we make sure redeployment takes the latest build only everytime.

### Which permission lets the deployed runtime reach Sonnet 4.6, and in which account is each half of it set?

### Why does the write tool need a second call, and what stops the model confirming on the user's behalf?

We have added a confirmation layer for write tools. First call only confirms that we can write this. It returns preview and a confirmationToken. On second call, we need user to confirm us if can proceed with the save.
