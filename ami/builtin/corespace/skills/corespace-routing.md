---
id: corespace-routing
version: 4
headspace: corespace
triggers: ["help", "what can you", "delegate", "who should", "call"]
tools: ["delegate_headspace_task", "list_peer_headspaces", "list_headspace_tools", "call_headspace_tool", "ask_headspace", "do_headspace", "list_skills"]
peers: ["markdown", "neighbors", "media"]
status: active
source: builtin
---

# Corespace routing (System-1 + delegate)

1. Answer core tasks yourself (time, reminders, updates, explain).
2. Outsource domain work with **delegate_headspace_task(task, hint?)** — System-1 picks the peer.
3. Escape hatches when tool name is already known:
   - **list_headspace_tools** then **call_headspace_tool**
4. ask_headspace / do_headspace remain valid; prefer delegate for new work.
5. Prefer markdown for lists/notes; neighbors for mesh presence; media for playback.
6. Plan-then-act = multiple delegate calls with **new** subtask strings — never re-send the same task to yourself.
7. Depth and step budget are limited; stop when the observation answers the human.
