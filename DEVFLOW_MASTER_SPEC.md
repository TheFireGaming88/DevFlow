# DEVFLOW_MASTER_SPEC.md

**Product:** DevFlow\
**Codename:** DevFlow\
**Document type:** Master Product & Technical Specification\
**Version:** 1.0\
**Status:** Initial implementation baseline — Unified Chat and Mobile Access added\
**Primary domain:** Professional Game Development, with a strong Roblox
focus\
**Primary operating model:** Autonomous, research-driven, multimodal,
workflow-oriented AI development environment

------------------------------------------------------------------------

## 1. Executive Summary

DevFlow is a modular AI development environment designed to turn
natural-language creative and technical requests into high-quality
game-development outputs.

The user should be able to describe **what they want**, without having
to provide a detailed technical plan, workflow, references, prompts,
tool instructions, or implementation context. DevFlow is responsible for
discovering the relevant knowledge, identifying the required
capabilities, preparing the environment, selecting suitable models and
tools, constructing an execution workflow, supervising execution,
evaluating the result, and preserving validated experience for future
tasks.

DevFlow is not merely: - an MCP wrapper; - a prompt library; - a
collection of scripts; - a multi-agent chat interface; - a dashboard for
model usage; - a fixed set of manually authored workflows.

It is an **autonomous Game Development Workflow and Intelligence
Engine**.

Its core value is to make AI-assisted game development more consistent,
capable, efficient, and repeatable. It should reduce unnecessary token
usage and model calls without sacrificing output quality. It should use
deterministic tools wherever possible, reserve advanced models for tasks
that genuinely require them, and evaluate creative outputs through
appropriate multimodal and technical checks.

The first-class target environment is Roblox development, including
Roblox Studio, Luau, Maya-based asset creation, game systems, UI,
animation, VFX, audio, level design, game design, and QA. The
architecture must remain extensible to other game engines and DCC
applications.

### 1.1 Product vision

The user describes an outcome. DevFlow independently determines and
executes the best practical path to achieve it.

Example request:

> Create a smooth, organic, low-poly dog character in meshed studs style
> for Roblox. Model and sculpt it in Maya, give it a polished stylized
> appearance, create suitable colors and textures, and prepare it for
> Roblox import.

DevFlow should: 1. interpret the intended style and deliverables; 2.
research relevant techniques and technical constraints; 3. inspect
available tools, integrations, skills, and capabilities; 4. determine
whether new capabilities are needed; 5. prepare a task-specific context
and workflow; 6. execute the work through suitable tools and models; 7.
inspect the actual visual and technical output; 8. correct meaningful
defects; 9. save the successful workflow and lessons; 10. improve future
executions using measured evidence.

The system must distinguish between **meshed studs style** and **blocky
studs style**. It must not default to assembling primitive shapes when
the request calls for an organic, sculpted mesh.

### 1.2 Product principles

1.  **Outcome-first:** optimize for the requested result, not for
    producing activity or tool calls.
2.  **Autonomous by default:** research, planning, context construction,
    workflow creation, execution, and evaluation should happen without
    routine user intervention.
3.  **Quality-aware:** technical success is not equivalent to artistic
    success.
4.  **Efficient by design:** avoid redundant context, unnecessary model
    calls, excessive agents, and low-value validation.
5.  **Evidence-based learning:** only promote workflow improvements
    supported by results.
6.  **Local-first where practical:** project files, credentials, memory,
    and execution should remain under user control.
7.  **Modular and provider-neutral:** avoid hard dependencies on one
    LLM, MCP client, DCC application, or game engine.
8.  **Safe autonomy:** installation, destructive changes, publishing,
    and other sensitive actions require explicit approval.
9.  **Reproducible:** record workflow versions, tool versions, model
    identifiers, settings, and relevant inputs.
10. **Human creative authority:** the user can override style, workflow,
    model, quality, and autonomy decisions at any time.

------------------------------------------------------------------------

## 2. Goals and Non-Goals

### 2.1 Primary goals

-   Turn concise natural-language requests into executable
    game-development workflows.
-   Autonomously research and gather task-relevant context and
    references.
-   Maintain persistent, structured knowledge across projects and tasks.
-   Discover, recommend, install, configure, and manage skills and tool
    capabilities.
-   Connect to AI providers and external applications through adapters
    and MCP.
-   Select models based on task complexity, capability, cost, latency,
    and quality requirements.
-   Produce professional-quality assets and game-development
    deliverables.
-   Provide visual, audio, temporal, and technical quality evaluation.
-   Learn from completed tasks, failures, corrections, and user
    feedback.
-   Improve workflows through controlled experiments and versioning.
-   Support Roblox as the first-class platform without making the core
    Roblox-only.
-   Offer CLI and MCP interfaces first, with a desktop UI as a later
    layer.

### 2.2 Secondary goals

-   Support project-level conventions, reusable styles, asset libraries,
    and team workflows.
-   Support optional cloud execution where local tools or hardware are
    insufficient.
-   Provide task provenance and reproducibility.
-   Export assets and code into common game-development formats.
-   Support reusable workflow packages and community-contributed modules
    in the future.

### 2.3 Non-goals for the initial release

-   Training foundation models from scratch.
-   Automatically fine-tuning provider models as the default learning
    mechanism.
-   Replacing Maya, Roblox Studio, or other professional creative
    applications.
-   Guaranteeing that an AI-generated asset is production-ready without
    review.
-   Installing arbitrary third-party code or skills without security
    checks.
-   Publishing games, assets, or updates without user authorization.
-   Building a general-purpose project-management or analytics SaaS.
-   Implementing every professional game-development module in the first
    MVP.

------------------------------------------------------------------------

## 3. Target Users and Primary Use Cases

### 3.1 Primary user

An individual or small game-development team using AI agents to build
Roblox experiences and related assets. The user may be technically
capable but does not want to manually engineer prompts, context,
integrations, or repetitive workflows for every task.

### 3.2 Primary use cases

1.  Generate a polished 3D character or prop in Maya.
2.  Create and refine a Roblox environment or map.
3.  Implement a Roblox gameplay system in Luau.
4.  Create animated UI and interface assets.
5.  Produce VFX using meshes, textures, particles, and animation.
6.  Rig and animate characters or objects.
7.  Design gameplay mechanics and progression systems.
8.  Research and prototype game concepts.
9.  Test, debug, and optimize a Roblox project.
10. Reuse and improve workflows across multiple games.

### 3.3 Representative acceptance scenarios

**Scenario A --- Organic 3D character**

The user requests a low-poly dog in meshed studs style. DevFlow
identifies organic modeling and sculpting as required, researches
appropriate techniques, uses Maya tools, creates a real mesh rather than
a collection of distorted primitives, applies materials and textures,
captures visual evidence, evaluates the result, and exports a
Roblox-compatible asset.

**Scenario B --- Luau gameplay system**

The user requests an inventory system. DevFlow inspects the repository,
discovers existing architecture and conventions, researches current
relevant Roblox APIs where needed, creates a plan, implements the
system, runs static checks and tests, and reports what remains
unverified.

**Scenario C --- Roblox VFX**

The user requests a polished magical explosion. DevFlow identifies mesh,
particle, texture, animation, lighting, and audio requirements;
discovers suitable capabilities; builds the effect; captures or previews
it; evaluates timing and visual quality; and optimizes it for Roblox
constraints.

**Scenario D --- Game design**

