---
title: Alice Example
type: person
categories:
  - "[[People]]"
  - "[[Family]]"
tags:
  - person
  - area/family
aliases:
  - Ali
  - A. Example
status: active
updated: 2026-11-22
source: ai-compiled
relationship: sister
circle: family
birthday: 1990-05-04
---

# Alice Example

Alice is the narrator's sister. She lives in [[Example Town]] with [[Sam Example|Sam]] and helps
with [[Garden Project|the garden]] most weekends.

## Observations

- [fact] Lives on Maple Street in Example Town
- [history] Moved to Example Town in 2019
- [preference] Prefers tea to coffee
- [fact] Drives the [[Kei Truck]] when the garden needs mulch

## Relations

- family_of [[Sam Example]]
- lives_in [[Example Town]]
- friend_of [[Bob Example]]
- works_on [[Garden Project]]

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
