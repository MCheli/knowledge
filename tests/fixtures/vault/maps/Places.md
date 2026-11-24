---
title: Places
type: map
categories: []
tags:
  - map
  - map/places
updated: 2026-11-20
source: ai-compiled
---

# Places

Where things happen. [[Example Town]] is home.

## All Places notes

```base
filters:
  and:
    - categories.contains(link("Places"))
views:
  - type: table
    name: Places
    order: [file.name, type, status, updated]
```