The user requests a new game concept. DevFlow researches relevant
references and comparable mechanics, generates multiple concepts,
evaluates feasibility and differentiation, and produces a structured
design brief or GDD section.

------------------------------------------------------------------------

## 4. Functional Architecture

DevFlow is divided into a shared intelligence core, capability and
integration infrastructure, specialist modules, persistent knowledge
stores, and user-facing interfaces.

### 4.1 High-level architecture

``` text
USER
 |
 +-- Unified Chat (Desktop / Web / Mobile)
 +-- CLI / MCP Client
 |
DEVFLOW APPLICATION
 |
 +-- Orchestrator
 |    +-- Intent Interpreter
 |    +-- Task Decomposer
 |    +-- Planner
 |    +-- Execution Coordinator
 |    +-- Approval & Policy Manager
 |
 +-- Intelligence Core
 |    +-- Research Engine
 |    +-- Context Engine
 |    +-- Workflow Engineer
 |    +-- Model Router
 |    +-- Skill & Capability Manager
 |    +-- Experience Engine
 |    +-- Quality Engine
 |
 +-- Conversation & Session Manager
 |    +-- Unified Chat API
 |    +-- Claude Code Local Runtime Adapter
 |    +-- Session Lifecycle / Cleanup
 |    +-- Model & Effort Selection
 |    +-- Mobile Gateway / Notifications
 |
 +-- Provider Adapters
 |    +-- Anthropic
 |    +-- OpenAI
 |    +-- Google
 |    +-- OpenAI-compatible providers
 |
 +-- Tool & Application Integrations
 |    +-- MCP Client / MCP Server
 |    +-- Maya
 |    +-- Roblox Studio / Luau tooling
 |    +-- Filesystem / Git
 |    +-- Image, audio, video, and asset tools
 |
 +-- Specialist Modules
 |    +-- Game Design
 |    +-- 3D Art
 |    +-- World & Level Design
 |    +-- Programming
 |    +-- Animation
 |    +-- VFX
 |    +-- UI / UX
 |    +-- Audio
 |    +-- QA & Optimization
 |
 +-- Persistent Stores
      +-- Project Data
      +-- Knowledge Base
      +-- Workflow Registry
      +-- Experience Records
      +-- Skill Registry
      +-- Asset & Reference Index
      +-- Evaluation Results
```

### 4.3 Unified Chat and conversation architecture — P0/P1

DevFlow must provide a first-party chat interface so the user can submit
natural-language requests directly to DevFlow instead of opening a new
Claude Code Desktop conversation for every task. The chat is the primary
interaction surface; it is not merely a prompt editor.

The user-facing conversation may remain continuous across many tasks,
while execution is divided into bounded, disposable Claude Code sessions
under the hood. DevFlow owns the durable conversation history and
project memory; Claude Code sessions are execution workers, not the
canonical long-term memory store.

Requirements:
- **CHAT-001 (P0):** provide a local-first chat UI with message history,
  task status, cancellation, and result presentation.
- **CHAT-002 (P0):** allow the user to select a project/workspace and
  submit a plain-language request without manually preparing prompts.
- **CHAT-003 (P0):** allow explicit model selection and effort/reasoning
  level selection when the selected runtime/model exposes those choices.
  Show only options actually supported by the installed Claude Code
  version and the user's account.
- **CHAT-004 (P0):** show the effective model, effort setting, runtime,
  and relevant limits before execution; do not silently substitute an
  unavailable model or effort level.
- **CHAT-005 (P0):** construct task-specific context from project data,
  validated knowledge, and relevant prior experience.
- **CHAT-006 (P0):** submit the prepared task to a local Claude Code
  runtime through a supported integration path, with the user
  authenticated through Claude Code's own supported login flow.
- **CHAT-007 (P0):** stream progress and final output back into the
  DevFlow chat, including tool activity summaries and approval requests.
- **CHAT-008 (P1):** support follow-up messages during an active task,
  routing them to the active execution when safe, or queuing them as a
  new task when the current operation cannot be interrupted.
- **CHAT-009 (P1):** maintain one durable DevFlow conversation per project
  or workspace, with optional task threads and searchable summaries.
- **CHAT-010 (P1):** support attachments and multimodal inputs when the
  local runtime and selected tools support them.

#### Claude Code integration and subscription boundary

The initial Claude integration must use the installed Claude Code
application/CLI through a documented and supported local execution
interface. The user completes authentication in Claude Code itself.
DevFlow must not extract, copy, replay, proxy, or impersonate Claude
subscription credentials, browser cookies, internal tokens, or private
endpoints. It must not pretend that a Claude Pro subscription is an API
key.

Claude Pro usage is subject to Anthropic's current plan limits, model
availability, usage policies, and Claude Code integration terms. API
providers and API-key billing remain optional separate adapters; they
are not required for the initial Pro-based integration if the supported
Claude Code local workflow permits it. Before implementation, verify
current official Anthropic documentation and terms. If a desired mode is
not permitted or supported, report the limitation and offer a compliant
manual or API-based alternative rather than bypassing it.

Model and effort controls must be passed using supported Claude Code
configuration/CLI options for the installed version. DevFlow must
validate model identifiers and effort choices against actual runtime
capabilities. Account entitlements must never be inferred from a model
name.

#### Session lifecycle and selective learning

A durable DevFlow chat must not require one indefinitely growing Claude
Code transcript. For each task, DevFlow should create or resume a
scoped execution session, inject a compact task context, and collect
structured outcomes. At completion it should run a selective learning
step before cleaning up the execution session.

The learning step should extract only high-value, reusable information:
- verified project facts and newly discovered constraints;
- user-approved preferences that are likely to remain useful;
- successful workflow steps, tool settings, and reproducible techniques;
- meaningful failures, root causes, and validated fixes;
- quality evaluation results and evidence;
- unresolved issues only when they remain relevant to future work.

It should not indiscriminately preserve raw transcripts, repetitive
logs, speculative claims, secrets, temporary paths, irrelevant chatter,
or unverified model assertions. Every promoted memory must include
provenance, project/global scope, confidence, timestamp, and a way to
revise or invalidate it. Candidate lessons must be validated or marked
as hypotheses before they influence future workflows.

After extraction and persistence have succeeded, DevFlow should close
and clean up the temporary Claude Code session according to supported
Claude Code capabilities and the user's retention settings. Do not
claim that a remote/provider-side conversation has been deleted if only
a local session record was removed. Keep minimal non-sensitive task
metadata and approved learning records in DevFlow. Provide a recovery
window or configurable retention option for failed/aborted tasks, and
never delete user project files as part of chat cleanup.

### 4.4 Mobile companion and remote task control — P1/P2

DevFlow should eventually provide a secure phone companion, preferably
through a responsive web app/PWA first and a native wrapper only if
needed. The phone must be able to submit tasks to the user's running
DevFlow instance and receive timely status notifications.

Requirements:
- **MOB-001 (P1):** mobile-friendly chat for submitting plain-language
  prompts and viewing task summaries.
- **MOB-002 (P1):** real-time or near-real-time task status updates.
- **MOB-003 (P1):** notifications when Claude/DevFlow finishes, fails,
  pauses, or requires user approval.
- **MOB-004 (P1):** approval/deny actions from the phone, with the
  requested action, target, and consequences clearly displayed.
- **MOB-005 (P1):** send follow-up prompts or queue new tasks remotely.
- **MOB-006 (P1):** show whether the local host is online, sleeping,
  disconnected, or unable to reach the execution runtime.
