---
title: Organisations
type: map
categories: []
tags:
  - map
  - map/organisations
updated: 2026-11-20
source: ai-compiled
---

# Organisations

Companies and institutions: [[Example Corp]], [[Example ISP]].

## All Organisations notes

```base
filters:
  and:
    - categories.contains(link("Organisations"))
views:
  - type: table
    name: Organisations
    order: [file.name, role, status, updated]
```
