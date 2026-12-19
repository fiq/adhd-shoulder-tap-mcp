// OpenCode plugin: when a session goes idle (turn finished), hand the last reply to `speak hook`.
// `speak` gates it (mode, dedupe, rate, quiet hours) and speaks one short line, detached.
import type { Plugin } from "@opencode-ai/plugin"
import { spawn } from "node:child_process"

const SPEAK = process.env.SPEAK_BIN || "speak"

export const Speak: Plugin = async ({ client, directory }) => ({
  event: async ({ event }) => {
    if (event.type !== "session.idle") return
    try {
      const res = await client.session.messages({ path: { id: event.properties.sessionID } })
      const msgs = (res as any).data ?? []
      const last = [...msgs].reverse().find((m: any) => m.info?.role === "assistant")
      const text = (last?.parts ?? []).filter((p: any) => p.type === "text").map((p: any) => p.text).join("\n")
      if (!text.trim()) return
      const child = spawn(SPEAK, ["hook", "--agent", "opencode"], { stdio: ["pipe", "ignore", "ignore"] })
      child.on("error", () => {})
      child.stdin.end(JSON.stringify({ text, cwd: directory }))
    } catch {
      // never break the session
    }
  },
})
