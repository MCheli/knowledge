---
title: Example Town
type: place
categories:
  - "[[Places]]"
tags:
  - place
  - area/home
aliases:
  - The Town
status: active
updated: 2026-11-01
source: ai-compiled
city: Example Town
---

# Example Town

A small town where [[Alice Example|Alice]] and [[Bob Example|Bob]] live. The annual
[[Harvest Fair 2026]] happens on the green.

## Observations

- [fact] Population about 4,000
- [fact] Has one hardware store, which the [[Garden Project]] keeps in business

## Relations

- located_in [[Example County]]
- related_to [[Harvest Fair 2026]]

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
