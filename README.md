# Conso Enedis

Intégration Home Assistant qui lit les données de votre compteur **Linky** chez Enedis
(consommation, injection, puissance maximale, heures pleines / creuses) et les expose
en **capteurs**.

Elle passe par la passerelle [Conso API](https://conso.boris.sh), qui relaie l'API
Enedis « Mesure synchrone v2 » (Data Connect) : Enedis ne donne pas d'accès direct
aux particuliers. C'est la même passerelle que l'add-on
[ha-linky](https://github.com/bokub/ha-linky), et le même jeton.

> Les données Enedis arrivent **le lendemain** (J-1), parfois avec un ou deux jours
> de retard. Pour du temps réel, il faut lire le compteur en local (module TIC / ZLinky).

## Installation

1. HACS → ⋮ → **Dépôts personnalisés** → `https://github.com/frederic76430/conso-enedis`, type **Intégration**.
2. Installez **Conso Enedis**, puis redémarrez Home Assistant.
3. Paramètres → Appareils et services → **Ajouter une intégration** → *Conso Enedis*.
4. Collez votre jeton Conso API (obtenu sur [conso.boris.sh](https://conso.boris.sh) après avoir donné votre accord sur votre espace client Enedis).

## Options

- **J'injecte sur le réseau** : ajoute les capteurs d'injection (panneaux solaires).
- **Plages d'heures creuses** : par exemple `22:00-06:00` ou `01:30-07:30; 12:30-14:30`.
  La courbe de charge par demi-heure est alors répartie entre heures pleines et heures creuses.
  Si le changement tombe au milieu d'une demi-heure (ex. `20:36-04:36`), cette demi-heure est
  partagée en s'aidant de la puissance juste avant et juste après : c'est une estimation, Enedis
  ne donnant qu'un total par demi-heure.
- **Statistiques du tableau Énergie** : écrit, heure par heure, les statistiques
  `linky:<PRM>` (consommation) et `linky_prod:<PRM>` (injection), en Wh, **avec les mêmes
  identifiants qu'ha-linky**. L'import reprend exactement là où s'arrête la dernière
  statistique enregistrée : le tableau Énergie et les cartes qui lisent ces statistiques
  continuent sans rien changer. Au premier import sans historique, 30 jours sont récupérés.

## Capteurs

| Capteur | Contenu |
|---|---|
| Consommation jour | dernier jour publié par Enedis (attribut `date`) |
| Consommation mois / mois dernier / année | sommes des jours publiés |
| Injection jour / mois / mois dernier / année | si l'option est activée |
| Heures pleines / creuses jour et mois | si des plages sont renseignées |
| Puissance max jour | en kVA, attribut `heure` |
| Dernière lecture | date de la dernière relecture réussie |

## Remplacer ha-linky

1. Cochez **Statistiques du tableau Énergie** dans les options.
2. Vérifiez le lendemain que le tableau Énergie a bien la journée de la veille.
3. Arrêtez puis désinstallez l'add-on ha-linky.

## Coût dans le tableau Énergie

Home Assistant ne permet pas de mettre un prix fixe ou une entité de prix sur une
statistique externe comme `linky:<PRM>` : seules « Ne pas suivre les coûts » et « Utiliser
une entité de suivi des coûts totaux » sont proposées. L'intégration écrit donc elle-même
cette statistique de coût, comme ha-linky :

1. Dans les options, cochez **Statistiques du tableau Énergie** et renseignez le **prix du kWh
   heures pleines** (ou base) et, si vous avez des heures creuses, le **prix heures creuses**.
2. Le lendemain, dans **Paramètres → Tableaux de bord → Énergie**, modifiez la consommation
   réseau `linky:<PRM>`, choisissez **Utiliser une entité de suivi des coûts totaux** et
   sélectionnez **Linky coût <PRM>** (`linky:<PRM>_cost`).

Chaque demi-heure de la courbe de charge est comptée au prix HP ou HC selon les plages
d'heures creuses. Si ha-linky écrivait déjà `linky:<PRM>_cost`, la suite reprend là où il
s'est arrêté ; sinon les 30 derniers jours sont calculés. Un changement de prix ne vaut que
pour les heures écrites ensuite (l'historique garde l'ancien prix, ce qui est voulu).
Le prix ne comprend pas l'abonnement.

Tant que les deux tournent, ils ne se gênent pas : ha-linky ne relit Enedis que si ses
statistiques ont plus de 2 jours de retard, ce qui n'arrive plus.

## Appels à la passerelle

Relecture à 7 h, 10 h, 14 h et 19 h (minute tirée au hasard), **seulement si des
données manquent** : en général 4 à 5 appels par jour, aucun après un redémarrage
(les données sont gardées sur disque).

## Licence

MIT
