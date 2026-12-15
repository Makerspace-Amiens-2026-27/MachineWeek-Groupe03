---
layout: default
nav_order: 4
title: Études et choix techniques
---

# Études et choix techniques

Audit technique 
1. Présentation générale de la machine
La machine étudiée est une fraiseuse numérique permettant de réaliser des opérations d'usinage par déplacement automatisé de la fraise selon plusieurs axes.
Elle est composée de plusieurs éléments principaux :
•	Un châssis métallique assurant la stabilité de l'ensemble.
•	Un plateau de travail en aluminium permettant de maintenir les pièces à usiner.
•	Une broche équipée d'un outil de fraisage.
•	Des moteurs électriques assurant les déplacements des différents axes.
•	Des vis de transmission permettant de transformer la rotation des moteurs en déplacement linéaire.
•	Une carte électronique de commande permettant de piloter les moteurs.
•	Un boîtier d'alimentation électrique et différents câblages assurant la distribution de l'énergie.
2. Fonctionnement et déplacements des axes
La fraiseuse fonctionne sur trois axes de déplacement :
•	Axe X : déplacement longitudinal du plateau de travail (la planche) de gauche à droite.
•	Axe Y : déplacement transversal de la tête de fraisage sur son support.
•	Axe Z : déplacement vertical de la broche permettant de régler la profondeur de fraisage.
La tête de fraisage se déplace donc sur les axes Y et Z, tandis que le plateau de travail assure le déplacement sur l'axe X.
La course verticale de l'axe Z est d'environ 5 cm, ce qui permet de régler la hauteur de l'outil et la profondeur d'usinage.
Les déplacements sont assurés par des moteurs électriques associés à des systèmes de transmission mécanique, notamment des vis et des guidages linéaires.
3. Système électrique et électronique
La machine dispose d'un boîtier d'alimentation situé sur le côté gauche de l'installation, à proximité de la carte électronique de commande.
Le système électrique comprend plusieurs éléments :
Alimentation électrique :
•	Le courant provenant de la prise secteur est un courant alternatif (AC).
•	Le bloc d'alimentation convertit ce courant alternatif en courant continu (DC), adapté au fonctionnement de l'électronique et des moteurs.
•	Deux conducteurs d'alimentation, un rouge (positif) et un noir (négatif), assurent la liaison avec le circuit électrique.
Carte électronique de commande :
•	Elle centralise les informations et les ordres de commande.
•	Elle assure le pilotage des moteurs et la gestion des différents déplacements.
•	Elle reçoit l'alimentation provenant du bloc d'alimentation.
Câblage du moteur de fraisage :
•	Quatre conducteurs relient le moteur de fraisage à la carte électronique. Ils participent à son alimentation et à son pilotage.
•	Un câble relie le bloc d'alimentation à la carte électronique.
•	Le moteur de fraisage dispose d'une commande permettant de le mettre en marche ou de l'arrêter.
L'ensemble du câblage permet donc d'assurer la communication entre les différents composants et le fonctionnement de la machine.
4. État mécanique et observations lors de l'audit
Plusieurs points ont été relevés lors de l'inspection de la machine :
Défauts et anomalies constatés :
•	Présences de jeux mécanique au niveau des deux ensembles moteurs observés : le système d'entraînement de la fraiseuse et celui assurant le déplacement du plateau de travail.
•	La vis de profondeur de la fraiseuse présente une anomalie : quand on la fait tourner à la main, la profondeur ne change pas, le vise tourne dans le vide. Juste un resserrage serait nécessaire. A la suite, nous l’avons fait 
État général et fonctionnement :
•	Le châssis et les éléments de guidage sont présents et assurent le maintien des différents ensembles.
•	Les déplacement des axes sont tous possibles.
•	La machine peut être pilotée à l'aide de sa télécommande.
•	Malgré les anomalies mécaniques relevées, les essais réalisés montrent que la machine fonctionne correctement dans ses conditions d'utilisation.
5. Bilan de l'audit
À l'issue de cet audit, la fraiseuse numérique présente un fonctionnement globalement satisfaisant. Les commandes permettent de piloter les différents axes et de faire fonctionner la machine.
Cependant, deux points nécessitent une attention particulière :
1.	Le jeu mécanique constaté au niveau des deux systèmes moteurs.
Ci-dessous vous trouverez des photos de nos branchements permettant fonctionnement de la télécommande :

![alt text](image.png)
![alt text](image-1.png)
![alt text](image-2.png)
![alt text](image-3.png)

photos des exercices du matin: 
![alt text](image-4.png)
![alt text](IMG_7614.jpeg)
![alt text](IMG_7615.jpeg)
![alt text](IMG_7616.jpeg)
## Recherche de l'existant

{: .a_modifier }
> Projets du MakerSpace des années précédentes, projets en ligne (Hackaday,
> Instructables, GitHub…), produits du commerce : qu'est-ce qui fait déjà quelque
> chose de proche, et qu'est-ce que vous en retenez ? Citez vos sources.
> Voir [Rechercher l'existant et étudier la faisabilité](https://doc.makerspace-amiens.fr/workshops/methodologie-de-projet/concepts/rechercher-existant-faisabilite/).

| Solution étudiée | Source | Avantages | Inconvénients | Ce qu'on retient |
|---|---|---|---|---|
| Capteur de couleur TCS3200 | Projet Hackaday similaire | Simple, bien documenté | Sensible à la luminosité ambiante | À tester sous l'éclairage réel |
| Tri par poids (balance) | Produit du commerce | Fiable, peu de composants | Ne distingue pas verre et plastique de même poids | Écarté : ne répond pas au besoin |
| Vision par caméra | Forum robotique | Précis, flexible | Complexe à mettre en œuvre dans le délai | Écarté pour ce projet, piste pour une v2 |

## Pré-étude de faisabilité

{: .a_modifier }
> Quels points techniques vous inquiétaient, et comment les avez-vous testés
> rapidement (montage sur platine d'essai, pièce imprimée de test…) ? Résultats ?
> Vous pouvez résumer ici et détailler les protocoles et mesures dans la page
> [Tests et résultats](tests.md), avec un lien vers la section concernée.

Exemple : test du capteur de couleur sous l'éclairage réel sur 30 déchets :
27 correctement identifiés.

## Choix techniques

{: .a_modifier }
> Pour chaque choix difficile à remettre en cause (composant central, architecture,
> procédé de fabrication), répondez aux quatre questions ci-dessous. Appuyez-vous
> sur des arguments **techniques** : résultats de tests, performances, contraintes
> du cahier des charges.
> Voir [Tracer ses choix techniques](https://doc.makerspace-amiens.fr/workshops/methodologie-de-projet/concepts/tracer-choix-techniques/).

Un diagramme **FAST** aide à passer d'une fonction du cahier des charges aux
solutions possibles :

```mermaid
graph LR
    A[FP1 : trier les déchets] --> B[Détecter le type de déchet]
    B --> C1[Capteur de couleur]
    B --> C2[Vision par caméra]
    B --> C3[Tri par poids]
    C1 --> D[Solution retenue]
```

### Choix : titre du choix

**Contexte :** …

**Options envisagées :** …

**Choix retenu et pourquoi :** …

**Compromis acceptés :** …
