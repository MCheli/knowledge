---
title: Bob Example
type: person
categories:
  - "[[People]]"
  - "[[Friends]]"
tags:
  - person
  - area/friends
aliases:
  - Bobby
status: active
updated: 2026-11-21
source: ai-compiled
circle: friends
---

# Bob Example

Bob is an old friend from [[Example Town]] who shows up at every [[Harvest Fair 2026|harvest
fair]] with a pie.

## Observations

- [fact] Bakes a blueberry pie every autumn
- [history] Met the narrator at a [[Hiking]] club in 2015

## Relations

- friend_of [[Alice Example]]
- attended [[Harvest Fair 2026]]
- lives_in [[Example Town]]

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