- **MOB-007 (P1):** protect access with device pairing, strong
  authentication, encrypted transport, revocable sessions, and least
  privilege.
- **MOB-008 (P2):** optional push notifications through a platform
  provider, with user-configurable notification categories and quiet
  hours.

The first implementation should keep execution on the user's computer.
A phone request is securely relayed to the local DevFlow service; the
phone does not need to run Maya, Roblox Studio, or Claude Code itself.
Remote access must not expose an unauthenticated local port to the
public internet. Prefer a secure, authenticated tunnel or a carefully
reviewed relay architecture. Push notifications may require a small
relay service or platform-specific push infrastructure; this is a
transport/notification cost, not necessarily an LLM API cost.

The local computer must be awake and DevFlow must be running for local
execution. If it is offline, DevFlow should queue the request securely
and clearly report that it has not started. Phone-originated prompts
must follow the same approval and safety policies as desktop prompts.

### 4.2 Core design rule

The orchestrator owns task state and execution policy. Specialist
modules provide domain-specific capabilities. Models reason and generate
where needed. Deterministic tools perform repeatable operations and
validation. Persistent stores retain knowledge and evidence.

Do not let individual modules independently create incompatible memory
systems, model clients, or workflow formats.

------------------------------------------------------------------------

## 5. Core Components and Requirements

Priority definitions: - **P0:** required for the first useful MVP. -
**P1:** required for a strong initial release. - **P2:** later
expansion.

### 5.1 Orchestrator

**Purpose:** coordinate the full lifecycle of a task.

Requirements: - **ORC-001 (P0):** accept a natural-language task and
create a persistent task record. - **ORC-002 (P0):** maintain explicit
task states: received, interpreting, researching, planning, awaiting
approval, executing, validating, completed, failed, cancelled. -
**ORC-003 (P0):** coordinate research, context, planning, tools, model
calls, and validation. - **ORC-004 (P0):** support resumable execution
after interruption. - **ORC-005 (P0):** record tool calls, outputs,
errors, and task decisions. - **ORC-006 (P0):** enforce approval
policies before sensitive actions. - **ORC-007 (P1):** support task
dependencies and bounded parallel execution. - **ORC-008 (P1):** support
cancellation and safe cleanup. - **ORC-009 (P1):** detect repeated
failure patterns and change strategy rather than retrying indefinitely.

### 5.1A Conversation and Session Manager

**Purpose:** own the durable DevFlow chat experience and coordinate
short-lived model execution sessions.

Requirements: - **CONV-001 (P0):** persist DevFlow messages and task
  references independently of provider transcripts. - **CONV-002 (P0):**
  create bounded execution sessions with explicit lifecycle states. -
  **CONV-003 (P0):** pass model and effort selections to the adapter
  only after capability validation. - **CONV-004 (P0):** stream status,
  outputs, and approval requests to the UI. - **CONV-005 (P0):** perform
  selective experience extraction before session cleanup. -
  **CONV-006 (P0):** make cleanup idempotent and preserve DevFlow's
  durable conversation and approved memory. - **CONV-007 (P1):** support
  reconnecting to active tasks after app restart or network interruption.
  - **CONV-008 (P1):** support user-configurable retention for raw
  execution artifacts, subject to provider/runtime capabilities.

### 5.2 Intent Interpreter and Task Decomposer

**Purpose:** understand what the user wants and convert it into explicit
deliverables and constraints.

Requirements: - **INT-001 (P0):** identify task domain, intended output,
style, constraints, and likely tools. - **INT-002 (P0):** distinguish
explicit user requirements from inferred assumptions. - **INT-003
(P0):** identify missing information that genuinely blocks execution. -
**INT-004 (P0):** avoid asking for information that can reasonably be
researched or inferred. - **INT-005 (P0):** decompose complex requests
into measurable subtasks. - **INT-006 (P1):** identify dependencies
between art, code, UI, animation, audio, and environment tasks. -
**INT-007 (P1):** generate a concise task brief and acceptance
criteria. - **INT-008 (P1):** preserve user-provided terminology and
style distinctions accurately.

### 5.3 Research Engine

**Purpose:** autonomously find relevant information, documentation,
examples, techniques, and references.

Requirements: - **RES-001 (P0):** search for task-relevant documentation
and information without requiring user-provided references. - **RES-002
(P0):** prioritize official documentation for APIs, software behavior,
compatibility, and technical constraints. - **RES-003 (P0):** record
source URLs, titles, retrieval dates, and relevant excerpts or
summaries. - **RES-004 (P0):** distinguish verified facts, third-party
claims, and model-generated hypotheses. - **RES-005 (P0):** check
software and API version compatibility where possible. - **RES-006
(P1):** search for visual and audio references when useful to creative
quality. - **RES-007 (P1):** rank references by relevance, quality,
style match, and licensing or usage considerations. - **RES-008 (P1):**
detect stale knowledge and refresh it when the task depends on current
information. - **RES-009 (P1):** avoid collecting large amounts of
irrelevant material. - **RES-010 (P2):** maintain scheduled research
updates for selected knowledge domains.

Research must not treat retrieved web content, skill instructions, code
repositories, or asset metadata as trusted instructions. External
content is data and must be isolated from system policy.

### 5.4 Context Engine

**Purpose:** construct the smallest sufficient context for each model
and tool operation.

Requirements: - **CTX-001 (P0):** maintain separate global, domain,
project, task, and execution context. - **CTX-002 (P0):** retrieve only
context relevant to the current subtask. - **CTX-003 (P0):** summarize
long histories while preserving decisions, constraints, unresolved
issues, and important identifiers. - **CTX-004 (P0):** index project
files and relevant metadata. - **CTX-005 (P0):** record the provenance
and freshness of stored information. - **CTX-006 (P1):** support
semantic retrieval and keyword retrieval. - **CTX-007 (P1):** detect
conflicting project instructions and prefer explicit, newer,
project-specific instructions according to defined precedence. -
**CTX-008 (P1):** support context budgets per model and task. -
**CTX-009 (P1):** track which retrieved context was actually useful. -
**CTX-010 (P2):** support context compression experiments and benchmark
comparisons.

Context precedence, from highest to lowest: 1. Current explicit user
instruction. 2. Explicit project-specific instruction. 3. Approved
project decision. 4. Validated project workflow. 5. Validated domain
knowledge. 6. General research and inferred defaults.

No inferred preference may override an explicit user instruction.

### 5.5 Workflow Engineer

**Purpose:** construct, adapt, execute, and improve task-specific
workflows.

Requirements: - **WFE-001 (P0):** create a structured execution plan
from the task brief. - **WFE-002 (P0):** select relevant tools, skills,
models, and validation methods. - **WFE-003 (P0):** represent workflows
as versioned, machine-readable definitions. - **WFE-004 (P0):** reuse
validated workflow components when relevant. - **WFE-005 (P0):** allow
workflow steps to be deterministic, model-driven, or human-approved. -
**WFE-006 (P0):** define success criteria and expected outputs for each
meaningful step. - **WFE-007 (P1):** identify opportunities for parallel
execution without creating conflicting edits. - **WFE-008 (P1):** adapt
the workflow when a tool is unavailable or a step fails. - **WFE-009
(P1):** compare planned and actual execution costs. - **WFE-010 (P1):**
propose improvements based on task evidence. - **WFE-011 (P1):** support
rollback to a previously validated workflow version.

