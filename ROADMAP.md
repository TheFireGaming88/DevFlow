# Roadmap

Dependency-ordered. Each milestone ends with passing tests and updated status docs.

## Done (0.1.0)

- **M1 Foundation**: config, domain, lifecycle, SQLite, task service, approvals, CLI.
- **M2 Runtime layer**: adapter interface, Claude CLI adapter, routine trigger
  adapter, execution runner with approvals and resume.
- **M3 Unified Chat slice**: conversations, context builder, selective learning,
  local web chat with live events.
- **M4 Cloud results, recovery, follow-ups**: routine results collected from git,
  interrupted runs resumed (with an orphan-process guard), follow-up queue per
  conversation.
- **M5a Intent interpreter**: "plan first" turns a request into a checked brief
  (explicit vs inferred requirements, acceptance criteria, subtasks) with one
  read-only call, pauses on blocking questions, and routes the user's answer back
  to the waiting task.

## Next

1. **M5b Rule-based model routing**
   - Config rules matched on the brief's domain and complexity pick runtime, model
     and effort; the user's explicit choices always win; every decision is recorded
     with its reason (MOD-003, MOD-004).
2. **M5c Capability registry and MCP client**
   - Discover MCP servers configured for a project; capability records with
     provenance and trust; approval before enabling (spec 5.7, 9.1).
   - Pass approved MCP configuration to the CLI runtime.
3. **M6 Workflow execution**
   - Run registered workflow definitions step by step with checkpoints, conditions,
     retries and human-approval steps (WFE-001..006).
4. **M7 Planning and research**
   - Run brief subtasks as dependent steps; research step before asking (INT-004,
     RES); plan review in the chat before execution.
5. **M8 Roblox workflows**
   - Roblox project detection, Luau validation (selene/stylua where installed),
     Rojo-based sync, Roblox Studio MCP integration when available on the host.
6. **M9 Mobile companion**
   - Threat model, device pairing, authenticated remote API, notifications,
     approvals from the phone that obey desktop policy (MOB-001..007).

## Later

Retention settings for failed-task artifacts (CONV-008), research engine with source
provenance, quality engine and multimodal evaluation,
semantic retrieval, API-key provider adapters as explicit opt-ins, benchmarks.
