---
title: Kei Truck
type: thing
categories:
  - "[[Vehicles]]"
tags:
  - thing
  - vehicle/kei-truck
aliases:
  - The Truck
status: active
updated: 2026-11-20
source: ai-compiled
model: Suzuki Carry
started: 2026-03
---

# Kei Truck

A tiny Japanese pickup bought in spring 2026 to haul mulch for [[Garden Project|the garden]]. It
replaced the [[Old Hatchback]].

## Observations

- [fact] Right-hand drive, 660 cc engine
- [history] Imported in March 2026
- [maintenance] Oil change every 5,000 km

## Relations

- supersedes [[Old Hatchback]]
- related_to [[Garden Project]]
- located_in [[Example Town]]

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