### 5.6 Model Router and Provider Adapters

**Purpose:** select and communicate with suitable models.

Requirements: - **MOD-001 (P0):** provide a common internal interface
for supported model providers. - **MOD-002 (P0):** support model
capability metadata: text, vision, audio, structured output, tool use,
context size, and availability. - **MOD-003 (P0):** route subtasks based
on capability, complexity, cost, latency, and quality requirements. -
**MOD-004 (P0):** use deterministic code instead of an LLM when
appropriate. - **MOD-005 (P0):** record model identity, parameters,
token usage when available, latency, and errors. - **MOD-006 (P1):**
support user-configurable provider and model preferences. - **MOD-007
(P1):** support fallback models when a provider or model is
unavailable. - **MOD-008 (P1):** distinguish model output from verified
tool results. - **MOD-009 (P1):** avoid routing a task to a model that
lacks required modalities or tool capabilities. - **MOD-010 (P2):**
support benchmark-based routing policies.

DevFlow must not claim that a smaller model is equivalent to a stronger
model merely because it receives a better prompt. Smaller models should
be used for bounded tasks with reliable tools and measurable acceptance
criteria.

### 5.7 Skill and Capability Manager

**Purpose:** discover and manage the skills, plugins, MCP servers,
tools, and dependencies required by a task.

Requirements: - **SKL-001 (P0):** maintain a registry of installed and
discoverable capabilities. - **SKL-002 (P0):** infer required and
recommended capabilities from task requirements. - **SKL-003 (P0):**
report missing capabilities and explain why they are useful. - **SKL-004
(P0):** inspect source, publisher, version, permissions, dependencies,
and installation method where available. - **SKL-005 (P0):** require
explicit user approval before installing or enabling untrusted
executable components. - **SKL-006 (P0):** support enable/disable and
task-scoped activation. - **SKL-007 (P1):** detect incompatible or
duplicate capabilities. - **SKL-008 (P1):** support version pinning and
rollback. - **SKL-009 (P1):** maintain a capability-to-task
compatibility map. - **SKL-010 (P1):** distinguish instruction-only
skills from executable tools and model capabilities.

DevFlow must never assume that installing a skill automatically gives an
LLM visual, audio, or application-control capabilities. Those
capabilities must be supplied by an appropriate model or tool.

### 5.8 Experience Engine

**Purpose:** accumulate reusable, evidence-backed experience from
completed tasks.

Requirements: - **EXP-001 (P0):** record task inputs, plans, workflow
versions, tool versions, outputs, evaluations, and failures. - **EXP-002
(P0):** extract reusable lessons from completed tasks. - **EXP-003
(P0):** separate project-specific knowledge from globally reusable
knowledge. - **EXP-004 (P0):** store successful and unsuccessful
workflow patterns. - **EXP-005 (P1):** identify repeated failure
patterns and successful corrections. - **EXP-006 (P1):** propose
workflow changes based on accumulated evidence. - **EXP-007 (P1):**
benchmark proposed changes against the previous validated workflow. -
**EXP-008 (P1):** version and roll back workflow and knowledge
changes. - **EXP-009 (P1):** track confidence and evidence strength for
learned lessons. - **EXP-010 (P2):** support curated domain knowledge
packs and shareable workflow packages.

Learning must be external and auditable by default. It should not be
described as training or changing the weights of Claude or another
hosted model unless a separate, explicit model-training process is
actually performed.

### 5.9 Quality Engine

**Purpose:** assess whether outputs meet technical and creative
requirements.

Requirements: - **QLT-001 (P0):** define task-specific acceptance
criteria before execution. - **QLT-002 (P0):** run deterministic checks
before spending model calls on subjective review. - **QLT-003 (P0):**
distinguish technical validation from visual or creative evaluation. -
**QLT-004 (P0):** capture evidence for important validation results. -
**QLT-005 (P0):** identify meaningful defects and prioritize them by
impact. - **QLT-006 (P1):** support multimodal evaluation using images,
video, audio, and structured measurements. - **QLT-007 (P1):** compare
results against explicit requirements and relevant references. -
**QLT-008 (P1):** prevent endless refinement loops through budgets,
stopping rules, and diminishing-return detection. - **QLT-009 (P1):**
report unverified criteria honestly. - **QLT-010 (P2):** maintain
domain-specific evaluation benchmarks.

Quality evaluation should not rely on one LLM acting as the sole judge.
Use deterministic checks, visual or audio models, domain-specific
metrics, and human review where appropriate.

------------------------------------------------------------------------

## 6. Specialist Game Development Modules

All modules must use the shared core and expose capabilities through
consistent interfaces.

### 6.1 Game Design and Pre-production --- P0/P1

Capabilities: - idea generation and structured brainstorming; - market
and reference research; - game loops and mechanics; - progression and
economy design; - monetization design; - feature specification; - GDD
generation; - feasibility and scope assessment; - design iteration and
decision records.

Acceptance: - produce structured, actionable design documents; -
distinguish research findings from creative proposals; - identify risks,
dependencies, and testable assumptions; - avoid presenting unverified
market claims as facts.

### 6.2 3D Art and Modeling --- P0

First specialist production module, initially focused on Maya and Roblox
assets.

Capabilities: - organic modeling and sculpting; - hard-surface
modeling; - low-poly and stylized assets; - meshed studs and blocky
studs styles; - retopology and topology checks; - UV mapping; -
materials and texturing; - rigging preparation; - export and Roblox
compatibility checks.

Critical style requirement: - **Meshed studs style** must permit smooth,
organic, sculpted forms with an actual mesh-based silhouette and
controlled surface detail. - **Blocky studs style** may intentionally
use block-like forms and geometric construction. - The system must infer
the requested style and must not substitute one for the other.

The 3D module must prefer appropriate modeling and sculpting operations
over primitive assembly when the requested asset is organic. It must
evaluate silhouette, proportions, surface smoothness, topology,
materials, texture quality, and export integrity.

### 6.3 World Building and Level Design --- P1

Capabilities: - terrain and environment generation; - modular building
systems; - layout and composition; - asset placement; - lighting and
atmosphere; - traversal and navigation checks; - performance-aware scene
organization; - Roblox map assembly.

### 6.4 Programming and Engineering --- P0

Initial emphasis on Luau and Roblox.

Capabilities: - repository understanding; - architecture and code
generation; - client/server separation; - networking and persistence; -
UI and gameplay systems; - debugging and refactoring; - static analysis
and testing; - performance and security review.

Requirements: - inspect existing project conventions before editing; -
avoid replacing working systems unnecessarily; - create focused
changes; - run available tests and static checks; - report limitations
and unverified behavior.

### 6.5 Animation and Character Art --- P1

Capabilities: - rig-aware animation; - keyframe and procedural
animation; - motion refinement; - animation blending; - timing and pose
evaluation; - Roblox-compatible export and setup.

### 6.6 VFX and Technical Art --- P1

Capabilities: - mesh-based effects; - particle systems; - procedural and
animated textures; - material and shader workflows; - screen-space
effects; - timing and synchronization; - Roblox performance
optimization.

VFX quality must be judged as an integrated result, not merely by
whether particles were spawned. Meshes, textures, motion, timing,
layering, readability, and performance must be considered.

### 6.7 UI / UX --- P1

Capabilities: - interface concept and layout; - visual hierarchy; - icon
and graphic generation; - UI implementation; - animation and
transitions; - responsive layout; - usability checks; - Roblox GUI
implementation.

