---
title: Family
type: map
categories: []
tags:
  - map
  - map/family
updated: 2026-11-20
source: ai-compiled
---

# Family

The family circle. See also [[People]].

## Immediate

- [[Alice Example]]
- [[Sam Example]]

## All Family notes

```base
filters:
  and:
    - categories.contains(link("Family"))
views:
  - type: table
    name: Family
    order: [file.name, relationship, status, updated]
```
