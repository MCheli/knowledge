---
title: Health Hub
type: map
categories: []
tags:
  - map
  - map/health
updated: 2026-11-15
source: ai-compiled
---

# Health

Private health notes. Not shown on the ambient display.

## All Health notes

```base
filters:
  and:
    - categories.contains(link("Health"))
views:
  - type: table
    name: Health
```