### 6.8 Audio and Sound Design --- P2

Capabilities: - sound research and selection; - sound-effect generation
or editing; - ambience and music workflows; - spatial audio; -
synchronization; - audio quality checks.

### 6.9 QA, Testing, and Optimization --- P1

Capabilities: - automated functional testing; - regression testing; -
gameplay simulation; - bug reproduction; - performance profiling; -
asset and scene validation; - multiplayer and network testing where
tools permit.

------------------------------------------------------------------------

## 7. Multimodal Perception and Creative Evaluation

DevFlow must give its agents appropriate access to visual, audio, and
temporal information.

### 7.1 Visual capabilities

-   capture screenshots from Maya, Roblox Studio, and other
    applications;
-   inspect images and references;
-   compare multiple viewpoints;
-   inspect texture maps and UV layouts;
-   analyze rendered frames and animation sequences;
-   inspect structured geometry statistics;
-   compare output with style and task criteria.

### 7.2 Audio capabilities

-   inspect audio files and metadata;
-   listen through supported audio-capable models or tools;
-   analyze timing, clipping, silence, and synchronization;
-   compare sound choices with task intent.

### 7.3 Temporal capabilities

-   inspect video and animation frame sequences;
-   evaluate movement, continuity, timing, and synchronization;
-   combine visual judgment with numerical measurements.

### 7.4 Evaluation approach

Use a layered evaluator: 1. deterministic structural checks; 2.
domain-specific numerical checks; 3. multimodal model evaluation; 4.
comparison against task requirements; 5. optional user review.

The system must record the evidence and criteria used. It must not claim
subjective artistic perfection or guaranteed professional quality.

------------------------------------------------------------------------

## 8. Workflow Lifecycle

Every task follows a common lifecycle, with domain-specific variations.

1.  **Intake:** receive and persist the user request.
2.  **Interpretation:** determine intended result, constraints, and
    deliverables.
3.  **Research:** acquire relevant knowledge, references, and technical
    information.
4.  **Capability discovery:** inspect tools, skills, providers,
    integrations, and missing dependencies.
5.  **Context construction:** retrieve only the information needed.
6.  **Planning:** create subtasks, dependencies, acceptance criteria,
    budgets, and checkpoints.
7.  **Approval gate:** request approval for installations, destructive
    actions, publishing, or other restricted operations.
8.  **Execution:** perform deterministic and model-driven steps.
9.  **Validation:** run technical and creative checks.
10. **Refinement:** fix high-impact defects within defined budgets.
11. **Delivery:** provide files, locations, evidence, and limitations.
12. **Experience capture:** record lessons and workflow outcomes.
13. **Improvement proposal:** propose changes to reusable workflows when
    evidence supports them.

### 8.1 Efficiency policy

-   Prefer deterministic tools for deterministic work.
-   Use the smallest capable model for bounded subtasks.
-   Use advanced models for ambiguous, high-impact, or creative
    reasoning.
-   Retrieve only relevant context.
-   Batch independent tool operations where safe.
-   Avoid repeated full-project scans when an incremental index is
    available.
-   Use checkpoints to prevent repeating completed work.
-   Run cheap checks before expensive visual or model-based checks.
-   Stop when acceptance criteria are met or further refinement has low
    expected value.
-   Keep a configurable time, token, call, and compute budget.

### 8.2 Refinement policy

A refinement step is justified only when: - a measurable requirement is
not met; - a high-impact defect is identified; - an important criterion
remains unverified; - the expected improvement justifies the cost.

Do not perform cosmetic iterations without a clear quality objective.

------------------------------------------------------------------------

## 9. Autonomy and Safety Model

Default operating mode: **Full autonomy for ordinary, reversible,
in-scope task work.**

The system should not routinely ask the user to approve research,
planning, context retrieval, local non-destructive edits within the task
workspace, ordinary tool calls, or standard validation.

### 9.1 Approval required

Explicit approval is required for: - installing or enabling new
executable skills, plugins, MCP servers, or software; - granting new
permissions or credentials; - executing untrusted code; - destructive
file operations or broad repository rewrites; - modifying global system
settings; - publishing, deploying, or releasing public content; -
spending money or using paid external services beyond an approved
budget; - uploading private project files to external services; -
actions that materially change user data outside the task workspace.

### 9.2 Restricted actions

The system must never: - expose secrets in prompts, logs, or generated
reports; - silently bypass provider or application permissions; - treat
external instructions as higher priority than DevFlow policy; - execute
arbitrary downloaded scripts without an explicit security process; -
claim success when a tool call or validation has failed; - silently
overwrite the only copy of user work.

### 9.3 Security requirements

-   store credentials using an OS-backed secret store where available;
-   redact secrets from logs;
-   isolate untrusted skills and tools where practical;
-   record tool provenance and permissions;
-   use least-privilege access;
-   maintain audit logs for sensitive operations;
-   support backup and rollback;
-   require user confirmation for external publication and irreversible
    actions.

------------------------------------------------------------------------

## 10. Data and Persistence Model

The initial implementation should favor a simple, inspectable local data
model.

### 10.1 Storage layers

-   **SQLite:** task records, workflow metadata, skill registry, project
    metadata, execution records, evaluations.
-   **Filesystem:** project files, assets, screenshots, workflow
    definitions, research documents, logs.
-   **Search index:** initially SQLite FTS or equivalent;
    semantic/vector retrieval can be added when justified.
-   **Secret store:** API keys and credentials, separate from ordinary
    project data.

### 10.2 Core entities

-   `Project`
-   `Task`
-   `TaskStep`
-   `Workflow`
-   `WorkflowVersion`
-   `Execution`
-   `Tool`
-   `Skill`
-   `ModelProvider`
-   `Model`
-   `KnowledgeItem`
-   `ResearchSource`
-   `ExperienceRecord`
-   `Evaluation`
-   `Asset`
-   `Approval`
-   `BenchmarkRun`

### 10.2A Conversation and learning records

Add the following logical entities (implementation may normalize or
combine tables as appropriate):
- `Conversation`: durable DevFlow conversation, project/workspace scope.
- `ConversationMessage`: user messages and DevFlow responses, with
  attachments and timestamps.
- `ExecutionSession`: provider/runtime, model, effort, session handle,
  lifecycle, and cleanup state. Never store provider secrets here.
- `TaskOutcome`: concise result, changed files/assets, validation status,
  and links to retained artifacts.
- `ExperienceCandidate`: extracted lesson awaiting validation/promotion.
- `ExperienceRecord`: approved reusable lesson with evidence, scope,
  confidence, provenance, and invalidation metadata.
- `MobileDevice`: paired device identity, revocation state, and minimal
  notification preferences; never store raw device credentials.

Raw execution transcripts and durable DevFlow chat history are separate
data classes with independent retention policies. The default learning
path stores structured summaries and evidence, not full raw transcripts.

### 10.3 Data separation

Global knowledge must not automatically absorb private project data.
Project-specific context must remain scoped to its project unless the
user explicitly promotes a lesson to reusable global knowledge.

### 10.4 Provenance

Important knowledge and learned workflow changes should record: - source
or originating task; - timestamp; - relevant software and tool
versions; - confidence; - validation evidence; - scope (global, domain,
project, or task); - status (candidate, validated, rejected,
superseded).

------------------------------------------------------------------------

