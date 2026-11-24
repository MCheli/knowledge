---
title: Sam Example
type: person
categories:
  - "[[People]]"
  - "[[People Hub]]"
  - "[[Family]]"
tags:
  - person
  - area/family
status: active
updated: 2026-11-10
source: ai-compiled
relationship: brother-in-law
circle: family
---

# Sam Example

Sam is married to [[Alice Example|Alice]] and runs the [[Homelab Server]] in their basement.

## Observations

- [fact] Works remotely for [[Example Corp]]
- [history] Married Alice in 2021

## Relations

- married_to [[Alice Example]]
- runs_on [[Homelab Server]]
- works_on [[Example Corp]]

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
