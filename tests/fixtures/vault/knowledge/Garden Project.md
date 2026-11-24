---
title: Garden Project
type: project
categories:
  - "[[Projects]]"
  - "[[Home]]"
tags:
  - project
  - area/home
aliases:
  - The Garden
status: active
updated: 2026-11-22
source: ai-compiled
started: 2026-04
---

# Garden Project

Turning the back field into raised beds. [[Alice Example|Alice]] helps most weekends and the
[[Kei Truck]] hauls the mulch.

## Observations

- [fact] Twelve raised beds planned, eight built
- [history] Started April 2026
- [plan] Greenhouse next spring

## Relations

- located_in [[Example Town]]
- uses [[Kei Truck]]
- part_of [[Home]]

## Diary

```base
filters:
  and:
    - file.inFolder("03-diary")
    - file.hasLink(this.file)
views:
  - type: table
    name: Diary days
    sort:
      - property: file.name
        direction: DESC
```
