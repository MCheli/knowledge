---
title: People Hub
type: map
categories: []
tags:
  - map
  - map/people
aliases:
  - People map
updated: 2026-11-20
source: ai-compiled
---

# People

Everyone the notes know about: [[Family]] and [[Friends]] are the two circles, and
[[Alice Example]] is the most-mentioned person. The file was renamed from People.md in the
restructure; notes still say `categories: ["[[People]]"]`.

## Family

- [[Alice Example]]
- [[Sam Example]]

## Friends

- [[Bob Example]]

## Related maps

- [[Family]]
- [[Friends]]
- [[Index]]

## All People notes

```base
filters:
  and:
    - categories.contains(link("People"))
views:
  - type: table
    name: People
    order: [file.name, type, status, updated]
```
