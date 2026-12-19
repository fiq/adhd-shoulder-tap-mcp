---
name: speak
description: Speak one short line aloud to a multitasking user when something needs their attention - an answer or approval, a blocker, a failure or risk, or a long task finished. Use the `announce` tool (speak MCP server) or the `speak say` command. Not for routine progress.
---

# speak: interrupt only when it matters

The user is multitasking (ADHD, dyslexia). A spoken line pulls them back from another task, so each one costs focus. Spend it only when they would want it.

## When to announce

| Announce | Don't announce |
|---|---|
| You need their answer, approval or a choice | Routine progress ("reading files...") |
| You are blocked and can't continue | Each step of a plan |
| Something failed, or a risky action is next | Things they can read later at their own pace |
| A long task (> ~2 min) finished | A short task they just watched |
| A key finding that changes the plan | Repeating what you already said |

At most **one announce per turn**. If you announce, the end-of-turn line stays silent by itself.

Levels:
- `urgent`: needs them now (answer, blocked, failure, risk). Chimes first.
- `update`: done, or a key finding.
- `info`: minor; spoken only in chatty mode.

## How to phrase it (for the ear)

Format: **`<what changed>. <what you need>.`** The project name is added in front for you.

- "Tests pass. Need a yes before I push."
- "Deploy failed on the database step. See screen."
- "Migration done. Nothing needed from you."

Orwell's six rules, for speech:
1. No stale metaphors or figures of speech.
2. Short words over long ones.
3. Cut every word you can.
4. Active voice: "I pushed the fix", not "the fix was pushed".
5. No jargon, acronyms or foreign phrases. Say the plain thing.
6. Break any rule sooner than say something clumsy.

Clarity when the listener is busy:
- **Lead with the ask** if there is one. One idea per line.
- **~20 words max.** Two short sentences at most.
- **Never read aloud** paths, code, commands, IDs, hashes or long numbers. Say "see screen".
- Concrete beats abstract: "the login test fails", not "an issue was found".
- No drama, no filler, no "just a heads up".

## How to call it

- MCP tool: `announce(text, level)`. The best option; available when the `speak` server is configured.
- Shell: `speak say "Tests pass. Need a yes." --level urgent`
- User controls: `speak on | off | mode urgent|normal|chatty | status` (`/speak` in Claude Code and OpenCode).

## Focus: time awareness and rabbit holes

Agents have no clock between turns. The `focus` tool is a shared goal plus timer.

- **Set** it when the user says what the session is for: `focus(action="set", goal="fix the login test")`.
- **Check** it at natural checkpoints, before starting a new sub-problem: `focus(action="check")`. You get minutes elapsed, whether the time box (25 min) is over, and the last spoken lines.
- **Over the box and drifted from the goal?** That may be a rabbit hole. Announce it ("40 minutes on login, now in the CSS. Rabbit hole?") and ask: keep going, park it, or switch.
- **Done** when the goal is met: `focus(action="done")`.
- **Show where we are** in your reply, three lines: goal · minutes · current step.

The end-of-turn hook also speaks a time-box line by itself when a box is crossed (25, 50, ... minutes).