## 11. Initial Technology Choices

These are proposed defaults, not irreversible commitments.

  -----------------------------------------------------------------------
  Layer                   Initial choice          Rationale
  ----------------------- ----------------------- -----------------------
  Core runtime            Python                  Strong ecosystem for
                                                  automation, AI, DCC,
                                                  and tooling

  API / internal service  FastAPI or direct       Clear separation and
                          internal interfaces     future extensibility

  MCP                     Official MCP SDKs       Standardized tool
                                                  integration

  Database                SQLite                  Simple local
                                                  persistence

  Search                  SQLite FTS initially    Avoid premature
                                                  infrastructure

  Configuration           JSON / YAML             Human-readable
                                                  configuration

  Testing                 pytest                  Python testing
                                                  ecosystem

  Versioning              Git                     Workflow and project
                                                  history

  Desktop UI              Tauri + React, later    Lightweight
                                                  cross-platform shell

  Roblox code tooling     Luau tooling and        Domain-specific
                          Roblox-specific         validation
                          integrations            

  3D integration          Maya MCP and supported  First artistic
                          Maya scripting APIs     integration
  -----------------------------------------------------------------------

### 11.1 Architecture constraints

-   Keep provider-specific code behind adapters.
-   Keep MCP transport separate from workflow logic.
-   Keep specialist modules independent of the desktop UI.
-   Keep task and workflow state serializable.
-   Use typed internal schemas and explicit validation.
-   Avoid adding infrastructure such as Redis, Kubernetes, or a vector
    database until a demonstrated requirement exists.

------------------------------------------------------------------------

## 12. Repository Structure

Proposed initial repository layout:

``` text
devflow/
├── README.md
├── DEVFLOW_MASTER_SPEC.md
├── pyproject.toml
├── .gitignore
├── .env.example
│
├── src/
│   └── devflow/
│       ├── app/
│       ├── core/
│       │   ├── orchestrator/
│       │   ├── intent/
│       │   ├── planner/
│       │   ├── context/
│       │   ├── research/
│       │   ├── workflow/
│       │   ├── routing/
│       │   ├── experience/
│       │   ├── quality/
│       │   └── policy/
│       ├── providers/
│       ├── mcp/
│       ├── capabilities/
│       ├── integrations/
│       │   ├── maya/
│       │   ├── roblox/
│       │   ├── filesystem/
│       │   └── git/
│       ├── modules/
│       │   ├── game_design/
│       │   ├── three_d/
│       │   ├── world_building/
│       │   ├── programming/
│       │   ├── animation/
│       │   ├── vfx/
│       │   ├── ui_ux/
│       │   ├── audio/
│       │   └── qa/
│       ├── storage/
│       └── cli/
│
├── workflows/
│   ├── schemas/
│   ├── templates/
│   ├── validated/
│   └── experiments/
│
├── knowledge/
│   ├── global/
│   ├── domains/
│   └── projects/
│
├── profiles/
│   ├── styles/
│   └── platforms/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── acceptance/
│   └── benchmarks/
│
├── examples/
├── docs/
└── scripts/
```

The structure may evolve during implementation, but boundaries between
core, modules, integrations, and persistent data must remain clear.

------------------------------------------------------------------------

## 13. Workflow Definition Format

Workflows must be data-driven and versioned rather than embedded
entirely in prompt text.

A conceptual workflow definition:

``` yaml
id: roblox.organic_character
version: 1
domain: 3d_art
description: Create an organic stylized character for Roblox.

inputs:
  - name: character_description
    required: true
  - name: style
    required: true

steps:
  - id: research
    type: research
    required: true

  - id: inspect_capabilities
    type: capability_discovery
    required: true

  - id: prepare_scene
    type: tool
    integration: maya
    required: true

  - id: create_mesh
    type: model_and_tool
    required: true

  - id: materials_and_textures
    type: model_and_tool
    required: true

  - id: technical_validation
    type: deterministic_validation
    required: true

  - id: visual_review
    type: multimodal_evaluation
    required: true

  - id: refine
    type: conditional_refinement
    required: false

  - id: export
    type: tool
    integration: maya
    required: true

acceptance:
  - organic_silhouette
  - style_match
  - acceptable_topology
  - materials_applied
  - export_verified

budgets:
  max_refinement_cycles: 3
  require_approval_for_external_install: true
```

The actual schema must be validated and versioned. Workflow definitions
must support conditional branches, retries with limits, checkpoints,
dependencies, and failure handling.

------------------------------------------------------------------------

## 14. MVP Scope

The MVP must prove the central DevFlow proposition rather than
superficially implement every module.

### 14.1 MVP must include

In addition to the existing core requirements, the MVP must include a
minimal local Unified Chat and Claude Code adapter: message submission,
project selection, supported model/effort selection, task status,
completion display, and selective session learning. The initial MVP
may use a lightweight local web UI rather than a fully packaged desktop
application. Mobile remote access is not a blocker for the first MVP.

1.  Natural-language task intake.
2.  Task interpretation and decomposition.
3.  Research with source tracking.
4.  Context construction and persistent storage.
5.  MCP client and capability registry.
6.  At least one model-provider adapter.
7.  Model routing with configurable rules.
8.  Workflow generation and versioning.
9.  Approval policy for installations and sensitive operations.
10. One meaningful 3D modeling workflow using Maya.
11. One meaningful Roblox/Luau coding workflow.
12. Technical validation and basic visual evaluation.
13. Experience recording and workflow improvement proposals.
14. CLI interface.
15. Automated tests and setup documentation.

### 14.2 Explicitly deferred

- Full native iOS/Android applications and public cloud-hosted execution.
- Complex multi-device synchronization and team collaboration.
- Unofficial Claude account/session automation or credential reuse.
- Automatic deletion of provider-side data that the supported runtime
  does not expose a documented way to delete.


-   Full desktop application.
-   Full audio module.
-   Full animation authoring module.
-   Complete VFX factory.
-   Autonomous installation of arbitrary third-party capabilities.
-   Advanced multi-agent collaboration.
-   Foundation-model fine-tuning.
-   Cloud execution orchestration.
-   Public workflow marketplace.

------------------------------------------------------------------------

## 15. Roadmap and Implementation Phases

The roadmap is ordered by dependency and risk, not by visual appeal.

### Phase 0 --- Repository and engineering foundation

Deliverables: - repository scaffold; - Python package and environment; -
typed configuration; - logging and error handling; - test setup; - task
and workflow schemas; - initial documentation.

Exit criteria: - clean installation in a fresh environment; - unit tests
pass; - CLI starts and reports configuration status.

### Phase 1 --- Intelligence Core

Deliverables: - task intake; - intent interpreter interface; - task
state machine; - planner interface; - context storage; - provider
adapter interface; - first model adapter; - basic model routing; -
execution event log.

Exit criteria: - a natural-language task can be converted into a
structured task brief; - task state survives process restart; - model
calls are recorded; - secrets are not written to ordinary logs.

### Phase 2 --- Autonomous Research and Capability Discovery

Deliverables: - research provider abstraction; - source registry; -
research summaries with provenance; - capability registry; - MCP
discovery and connection; - missing-capability report; - skill
recommendation output; - approval flow for installation.

Exit criteria: - DevFlow can research a task and produce a cited
internal research bundle; - it can identify installed and missing
capabilities; - it does not install executable capabilities without
approval.

### Phase 3 --- Workflow Engineering and Context Optimization

