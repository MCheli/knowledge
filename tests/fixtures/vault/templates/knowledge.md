---
title: Note Title
type: person | place | organisation | project | thing | technology | topic | event
categories:
  - "[[Map]]"
tags:
  - type-tag
aliases:
  - Nickname
status: active | past | retired | superseded
updated: YYYY-MM-DD
source: ai-compiled | stated | derived
---

# Note Title

One-paragraph summary with inline [[links]].

## Observations
- [category] fact

## Relations
- related_to [[Target]]

## Diary
```base
filters:
  and:
    - file.inFolder("03-diary")
    - file.hasLink(this.file)
views:
  - type: table
    name: Diary days
```
