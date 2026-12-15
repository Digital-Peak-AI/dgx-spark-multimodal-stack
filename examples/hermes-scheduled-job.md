# A local Hermes scheduled job

[Hermes integration](../docs/HERMES-INTEGRATION.md) · [Configuration](../configs/hermes/config.yaml.example) · [Reported evidence](../PROVENANCE.md#hermes-v2-evidence)

This synthetic job summarizes available memory and root disk space. It starts paused and delivers locally. Digital Peak's 77 job definitions, prompts and delivery destinations remain private. The target of 200 jobs describes scheduler design capacity. The record below covers one example.

## How scheduling works

Hermes v0.21.7 runs the scheduler inside the gateway. It stores the schedule, model route, delivery destination, state, optional script and completion and error counters in the profile's private `cron/jobs.json`. A script can supply data to the model before it writes the response. The reported script timeout default was 120 seconds.

The example used a separate `HERMES_HOME`. The profile's `scripts/healthcheck.sh` was executable and contained the following commands.

```bash
#!/usr/bin/env bash
uptime -p
free -h | awk '/^Mem:/{print "mem available: "$7}'
df -h / | awk 'NR==2{print "root disk free: "$4}'
```

## Job definition

The following command records how the operator created the job. In this version the schedule and prompt are positional arguments. The job explicitly selects the local model and turns reasoning off. Main chat inherits the engine's medium reasoning setting.

```bash
hermes cron create \
  --name synthetic-health-demo \
  --deliver local \
  --paused \
  --script healthcheck.sh \
  --model Qwen3.8-Flash-Next --provider custom --reasoning-effort none \
  "every 30m" \
  "Using the injected system data, reply with exactly three plain lines: HERMES-SYNTHETIC-OK, then the mem line, then the disk line."
```

The recorded entry had `state: paused`, `deliver: local`, `provider: custom` and `reasoning_effort: none`. The provider points to `http://127.0.0.1:10994/v1`. The model route was set at creation. The example provides no evidence about rerouting existing jobs through edits.

## December 15, 2026 execution record

Hermes reported that the isolated profile ran the job on demand and saved the response in the profile's local cron output. The operator compared these values with the script's output at the time.

```text
HERMES-SYNTHETIC-OK
mem available: 14Gi
root disk free: 87G
```

These values describe the reference machine during that run. The example used the existing language engine and left the production scheduler and job file unchanged. It does not demonstrate continuous scheduling or a clean installation.

## Failure behavior

The model shares serving lanes with chat and other agent work. During a December 12 engine outage the operator recorded seven failed scheduled runs with connection errors. The scheduler retained the incident records and continued. Engine recovery did not recreate the missed outputs. Those results required separate handling.