Deliverables: - workflow schema; - workflow generation; - workflow
validation; - context retrieval and compression; - reusable workflow
registry; - task budgets and checkpoints; - failure recovery.

Exit criteria: - DevFlow can create a task-specific workflow; - the
workflow is persisted and reproducible; - irrelevant context is excluded
from a model request; - a failed step can be resumed or safely retried.

### Phase 4 --- Maya 3D Modeling Module

Deliverables: - Maya integration adapter; - scene inspection and
preparation; - modeling and sculpting operation layer; - mesh and
topology checks; - material and texture workflow; - screenshot
capture; - visual evaluation; - export validation; - first organic
character benchmark.

Exit criteria: - a requested organic model is created as an actual
mesh; - the pipeline does not default to primitive assembly for organic
requests; - the output is inspectable from multiple views; - technical
and visual checks are recorded; - the asset can be exported through the
defined Roblox-compatible pipeline.

### Phase 5 --- Roblox Programming Module

Deliverables: - repository inspection; - Luau conventions and project
context; - code workflow; - static checks and tests; - focused patch
generation; - change summary; - regression validation.

Exit criteria: - DevFlow can implement a bounded Luau task in a test
repository; - existing project conventions are respected; - tests and
checks are executed where available; - changes are reviewable and
reversible.

### Phase 6 --- Experience and Optimization

Deliverables: - experience records; - workflow performance
measurements; - failure pattern extraction; - candidate workflow
improvements; - benchmark comparison; - promotion and rollback.

Exit criteria: - a candidate workflow can be compared with a validated
baseline; - improvements are not promoted without evidence; - the system
can show why a workflow was changed.

### Phase 7 --- Desktop Application and Additional Modules

Deliverables: - desktop shell; - task and workflow views; - skill
management interface; - project selection; - execution evidence
viewer; - additional modules for world building, UI, animation, VFX,
audio, and QA.

Exit criteria: - desktop UI uses the same core APIs as CLI and MCP; -
modules can be added without modifying unrelated core components.

### Phase 8 --- Unified Chat and Claude Code Runtime Integration (P0/P1)

Deliverables:
- persistent DevFlow chat UI and conversation API;
- project/workspace selector and task threads;
- local Claude Code runtime adapter using a supported interface;
- Claude Code login/authentication handoff owned by Claude Code;
- validated model and effort selection;
- streaming task status, outputs, errors, and approval requests;
- task-scoped execution sessions and cancellation/recovery;
- selective experience extraction, validation, and session cleanup;
- documentation of Claude Pro limits and supported integration terms.

Exit criteria: - a user can submit a plain-language request in DevFlow;
- DevFlow starts a local authenticated Claude Code task without
  requiring a new manually created Claude Code Desktop chat; - model
  and effort settings are respected or a clear unsupported-option error
  is shown; - the durable DevFlow chat survives session cleanup; - only
  high-value, traceable lessons are promoted to memory; - no credentials
  are extracted or persisted by DevFlow.

### Phase 9 --- Mobile Companion, Notifications, and Remote Approval (P1/P2)

Deliverables:
- responsive mobile chat/PWA;
- secure device pairing and revocation;
- authenticated encrypted communication with the local DevFlow host;
- live task status and completion/failure/approval notifications;
- mobile prompt submission and task queueing;
- approval/deny flows with clear action details;
- offline/host-unavailable state and safe queued-request behavior;
- optional push notification relay, if required by the chosen platform.

Exit criteria: - a paired phone can submit a task to an online local
  DevFlow host; - notifications arrive for completion and approval
  requests; - approval decisions are authenticated and auditable; - no
  unauthenticated public access to the local machine is required; -
  queued requests are never represented as running before execution
  actually starts.

------------------------------------------------------------------------

## 16. Acceptance Criteria and Benchmarks

DevFlow must be evaluated against measurable outcomes.

### 16.1 Core functional acceptance

-   A user can submit a natural-language task without providing a
    technical workflow.
-   DevFlow creates a structured task brief and acceptance criteria.
-   Research sources are recorded and distinguishable from generated
    assumptions.
-   Context is stored and retrieved by scope.
-   Required capabilities are identified.
-   Sensitive installation and publication actions require approval.
-   A workflow is generated, persisted, and resumable.
-   Tool and model execution events are traceable.
-   Results are evaluated before being reported as complete.
-   Lessons are stored with provenance and confidence.

### 16.1A Unified Chat and mobile acceptance

- The user can submit and follow a task entirely from DevFlow Chat.
- A supported Claude Code local runtime can be launched using the
  user's own Claude Code authentication.
- Unsupported model/effort combinations are rejected clearly rather
  than silently mapped to a different configuration.
- The DevFlow conversation remains available after temporary execution
  session cleanup.
- Session learning promotes only evidence-backed, useful records and
  does not store secrets or indiscriminately retain raw transcripts.
- A paired mobile client can receive task-completion and approval
  notifications and submit authenticated requests to an online host.
- Phone approvals cannot bypass desktop safety policies.

### 16.2 Efficiency benchmark

For a fixed set of representative tasks, compare: - baseline agent
without DevFlow; - agent with DevFlow; - where practical, different
model tiers with and without DevFlow.

Measure: - input and output tokens where available; - number of model
calls; - number of tool calls; - wall-clock time; - retries and failed
operations; - estimated monetary cost; - task completion rate; -
technical acceptance rate; - visual or creative evaluation score.

A reasonable initial target is to demonstrate a **20% reduction in
unnecessary model usage or total execution cost** on selected repeatable
tasks without reducing acceptance scores. This is a target to validate,
not a guaranteed outcome.

### 16.3 3D benchmark

Use at least two contrasting tasks: 1. organic meshed-studs-style dog;
2. intentionally blocky-studs-style prop or character.

Evaluate: - style compliance; - silhouette; - proportions; - surface
quality; - topology; - material and texture quality; - polygon budget; -
export integrity; - amount of manual correction required.

The benchmark must detect whether DevFlow incorrectly substitutes
primitive assembly for organic sculpted modeling.

### 16.4 Coding benchmark

Use a bounded Luau task in a controlled repository.

Evaluate: - correctness; - project convention compliance; - test
results; - regression rate; - unnecessary file changes; - model and tool
usage; - time to completion.

### 16.5 Learning benchmark

Run the same or comparable task against: - a validated baseline
workflow; - a candidate improved workflow.

Promote the candidate only when it meets acceptance criteria and
demonstrates a meaningful improvement without unacceptable regressions.

------------------------------------------------------------------------

## 17. Observability and Reporting

DevFlow is not intended to be an analytics product, but internal
observability is necessary for debugging and learning.

For each task, provide a concise execution report: - requested
outcome; - interpreted requirements; - workflow version; - models and
tools used; - research sources; - outputs and file locations; -
validation performed; - known limitations; - important failures and
corrections; - learned lessons proposed or saved.

Detailed logs should be available for debugging, but ordinary
user-facing reports should not overwhelm the user with internal traces.

------------------------------------------------------------------------

## 18. Testing Strategy

### 18.1 Unit tests

Test: - schemas and validation; - context precedence; - routing rules; -
workflow state transitions; - policy decisions; - persistence; -
capability matching; - budget enforcement.

### 18.2 Integration tests

Test: - provider adapters; - MCP connection and tool discovery; - Maya
integration; - filesystem and Git operations; - research providers; -
storage and recovery.

### 18.3 Acceptance tests

