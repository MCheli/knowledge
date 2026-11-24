---
title: Vehicles
type: map
categories: []
tags:
  - map
  - map/vehicles
updated: 2026-11-20
source: ai-compiled
---

# Vehicles

Current and past vehicles. The [[Kei Truck]] replaced the [[Old Hatchback]] in 2026.

## Current

- [[Kei Truck]]

## Past

- [[Old Hatchback]]

## All Vehicles notes

```base
filters:
  and:
    - categories.contains(link("Vehicles"))
views:
  - type: table
    name: Vehicles
    order: [file.name, model, status, updated]
```
