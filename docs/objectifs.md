---
layout: default
nav_order: 2
title: Objectifs du projet
---

# Objectifs du projet

Modifier une machine déjà existante et lui rajouter une fonctionnalité. 
Fonctionnalité à rajouter en plus choisie: accrocher un crayon pour créer des dessins à partir d'images scanné; 

## Contexte

> Le projet est demandé par l'école UniLaSalle Amiens en tant que projet de fin de semestre 3 du cursus bachelor, les écoles de Amiens et Beauvais sont en groupe mixte pour ce projet. 


## Cahier des charges

>### Etape 1 : Répondre aux questions
Notre projet consiste à concevoir et réaliser une machine capable de reproduire
automatiquement une image préalablement scannée sur une feuille de papier, en utilisant une
technique de dessin par pointillés.
Dans un premier temps, l'utilisateur devra importer une image dans un programme
informatique. Celle-ci sera ensuite traitée afin de la convertir en une succession de points
permettant de reproduire ses formes, ses contours et ses différentes nuances. Le programme
générera alors un fichier G-code contenant les coordonnées et les instructions nécessaires au
pilotage de la machine.
La machine devra pouvoir dessiner sur une feuille de format A4. Les points seront répartis sur
toute la surface en fonction de l'image d'origine : les zones sombres comporteront davantage de
points que les zones claires, afin de restituer au mieux les contrastes et les détails de l'image.
Le positionnement du stylo sera assuré par un système de déplacement sur deux axes, X et Y,
permettant de couvrir l'ensemble de la feuille.
La précision sera un élément essentiel pour garantir la qualité du dessin. La machine devra être
capable de positionner le stylo aux coordonnées indiquées par le G-code, avec une précision
visée d'environ 1 mm. Elle devra également contrôler la montée et la descente du stylo afin de
réaliser des points réguliers, sans laisser de traces entre deux positions.
Le fonctionnement se déroulera en plusieurs étapes : après l'importation et le traitement de
l'image, le fichier G-code sera généré puis transmis à la machine. Celle-ci effectuera son
initialisation avant de commencer le dessin. Elle exécutera ensuite les déplacements et les
actions du stylo automatiquement, jusqu'à la réalisation complète de l'image. Une fois le dessin
terminé, elle s'arrêtera et replacera le stylo en position de repos.
Le temps de réalisation dépendra principalement du nombre de points, de la complexité de
l'image et de la vitesse de déplacement des moteurs. Notre objectif sera de pouvoir reproduire
une image sur une feuille A4 en moins de 15 minutes, tout en conservant une qualité de dessin
satisfaisante.
Enfin, le projet sera considéré comme réussi si la machine est capable de traiter une image, de
générer un fichier G-code fonctionnel et de reproduire automatiquement cette image sur
papier. Le résultat devra être suffisamment précis et fidèle à l'original pour que celui-ci reste
reconnaissable. Une démonstration complète, de l'importation de l'image jusqu'à l'obtention
du dessin final, permettra de valider le bon fonctionnement de notre système.
### Etape 2 : Fixer le critère de réussite
Afin de vérifier le bon fonctionnement de notre machine, nous allons définir plusieurs critères
de réussite précis et mesurables.
Le programme devra être capable d'importer une image, de la convertir en une succession de
points et de générer un fichier G-code fonctionnel permettant de piloter la machine.
La machine devra pouvoir dessiner sur une feuille A4 (210 × 297 mm), avec une précision de
positionnement d'environ 1 mm. Pour vérifier cette précision, nous mesurerons 10 positions
différentes à l'aide d'une règle millimétrée.
Nous vérifierons également le bon fonctionnement du stylo en réalisant une série de 10 points,
afin de nous assurer qu'il se lève et s'abaisse correctement, sans laisser de traces entre les
points.
La qualité du dessin sera évaluée en comparant le résultat obtenu avec l'image originale. Celle-
ci devra rester reconnaissable et respecter les principaux contours et contrastes.
Enfin, notre objectif sera de réaliser un dessin complet sur une feuille A4 en moins de 15
minutes. Ce temps sera mesuré à l'aide d'un chronomètre.
Le projet sera considéré comme réussi si la machine parvient à reproduire automatiquement
une image reconnaissable, avec une précision proche de 1 mm et un temps de réalisation
inférieur à 15 minutes. Une démonstration complète, de l'importation de l'image jusqu'au
dessin final, permettra de valider son fonctionnement.
Etape 3 : Les limites de la machine
Notre projet doit être adapté aux caractéristiques de la fraiseuse VEVOR 3018 mise à
notre disposition.
Sa surface de travail étant limitée à 30 × 18 cm, nous devrons adapter les dimensions
du dessin au format disponible. Une feuille A4 entière ne pouvant pas être utilisée
directement, nous devrons réduire l'image ou utiliser une feuille découpée aux
dimensions de la zone de travail.
La course verticale étant limitée à 40 mm, le système de montée et de descente du
stylo devra être compact et ne pas dépasser cette limite.
La machine ne possédant pas de capteurs de fin de course, nous devrons définir
manuellement sa position d'origine à chaque démarrage et vérifier que les
déplacements demandés restent dans la zone de travail afin d'éviter tout blocage.
Enfin, une seule sortie en 12 V est disponible pour commander l'outil. Nous devrons
donc adapter le branchement et la commande du système de déplacement du stylo à
cette contrainte.
Ainsi, notre conception devra respecter les limites mécaniques et électriques de la
machine afin de garantir un fonctionnement fiable et sans risque de blocage.