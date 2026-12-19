---
description: Spoken alerts. Args: on | off | toggle | status | mode off|urgent|normal|chatty (none = toggle)
argument-hint: "[on|off|toggle|status|mode <m>]"
allowed-tools: Bash(speak:*)
---
!`speak slash $ARGUMENTS`

Reply with only the status line above, word for word. Nothing else.