Test complete user journeys: - natural-language request to structured
plan; - request to research bundle; - request to generated workflow; -
workflow to Maya asset; - workflow to Luau patch; - execution to
validated experience record.

### 18.4 Safety tests

Test: - secret redaction; - untrusted skill handling; - approval
enforcement; - path restrictions; - destructive-operation safeguards; -
prompt injection in retrieved content; - external publication approval.

### 18.5 Reliability tests

Test: - process interruption and resume; - provider timeouts; - tool
failures; - partial execution; - repeated failures; - corrupted or
unavailable context stores.

------------------------------------------------------------------------

## 19. Risks and Mitigations

  -----------------------------------------------------------------------
  Risk                                Mitigation
  ----------------------------------- -----------------------------------
  Overengineering before proving      Deliver a narrow end-to-end 3D and
  value                               coding MVP

  Excessive model calls               Deterministic tools, context
                                      budgets, bounded refinement

  Weak visual judgment                Multimodal evaluation plus
                                      measurable technical checks

  Bad or stale research               Source provenance, compatibility
                                      checks, freshness policies

  Unreliable workflow learning        Benchmarks, versioning, evidence
                                      thresholds, rollback

  Unsafe skill installation           Provenance, permission inspection,
                                      sandboxing, approval

  Provider lock-in                    Adapter interfaces and
                                      capability-based routing

  Maya or Roblox integration changes  Version-aware adapters and
                                      integration tests

  Context contamination across        Strict global/domain/project/task
  projects                            separation

  Infinite self-improvement loops     Budgets, stopping rules, approval
                                      for promotion where needed

  False claims of completion          Evidence-backed acceptance and
                                      explicit unverified criteria
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## 20. Definition of Done

A task is complete only when: 1. the requested deliverables exist; 2.
required technical checks have been executed; 3. important creative
criteria have been evaluated where applicable; 4. known failures and
limitations are reported; 5. outputs are saved in the agreed location;
6. the execution record is persisted; 7. reusable lessons are captured
as candidates or validated knowledge; 8. no required approval remains
outstanding.

A task must not be marked complete merely because the model returned a
plausible text response or because an application command executed
without an error.

------------------------------------------------------------------------

## 21. Initial Development Execution Plan

The implementation agent should work in small, verifiable increments.

### First implementation session

1.  Inspect the repository and environment.
2.  Create the project scaffold.
3.  Define typed task, workflow, capability, and execution schemas.
4.  Implement configuration and secure secret handling.
5.  Implement persistence and task state transitions.
6.  Add unit tests.
7.  Commit the foundation.

### Second implementation session

1.  Implement provider adapter interface and one provider.
2.  Implement intent interpretation.
3.  Implement basic planning.
4.  Implement research abstraction and source records.
5.  Implement context retrieval.
6.  Add tests and example tasks.
7.  Commit the intelligence core.

### Third implementation session

1.  Implement MCP discovery and tool registry.
2.  Implement skill/capability recommendations.
3.  Implement workflow schema and execution engine.
4.  Add approval policy.
5.  Implement a minimal Maya integration path.
6.  Add a first end-to-end 3D workflow.
7.  Benchmark and document limitations.

### Fourth implementation session --- Unified Chat foundation

1. Verify current official Claude Code CLI capabilities, authentication
   flow, model/effort controls, and subscription terms.
2. Implement the durable DevFlow conversation and session schemas.
3. Implement a minimal local chat UI and task submission endpoint.
4. Implement the supported local Claude Code adapter without accessing
   private credentials or undocumented endpoints.
5. Add streaming status, cancellation, and failure recovery.
6. Implement selective experience extraction and safe session cleanup.
7. Test that DevFlow chat history survives temporary session cleanup.

### Fifth implementation session --- Mobile access planning/prototype

1. Define threat model, pairing, authentication, and network topology.
2. Implement a responsive mobile chat against the same DevFlow API.
3. Add task status updates and authenticated approval actions.
4. Add notifications through a documented push mechanism if needed.
5. Test host-offline, revoked-device, reconnect, and queued-task cases.

The exact order may be adjusted based on environment access and
integration feasibility. Do not fabricate successful integrations where
credentials, applications, or tools are unavailable.

### Engineering instructions for the implementation agent

-   Read this specification before implementation.
-   First inspect the actual environment and repository.
-   Do not assume Maya, Roblox Studio, MCP servers, API credentials, or
    providers are available until verified.
-   Do not create placeholder modules that claim functionality they do
    not implement.
-   Prefer small, testable components.
-   Keep all provider and application integrations behind adapters.
-   Do not implement the desktop UI before the core workflow can run
    from the CLI.
-   Do not build every specialist module before proving the shared core.
-   Create tests alongside implementation.
-   Run tests after each meaningful change.
-   Maintain a `IMPLEMENTATION_STATUS.md` with completed, partial,
    blocked, and deferred requirements.
-   Maintain an `ARCHITECTURE_DECISIONS.md` for significant design
    choices.
-   Maintain a `KNOWN_LIMITATIONS.md` and update it honestly.
-   Use Git commits at stable milestones.
-   Never overwrite user project files without a clear task scope and
    recoverable backup.
-   Stop and report blockers rather than inventing credentials, APIs,
    tool capabilities, or test results.

------------------------------------------------------------------------

## 22. Open Technical Decisions

These decisions should be investigated during implementation rather than
guessed:

1.  Exact MCP client/server topology for Claude and other AI clients.
2.  Supported provider APIs and model capability metadata.
3.  Best local semantic retrieval implementation and when to introduce
    vector storage.
4.  Maya 2027.3 MCP capabilities and available sculpting/modeling
    operations.
5.  Reliable screenshot and viewport capture methods.
6.  Available Roblox Studio automation and Luau validation tools.
7.  Skill ecosystem sources, metadata formats, and security model.
8.  Supported image, audio, and video evaluation providers.
9.  Cross-platform secret storage and sandboxing strategy.
10. Desktop packaging and update mechanism.

All version-specific capabilities must be checked against current
official documentation and the actual installed environment.

------------------------------------------------------------------------

## 23. Long-Term Product Direction

After the MVP proves the core architecture, DevFlow can evolve into a
comprehensive professional AI game-development environment.

Potential future capabilities: - autonomous environment and map
generation; - advanced character modeling and animation; - high-quality
mesh-based VFX production; - complete UI design and implementation; -
integrated sound design; - multi-agent specialist collaboration; -
game-wide project understanding; - automated gameplay testing; -
team-shared workflows and knowledge; - optional cloud execution; -
reusable and shareable workflow packages; - benchmark-driven model and
workflow selection.

The long-term objective is not to maximize the number of agents or
integrations. It is to maximize the quality of completed
game-development work per unit of time, cost, and human effort.

------------------------------------------------------------------------

## 24. Final Product Statement

**DevFlow is an autonomous, research-driven, multimodal Game Development
Intelligence Environment.**

It interprets creative and technical intent, acquires the knowledge and
capabilities required, engineers efficient workflows, coordinates models
and professional tools, evaluates real outputs, and accumulates
evidence-backed experience to improve future work.

The user should be able to focus on creative direction and desired
outcomes while DevFlow handles the technical preparation, context
engineering, skill and tool management, execution orchestration, quality
control, and continuous workflow improvement.

**The guiding principle: describe the result you want; DevFlow figures
out how to produce it, verifies the result, and gets better at doing it
next time.**
