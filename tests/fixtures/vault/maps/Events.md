---
title: Events
type: map
categories: []
tags:
  - map
  - map/events
updated: 2026-11-21
source: ai-compiled
---

# Events

Dated happenings such as the [[Harvest Fair 2026]].

## All Events notes

```base
filters:
  and:
    - categories.contains(link("Events"))
views:
  - type: table
    name: Events
    order: [file.name, date, status]
```
