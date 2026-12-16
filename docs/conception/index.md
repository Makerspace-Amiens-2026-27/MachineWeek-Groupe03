---
layout: default
nav_order: 5
title: Conception
has_children: true
---

# Conception

Visual studio code pour la partie code, 

Fusion pour la partie 3d

## Architecture globale

```mermaid
graph LR
    Stylo[Stylo avec support] --> Machine[Machine]
    3d[Support 3d] --> Machine
    Machine --> feuille[Dessin ]
    Machine <-->|tranfert| gcode[gcode]
```
