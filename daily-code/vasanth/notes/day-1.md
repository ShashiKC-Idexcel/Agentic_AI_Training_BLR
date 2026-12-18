# Checkpoint

## Lab 1

### Draw the call: your laptop -> STS -> role in which account -> Bedrock. Which credentials are used at each arrow?

### What did your prediction in step 2 get right or wrong?

### Why does the deployed agent need the role too, even though you could log in to the Bedrock account directly with SSO?

## Lab 2

### Where does Strands get each tool's name, description and input schema? From the @tool function.

Function name is the tool name.
Description is the docstring added to the function.
Input Schema is from arguments or parameter of the function.

### What happened in experiment 4, and why?

### Walk through the agent loop for question 1.

Caller sends a question to the model.
Model analyses and tells the agent to run a tool.
Strands will run the tool as model instructed and invokes model with response data.
Model asks for another tools response if required or sends back the response

This is the agent loop.
