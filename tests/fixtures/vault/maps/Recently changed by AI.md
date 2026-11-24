---
title: Recently changed by AI
type: map
categories: []
tags:
  - map
updated: 2026-11-22
source: ai-compiled
---

# Recently changed by AI

Notes the agents touched lately. This view uses a Bases pattern the reader does not support.

```base
filters:
  and:
    - source == "ai-compiled"
views:
  - type: table
    name: Recent
    sort:
      - property: updated
        direction: DESC
    limit: 50
```
